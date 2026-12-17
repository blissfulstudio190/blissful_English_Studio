import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import studio_member_phone as member_phone
import studio_settings as settings
from studio_request_context import review_request
from studio_web import app


def send_solapi_sms(phone, code):
    # Only the existing verification workflow may call this sender. Never send from /review.
    if not settings.GUEST_TRIAL_ENABLED or review_request(): return False
    try:
        recipient='0'+member_phone.trial_phone(phone)[3:]
        if not re.fullmatch(r'[0-9]{6}',str(code)): return False
        timestamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
        salt=secrets.token_hex(16)
        signature=hmac.new(settings.SOLAPI_API_SECRET.encode(),(timestamp+salt).encode(),hashlib.sha256).hexdigest()
        authorization=f'HMAC-SHA256 apiKey={settings.SOLAPI_API_KEY}, date={timestamp}, salt={salt}, signature={signature}'
        # Keep the verification message within the 90-byte SMS limit, even as UTF-8.
        text=f'[Blissful Studio] 인증번호: {code} (5분 이내 입력)'
        payload={'messages':[{'from':settings.SOLAPI_SENDER_NUMBER,'to':recipient,'country':'82','type':'SMS','text':text}]}
        req=Request('https://api.solapi.com/messages/v4/send-many/detail',data=json.dumps(payload,ensure_ascii=False).encode('utf-8'),headers={'Authorization':authorization,'Content-Type':'application/json','Accept':'application/json'},method='POST')
        with urlopen(req,timeout=15) as response:
            result=json.loads(response.read(65536))
            if not isinstance(result,dict):
                app.logger.warning('SOLAPI SMS unexpected response type: %s',type(result).__name__)
                return False
            accepted=result.get('messageList'); failed=result.get('failedMessageList')
            group=result.get('groupInfo'); group=group if isinstance(group,dict) else {}
            counts=group.get('count'); counts=counts if isinstance(counts,dict) else {}
            # The official SDK also uses registeredSuccess/registeredFailed.
            # Only accept a single registered message and no reported failures.
            items=list(accepted.values()) if isinstance(accepted,dict) else accepted
            good_codes={'2000','3000','4000'}
            item_ok=(isinstance(items,list) and len(items)==1 and isinstance(items[0],dict)
                     and str(items[0].get('statusCode')) in good_codes and bool(items[0].get('messageId')))
            group_ok=(bool(group.get('groupId')) and counts.get('total')==1
                      and counts.get('registeredSuccess')==1 and counts.get('registeredFailed')==0
                      and counts.get('sentFailed',0)==0)
            no_failures=isinstance(failed,(list,dict)) and not failed
            no_conflict=(counts.get('registeredFailed',0)==0 and counts.get('sentFailed',0)==0
                         and (accepted is None or (isinstance(items,list) and (not items or item_ok))))
            if 200<=response.status<300 and no_failures and no_conflict and (item_ok or group_ok):
                app.logger.info('SOLAPI SMS accepted (delivery not yet confirmed)')
                return True
            # Log only safe, predefined fields. Never log phone, OTP, full body or keys.
            def safe_status(item):
                if not isinstance(item,dict): return 'unknown'
                value=str(item.get('statusCode',''))
                return value if re.fullmatch(r'[0-9]{4}',value) else 'unknown'
            failures=list(failed.values()) if isinstance(failed,dict) else failed
            first_failure=failures[0] if isinstance(failures,list) and failures else {}
            first_item=items[0] if isinstance(items,list) and items else {}
            def safe_count(key):
                value=counts.get(key)
                return value if type(value) is int and 0<=value<=10000 else 'missing'
            app.logger.warning('SOLAPI SMS not accepted: HTTP %s; failed_status=%s; message_status=%s; registered_success=%s; registered_failed=%s; sent_failed=%s; message_list=%s; failed_list=%s',response.status,safe_status(first_failure),safe_status(first_item),safe_count('registeredSuccess'),safe_count('registeredFailed'),safe_count('sentFailed'),type(accepted).__name__,type(failed).__name__)
    except HTTPError as exc:
        app.logger.warning('SOLAPI SMS API failed: HTTP %s (details withheld)',exc.code)
    except (OSError,ValueError,TypeError) as exc:
        app.logger.warning('SOLAPI SMS API failed: %s (details withheld)',type(exc).__name__)
    return False
