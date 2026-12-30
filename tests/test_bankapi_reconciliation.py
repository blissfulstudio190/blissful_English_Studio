"""Exercise the relay and payment confirmation handlers against isolated SQLite.
No network, live database, credentials or payment provider are used.
Run with python -m unittest discover -s tests -p test_bankapi_reconciliation.py.
"""
import ast
import base64
import hashlib
import hmac
import io
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
import unittest
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.request import Request
from studio_notification_state import record_order_notice, invoice_notice_key

import studio_cash_receipts as cash_receipts
import studio_bank_matching as bank_matching
import studio_order_items as order_items
import studio_bank_relay as bank_relay

TOKEN = "a" * 64

class BankRelayTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        CREATE TABLE pass_orders(id TEXT PRIMARY KEY,student_id TEXT,duration INTEGER,quantity INTEGER,amount INTEGER,created REAL,bank_depositor TEXT,bank_auto INTEGER,status TEXT,remaining INTEGER DEFAULT 0,expires_at REAL,validity_weeks INTEGER,bank_reference TEXT UNIQUE,payment_method TEXT DEFAULT 'bank',bank_cancel_requested_at REAL,display_number TEXT);
        CREATE TABLE accounting_payments(order_id TEXT PRIMARY KEY,paid_at REAL,method TEXT,live INTEGER);
        CREATE TABLE notices(kind TEXT,object_id TEXT,owner TEXT,UNIQUE(kind,object_id,owner));
        CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,detail TEXT,created REAL);
        CREATE TABLE bankapi_sync_state(id INTEGER PRIMARY KEY,checked REAL,mode TEXT,received INTEGER,candidates INTEGER,issued INTEGER);
        CREATE TABLE bankapi_prior_names(order_id TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(order_id,digest));
        ALTER TABLE pass_orders ADD COLUMN paymentKey TEXT;
        CREATE TABLE students(id TEXT);
        CREATE TABLE bookings(id TEXT);
        CREATE TABLE pass_refund_events(id TEXT);
        CREATE TABLE studio_items(id TEXT);
        """)
        cash_receipts.init(self.c)
        self.c.commit()
        self.processed = 0
        def process_cash_receipt_queue():
            self.processed += 1
        self.now = int(time.time())
        self.payload = {}
        self.enabled = True
        self.request = SimpleNamespace(headers={"Authorization":"Bearer "+TOKEN},content_length=1000)
        @contextmanager
        def db(_=None):
            try:
                yield self.c
            finally:
                if self.c.in_transaction:
                    self.c.rollback()
        def notify(c,kind,object_id,owner):
            c.execute("INSERT INTO notices VALUES(?,?,?)",(kind,object_id,owner))
        # This suite runs without Flask. Check the archive hook's transaction
        # and owner here. The Flask receipt suite exercises actual persistence.
        self.receipt_orders = []
        def issue_paid_receipt(c, ident, owner):
            self.assertTrue(c.in_transaction)
            payment = c.execute("""SELECT p.status,p.student_id,a.live FROM pass_orders p
                JOIN accounting_payments a ON a.order_id=p.id WHERE p.id=?""", (ident,)).fetchone()
            self.assertEqual(tuple(payment), ('paid', owner, 1))
            self.receipt_orders.append(ident)
            return {'order_id': ident}
        self.ns = dict(os=SimpleNamespace(environ={"BANKAPI_RELAY_TOKEN":TOKEN}),hmac=hmac,hashlib=hashlib,re=re,time=time,unicodedata=unicodedata,defaultdict=defaultdict,
            cash_receipts=cash_receipts,process_cash_receipt_queue=process_cash_receipt_queue,BANK_ENABLED=True,PUBLIC=True,STAGING=False,REVIEW_MODE=False,request=self.request,body=lambda:self.payload,db=db,DB="isolated",bank_auto_enabled=lambda:self.enabled,
            issued_pass_validity=lambda duration,amount,quantity,issued:(None,6) if amount!=1 and quantity==4 else (issued+86400,None),queue_content_notification=notify,jsonify=lambda **kw:kw,error=lambda msg,status=400:{"status":status,"error":msg})
        # Exercise the real notice persistence while replacing only the external
        # post-commit transport (the bank verification workflow has no Flask).
        self.push_keys = []
        def attach_committed_teacher_notices(response, keys):
            self.assertFalse(self.c.in_transaction)
            for key in keys:
                self.assertIsNotNone(self.c.execute('SELECT 1 FROM teacher_notice_events WHERE id=?',(key,)).fetchone())
                self.push_keys.append(key)
            return response
        transport = patch.dict(sys.modules, {'studio_notification_dispatch': SimpleNamespace(
            attach_committed_teacher_notices=attach_committed_teacher_notices)})
        transport.start()
        self.addCleanup(transport.stop)
        self.ns.update(record_order_notice=record_order_notice, review_request=lambda:False,session={},student=lambda c:{'id':'student-a'})
        self.ns.update({name: getattr(bank_matching, name) for name in ["bank_display_name","bank_match_name","bank_name_keys","bank_history_matches","bank_confirmed_predecessor"]})
        root = Path(__file__).resolve().parents[1]
        modules = ('studio_bank_reconciliation.py', 'studio_bank_orders.py', 'studio_request_context.py',
                   'studio_payment_results.py', 'studio_paid_orders.py', 'studio_workspace_schema.py')
        self.ns.update(settings=SimpleNamespace(DB="isolated", BANK_ENABLED=True, PUBLIC=True,
                                                STAGING=False, REVIEW_MODE=False),
                       checkout_policy=SimpleNamespace(bank_auto_enabled=lambda: self.enabled,
                                                       process_cash_receipt_queue=process_cash_receipt_queue),
                       notice_visibility=SimpleNamespace(queue_content_notification=notify),
                       context=SimpleNamespace(db=db, student=self.ns['student']))
        self.ns['order_items'] = order_items
        order_items.install(self.c)
        self.ns.update(parse_deposits=bank_relay.parse_deposits, bank_candidates=bank_relay.bank_candidates,
                       issue_paid_receipt=issue_paid_receipt)
        names={"reconcile_deposits","bankapi_preview","student_bank_order_cancel_request","student_bank_order_delete",
               "in_review_scope","is_live_member_environment","owned_bank_order","authenticated_bank_order",
               "install_teacher_notice_triggers","payment_success","complete_paid_order"}
        functions=[n for module in modules for n in ast.walk(ast.parse((root/module).read_text())) if isinstance(n,ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in functions},names)
        self.assertEqual(len(functions),len(names))
        for n in functions: n.decorator_list=[]
        exec(compile(ast.Module(body=functions,type_ignores=[]),"isolated-app.py","exec"),self.ns)
        self.ns['context'].is_live_member_environment = self.ns['is_live_member_environment']
        self.ns['install_teacher_notice_triggers']('isolated')
    def tearDown(self): self.c.close()
    def order(self,ident="a",name="김학생",amount=190000,created=None,auto=1,status="bank_pending"):
        self.c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,amount,created,bank_depositor,bank_auto,status) VALUES(?,?,?,?,?,?,?,?,?)",(ident,"student-"+ident,50,4,amount,self.now-100 if created is None else created,name,auto,status))
        self.c.commit()
    def tx(self,ref="b",name="김학생",amount=190000,stamp=None):
        name=unicodedata.normalize("NFKC",name).strip()
        return {"reference":ref*64,"name_digest":hmac.new(TOKEN.encode(),name.encode(),hashlib.sha256).hexdigest(),"amount":amount,"timestamp":self.now-50 if stamp is None else stamp}
    def ci_tx(self,ref="b",name="김학생",amount=190000):
        tx=self.tx(ref,name,amount)
        normalized=unicodedata.normalize("NFKC",name).strip().translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"))
        tx["name_digest_ci"]=hmac.new(TOKEN.encode(),("ci:"+normalized).encode(),hashlib.sha256).hexdigest()
        return tx
    def run_relay(self,*txs,operation="reconcile"):
        self.payload={"operation":operation,"deposits":list(txs)}
        return self.ns["bankapi_preview"]()
    def count(self,table): return self.c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
    def test_preview_does_not_issue_then_reconcile_once(self):
        self.order()
        cash_receipts.remember(self.c,'a',('PERSONAL','',1))
        self.c.commit()
        self.assertEqual(self.run_relay(self.tx(),operation="preview")["issued"],0)
        self.assertEqual(self.receipt_orders, [])
        self.assertEqual(self.push_keys, [])
        self.assertEqual(cash_receipts.summary(self.c,'a')['status'],'waiting_payment')
        self.assertEqual(self.processed,0)
        self.assertEqual(self.count("accounting_payments"),0)
        self.assertEqual(self.run_relay(self.tx())["issued"],1)
        self.assertEqual(self.push_keys, ['purchase:a'])
        self.assertEqual(self.run_relay(self.tx())["issued"],0)
        self.assertEqual(self.receipt_orders, ['a'])
        self.assertEqual(self.push_keys, ['purchase:a'])
        self.assertEqual(self.count("accounting_payments"),1)
        self.assertEqual(self.count("notices"),1)
        self.assertEqual(cash_receipts.summary(self.c,'a')['status'],'queued')
        self.assertEqual(self.processed,2)
        row=self.c.execute("SELECT status,remaining,bank_reference FROM pass_orders").fetchone()
        self.assertEqual(tuple(row),("paid",4,"bankapi:"+"b"*64))

    def test_multiple_deposits_notify_each_real_purchase_once(self):
        self.order()
        self.order("c", name="이학생")
        self.order("e", amount=1)
        txs = self.tx(), self.tx("d", name="이학생"), self.tx("f", amount=1)
        self.assertEqual(self.run_relay(*txs)["issued"], 3)
        self.assertEqual(self.run_relay(*txs)["issued"], 0)
        self.assertCountEqual(self.push_keys, ["purchase:a", "purchase:c"])
        self.assertCountEqual(self.receipt_orders, ["a", "c"])

    def confirm_toss(self, *, live=True, confirmed=True):
        ident = 'bundle_' + 'a' * 32
        self.order(ident, status='pending')
        self.c.execute("UPDATE pass_orders SET payment_method='toss',student_id='student-a'")
        self.c.commit()
        self.request.args = dict(orderId=ident, paymentKey='fake-payment', amount='190000')
        self.ns['checkout_policy'].checkout_enabled = lambda: True
        self.ns['settings'].CLIENT = self.ns['settings'].SECRET = 'live_fake' if live else 'test_fake'
        result = dict(orderId=ident, paymentKey='fake-payment', totalAmount=190000,
                      status='DONE' if confirmed else 'WAITING_FOR_DEPOSIT')
        self.ns.update(json=json, base64=base64, Request=Request, redirect=lambda url: url,
                       urlopen=Mock(return_value=io.BytesIO(json.dumps(result).encode())),
                       issued_pass_validity=lambda *args: (None, 6))
        return ident, self.ns['payment_success']()

    def test_toss_payment_requires_new_confirmation(self):
        ident, response = self.confirm_toss()
        self.assertEqual(response, '/?result=paid&ref=' + ident)
        self.assertEqual(self.push_keys, ['purchase:' + ident])
        self.assertEqual(self.ns['payment_success'](), response)
        self.ns['urlopen'].assert_called_once()
        self.assertEqual(self.push_keys, ['purchase:' + ident])
        self.assertEqual(self.receipt_orders, [ident])

    def test_toss_payment_in_review_does_not_notify(self):
        ident, response = self.confirm_toss(confirmed=False)
        self.assertEqual(response, '/?result=review&ref=' + ident)
        self.assertEqual(self.push_keys, [])
        self.assertEqual(self.receipt_orders, [])

    def test_toss_test_payment_does_not_notify(self):
        ident, response = self.confirm_toss(live=False)
        self.assertEqual(response, '/?result=paid&ref=' + ident)
        self.assertEqual(self.push_keys, [])
        self.assertEqual(self.receipt_orders, [])

    def test_member_order_actions_reject_nonproduction_contexts(self):
        self.order()
        self.payload={"id":"a","not_transferred":True}
        for key,value in (("PUBLIC",False),("STAGING",True),("REVIEW_MODE",True),
                          ("review_request",lambda:True),("session",{"review_scope":True})):
            with self.subTest(key=key):
                options = vars(self.ns['settings']) if key.isupper() else self.ns
                prior=options[key]
                try:
                    options[key]=value
                    for name in ("student_bank_order_cancel_request","student_bank_order_delete"):
                        self.assertEqual(self.ns[name]()["status"],403,name)
                    row=self.c.execute("SELECT status,bank_cancel_requested_at FROM pass_orders WHERE id='a'").fetchone()
                    self.assertEqual(tuple(row),("bank_pending",None))
                finally:
                    options[key]=prior

    def test_cancellation_request_preserves_payment_reconciliation(self):
        self.order()
        self.order("c",name="다른 사람")
        self.payload={"id":"c","not_transferred":True}
        self.assertEqual(self.ns["student_bank_order_cancel_request"]()["status"],404)
        self.payload={"id":"a","not_transferred":False}
        self.assertEqual(self.ns["student_bank_order_cancel_request"]()["status"],400)
        self.payload={"id":"a","not_transferred":True}
        self.assertTrue(self.ns["student_bank_order_cancel_request"]()["ok"])
        first=self.c.execute("SELECT status,bank_cancel_requested_at FROM pass_orders WHERE id='a'").fetchone()
        self.assertEqual(first["status"],"bank_pending")
        self.assertIsNotNone(first["bank_cancel_requested_at"])
        self.assertTrue(self.ns["student_bank_order_cancel_request"]()["ok"])
        self.assertEqual(self.c.execute("SELECT bank_cancel_requested_at FROM pass_orders WHERE id='a'").fetchone()[0],first["bank_cancel_requested_at"])
        key = invoice_notice_key('bank-cancel-request','a')
        self.assertEqual(self.count('teacher_notice_events'),1)
        self.assertEqual(self.push_keys,[key,key])
        self.assertEqual(self.run_relay(self.tx())["issued"],1)
        self.payload={"id":"a","not_transferred":True}
        self.assertEqual(self.ns["student_bank_order_cancel_request"]()["status"],409)

    def test_delete_pending_order_without_transfer_confirmation(self):
        self.order()
        self.order("c",name="다른 사람")
        delete=self.ns["student_bank_order_delete"]
        self.payload={"id":"c"}
        self.assertEqual(delete()["status"],404)
        self.payload={"id":""}
        self.assertEqual(delete()["status"],400)
        cash_receipts.remember(self.c,'a',('PERSONAL','',1))
        self.c.commit()
        self.payload={"id":"a"}
        self.assertEqual(delete()["status"],"bank_rejected")
        self.assertEqual(delete()["status"],"bank_rejected")
        key = invoice_notice_key('bank-cancelled','a')
        self.assertEqual(self.count('teacher_notice_events'),1)
        self.assertEqual(self.push_keys,[key])
        row=self.c.execute("SELECT status,remaining,bank_cancel_requested_at FROM pass_orders WHERE id='a'").fetchone()
        self.assertEqual(tuple(row)[:2],("bank_rejected",0))
        self.assertIsNotNone(row["bank_cancel_requested_at"])
        self.assertEqual(cash_receipts.summary(self.c,'a')['status'],'skipped')
        self.order("d",created=self.now-75)
        self.c.execute("UPDATE pass_orders SET student_id='student-a' WHERE id='d'")
        self.c.commit()
        self.assertEqual(self.run_relay(self.tx())["issued"],0)
        self.assertEqual(self.count("accounting_payments"),0)

    def test_delete_paid_order_is_refused(self):
        self.order()
        self.assertEqual(self.run_relay(self.tx())["issued"],1)
        self.payload={"id":"a"}
        self.assertEqual(self.ns["student_bank_order_delete"]()["status"],409)
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders WHERE id='a'").fetchone()[0],"paid")

    def test_old_wrong_amount_wrong_name_and_manual_not_issued(self):
        self.order()
        for tx in (self.tx(stamp=self.now-200),self.tx(amount=190001),self.tx(name="다른 사람")):
            self.assertEqual(self.run_relay(tx)["issued"],0)
        self.c.execute("UPDATE pass_orders SET bank_auto=0");self.c.commit()
        self.assertEqual(self.run_relay(self.tx())["issued"],0)
        self.assertEqual(self.count("accounting_payments"),0)
    def test_ambiguous_orders_and_multiple_deposits(self):
        self.order();self.order("c",status="paid")
        self.assertEqual(self.run_relay(self.tx())["issued"],0)
        self.c.execute("DELETE FROM pass_orders WHERE id='c'");self.c.commit()
        self.assertEqual(self.run_relay(self.tx(),self.tx("d"))["issued"],0)
    def test_confirmed_same_member_repeat_uses_only_new_deposit(self):
        self.order("a",created=self.now-300)
        first=self.tx("b",stamp=self.now-200)
        self.assertEqual(self.run_relay(first)["issued"],1)
        self.order("c",created=self.now-100)
        self.c.execute("UPDATE pass_orders SET student_id='student-a' WHERE id='c'")
        self.c.commit()
        self.assertEqual(self.run_relay(first)["issued"],0)
        second=self.tx("d",stamp=self.now-50)
        self.assertEqual(self.run_relay(first,second)["issued"],1)
        self.assertEqual(self.run_relay(first,second)["issued"],0)
        self.assertEqual(self.count("accounting_payments"),2)
        self.assertEqual(self.count("notices"),2)
        rows=self.c.execute("SELECT id,status,bank_reference FROM pass_orders ORDER BY id").fetchall()
        self.assertEqual([tuple(r) for r in rows],[("a","paid","bankapi:"+"b"*64),("c","paid","bankapi:"+"d"*64)])

    def test_paid_other_member_and_unconfirmed_predecessor_remain_ambiguous(self):
        self.order("a",created=self.now-300)
        self.assertEqual(self.run_relay(self.tx("b",stamp=self.now-200))["issued"],1)
        self.order("c",created=self.now-100)
        new=self.tx("d",stamp=self.now-50)
        self.assertEqual(self.run_relay(new)["issued"],0)
        self.c.execute("UPDATE pass_orders SET student_id='student-a' WHERE id='c'")
        self.c.execute("UPDATE accounting_payments SET paid_at=? WHERE order_id='a'",(self.now-90,))
        self.c.commit()
        self.assertEqual(self.run_relay(new)["issued"],0)
        self.assertEqual(self.count("accounting_payments"),1)

    def test_prior_name_never_issues_or_reassigns_deposit(self):
        self.order(name="New name")
        digest=self.tx(name="Old name")["name_digest"]
        self.c.execute("INSERT INTO bankapi_prior_names VALUES(?,?)",("a",digest))
        self.c.commit()
        self.assertEqual(self.run_relay(self.tx(name="Old name"))["issued"],0)
        self.order("c",name="Old name")
        self.assertEqual(self.run_relay(self.tx(name="Old name"))["issued"],0)
        self.assertEqual(self.run_relay(self.tx(name="New name"))["issued"],1)

    def test_english_case_and_outer_space_legacy_relay(self):
        self.order(name="Parkhe")
        self.assertEqual(self.run_relay(self.tx(name="  pArKhE  ",amount=190001))["issued"],0)
        tx=self.tx(name="  pArKhE  ")
        self.assertEqual(self.run_relay(tx)["issued"],1)
        self.assertEqual(self.run_relay(tx)["issued"],0)
        self.assertEqual(self.c.execute("SELECT bank_depositor FROM pass_orders").fetchone()[0],"Parkhe")
    def test_case_variants_across_students_fail_closed(self):
        self.order(name="Parkhe")
        self.order("c",name="PARKHE")
        self.assertEqual(self.run_relay(self.tx(name="parkhe"))["issued"],0)
        self.assertEqual(self.count("accounting_payments"),0)
    def test_case_variant_of_legacy_historical_name_reserves_ambiguity(self):
        self.order(name="New name")
        self.c.execute("INSERT INTO bankapi_prior_names VALUES(?,?)",("a",self.tx(name="Parkhe")["name_digest"]))
        self.c.commit()
        self.order("c",name="parkhe")
        self.assertEqual(self.run_relay(self.tx(name="PARKHE"))["issued"],0)
        self.assertEqual(self.count("accounting_payments"),0)
    def test_normalized_digest_supports_long_mixed_case_name(self):
        self.order(name="LongRemitterExample")
        self.assertEqual(self.run_relay(self.ci_tx(name="lOnGrEmItTeReXaMpLe"))["issued"],1)
    def test_long_legacy_history_fails_closed(self):
        self.order(name="New name")
        self.c.execute("INSERT INTO bankapi_prior_names VALUES(?,?)",("a",self.tx(name="LongRemitterExample")["name_digest"]))
        self.c.commit()
        self.order("c",name="longremitterexample")
        self.assertEqual(self.run_relay(self.ci_tx(name="LONGREMITTEREXAMPLE"))["issued"],0)
    def test_new_historical_name_canonical_digest_blocks_reassignment(self):
        self.order(name="New name")
        self.c.execute("INSERT INTO bankapi_prior_names VALUES(?,?)",("a",self.ns["bank_name_keys"]("LongRemitterExample",TOKEN)[0]))
        self.c.commit()
        self.order("c",name="longremitterexample")
        self.assertEqual(self.run_relay(self.ci_tx(name="lOnGrEmItTeReXaMpLe"))["issued"],0)
    def test_one_won_checkout_queues_requested_cash_receipt(self):
        self.order(amount=1)
        cash_receipts.remember(self.c,'a',cash_receipts.choice({'cash_receipt_type':'personal','cash_receipt_identifier':'01012345678'},1))
        self.c.commit()
        self.assertEqual(self.run_relay(self.tx(amount=1))["issued"],1)
        self.assertEqual(cash_receipts.summary(self.c,'a')['status'],'queued')
        self.assertEqual(self.run_relay(self.tx(amount=1))["issued"],0)
        self.assertEqual(self.push_keys, [])
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM bank_cash_receipts WHERE order_id='a'").fetchone()[0],1)

    def test_duplicate_batch_rejected(self):
        self.order()
        self.assertEqual(self.run_relay(self.tx(),self.tx())["status"],400)
        self.assertEqual(self.count("accounting_payments"),0)
    def test_disabled_and_unauthenticated(self):
        self.order();self.enabled=False
        self.assertEqual(self.run_relay(self.tx())["status"],409)
        self.request.headers={}
        self.assertEqual(self.run_relay(self.tx(),operation="preview")["status"],403)
    def test_accounting_failure_rolls_back_issuance(self):
        self.order()
        self.c.execute("INSERT INTO accounting_payments VALUES('a',0,'existing',1)");self.c.commit()
        with self.assertRaises(sqlite3.IntegrityError): self.run_relay(self.tx())
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders").fetchone()[0],"bank_pending")
        self.assertEqual(self.count("notices"),0)
        self.assertEqual(self.push_keys, [])
        self.assertEqual(self.count("teacher_notice_events"),0)

if __name__ == "__main__":
    unittest.main()
