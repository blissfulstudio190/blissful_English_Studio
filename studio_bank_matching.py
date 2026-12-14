"""Read-only Popbill adapter and conservative, one-to-one deposit matching."""
import os
import re
import unicodedata
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
WINDOW = 24 * 3600

def setting(name):
    return os.environ.get(name, "").strip()

def configured():
    return bool(all(setting(k) for k in ("POPBILL_LINK_ID", "POPBILL_SECRET_KEY", "POPBILL_CORP_NUM", "POPBILL_USER_ID")) and setting("POPBILL_IBK_DEPOSITOR_FIELD") == "remark1")

def order_first_enabled():
    return configured() and setting("POPBILL_IS_TEST") == "false" and setting("BANK_AUTO_ORDER_FIRST") == "1" and len(setting("BANK_AUTO_JOB_KEY")) >= 32

def live_enabled():
    return order_first_enabled() and setting("BANK_AUTO_APPROVE") == "1"

def normalized_name(value):
    return unicodedata.normalize("NFC", str(value or "")).strip()

def matches(order, deposit):
    return (bool(normalized_name(order["bank_depositor"])) and
            normalized_name(order["bank_depositor"]) == deposit["name"] and
            order["amount"] == deposit["amount"] and
            order["created"] <= deposit["time"] <= order["created"] + WINDOW)

def select_matches(orders, deposits, used):
    """Never guess when either side has multiple matches; include manually processed orders as blockers."""
    pairs = {}
    reverse = {}
    for order in orders:
        for deposit in deposits:
            if deposit["reference"] not in used and matches(order, deposit):
                pairs.setdefault(order["id"], []).append(deposit)
                reverse.setdefault(deposit["reference"], []).append(order)
    return [(order, pairs[order["id"]][0]) for order in orders
            if order["status"] == "bank_pending" and order["bank_auto_eligible"] == 1
            and len(pairs.get(order["id"], [])) == 1
            and len(reverse[pairs[order["id"]][0]["reference"]]) == 1]

def collect(account, start, end):
    # SDK documentation: RequestJob -> GetJobState -> Search. Only deposit data is returned.
    if not configured():
        raise RuntimeError("Bank provider not configured")
    from popbill import EasyFinBankService
    service = EasyFinBankService(setting("POPBILL_LINK_ID"), setting("POPBILL_SECRET_KEY"))
    service.IsTest = setting("POPBILL_IS_TEST") != "false"
    corp = re.sub(r"[^0-9]", "", setting("POPBILL_CORP_NUM"))
    if len(corp) != 10 or not re.fullmatch(r"[0-9]+", account):
        raise ValueError("Bank configuration invalid")
    user = setting("POPBILL_USER_ID")
    job = service.requestJob(corp, "0003", account, start, end, user)
    for _ in range(8):
        state = service.getJobState(corp, job, user)
        if str(state.jobState) == "3":
            if str(state.errorCode) != "1":
                raise RuntimeError("Bank collection failed")
            break
        time.sleep(1)
    else:
        raise RuntimeError("Bank collection not complete")
    deposits = {}
    for page in range(1, 21):
        result = service.search(corp, job, ["I"], "", page, 500, "A", user)
        if str(result.code) != "1":
            raise RuntimeError("Bank search failed")
        for row in result.list:
            tid = str(row.tid)
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", tid):
                raise RuntimeError("Invalid bank transaction reference")
            amount = int(row.accIn)
            if amount <= 0 or int(row.accOut or 0) != 0:
                continue
            # IBK field mapping must be checked against a real test deposit before enabling.
            name = normalized_name(row.remark1)
            stamp = datetime.strptime(str(row.trdt), "%Y%m%d%H%M%S").replace(tzinfo=KST).timestamp()
            ref = "popbill:" + tid
            deposit = dict(reference=ref, name=name, amount=amount, time=stamp)
            if ref in deposits and deposits[ref] != deposit:
                raise RuntimeError("Conflicting bank transaction records")
            deposits[ref] = deposit
        if page >= int(result.pageCount):
            return list(deposits.values())
    raise RuntimeError("Incomplete bank results")
