import os
import sqlite3
import time
import unittest
from unittest.mock import patch
import studio_cash_receipts as cr


class CashReceiptTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:',isolation_level=None)
        self.c.row_factory=sqlite3.Row
        self.c.executescript("""
          CREATE TABLE pass_orders(id TEXT PRIMARY KEY, student_id TEXT, amount INTEGER, payment_method TEXT, bank_reference TEXT, status TEXT);
          CREATE TABLE accounting_payments(order_id TEXT PRIMARY KEY, live INTEGER);
          CREATE TABLE students(id TEXT PRIMARY KEY,name TEXT,email TEXT,guest_contact_email TEXT);
          INSERT INTO students VALUES('s','Student','student@example.invalid',NULL);
          INSERT INTO pass_orders VALUES('p','s',100000,'bank',NULL,'bank_pending');
        """)
        cr.init(self.c)
        self.env=patch.dict(os.environ,{'PAYSYNC_API_KEY':'mock-not-real','PAYSYNC_AUTO_ISSUE':'1'})
        self.env.start()
        network=patch.object(cr,'urlopen',side_effect=AssertionError('Live network forbidden in tests'))
        network.start()
        self.addCleanup(network.stop)
        self.addCleanup(self.env.stop)
        self.addCleanup(self.c.close)
    def paid(self):
        self.c.execute("UPDATE pass_orders SET status='paid',bank_reference='confirmed' WHERE id='p'")
        self.c.execute("INSERT INTO accounting_payments VALUES('p',1)")
        cr.queue(self.c,'p')
    def test_teacher_manual_and_external_records_never_duplicate(self):
        self.paid()
        cr.manual_request(self.c,'p',('PERSONAL','01012345678',0))
        self.assertEqual(cr.summary(self.c,'p')['status'],'queued')
        with self.assertRaises(ValueError):
            cr.manual_request(self.c,'p',('PERSONAL','01012345678',0))
        with self.assertRaises(ValueError):
            cr.record_external(self.c,'p','PERSONAL','123456789')
        self.c.execute("DELETE FROM bank_cash_receipts WHERE order_id='p'")
        cr.record_external(self.c,'p','PERSONAL','123456789')
        self.assertEqual(cr.summary(self.c,'p')['status'],'external_recorded')
        self.assertFalse(cr.process_one(self.c,lambda *args:self.fail('No external duplicate')))
        cr.refund(self.c,'p',20000)
        self.assertEqual(cr.summary(self.c,'p')['cancel_status'],'external_cancel_required')
        self.assertFalse(cr.process_one(self.c,lambda *args:self.fail('No automatic external cancellation')))

    def test_choice(self):
        self.assertIsNone(cr.choice({},24000))
        self.assertEqual(cr.choice({},100000),('PERSONAL','',1))
        self.assertEqual(cr.choice({'cash_receipt_type':'corporate','cash_receipt_identifier':'123-45-67890'},100000),('CORPORATE','1234567890',0))
        with self.assertRaises(ValueError):
            cr.choice({'cash_receipt_type':'personal','cash_receipt_identifier':'bad'},100000)
    def test_waits_for_verified_deposit_and_never_duplicates(self):
        cr.remember(self.c,'p',('PERSONAL','01012345678',0))
        calls=[]
        def issue(path,payload=None):
            calls.append((path,payload))
            return {'id':'crt_original','status':'PENDING','kind':'ORIGINAL','amount':100000}
        self.assertFalse(cr.process_one(self.c,issue))
        self.paid()
        self.assertTrue(cr.process_one(self.c,issue))
        self.assertEqual(cr.summary(self.c,'p')['status'],'PENDING')
        self.assertEqual(self.c.execute("SELECT identifier FROM bank_cash_receipts").fetchone()[0],'')
        self.assertFalse(cr.process_one(self.c,issue))
        cr.queue(self.c,'p')
        self.assertFalse(cr.process_one(self.c,issue))
        self.assertEqual(len(calls),1)
    def test_ambiguous_mutation_is_not_retried(self):
        cr.remember(self.c,'p',('PERSONAL','',1))
        self.paid()
        def lost(*args): raise TimeoutError()
        self.assertTrue(cr.process_one(self.c,lost))
        self.assertEqual(cr.summary(self.c,'p')['status'],'uncertain')
        self.assertFalse(cr.process_one(self.c,lost))
    def test_failed_success_response_is_not_issued(self):
        cr.remember(self.c,'p',('PERSONAL','',1))
        self.paid()
        cr.process_one(self.c,lambda *args:{'id':'crt_failed','status':'FAILED','kind':'ORIGINAL','amount':100000})
        self.assertEqual(cr.summary(self.c,'p')['status'],'FAILED')
    def test_partial_refund(self):
        cr.remember(self.c,'p',('PERSONAL','',1))
        self.paid()
        cr.process_one(self.c,lambda *args:{'id':'crt_original','status':'ISSUED','kind':'ORIGINAL','amount':100000})
        cr.refund(self.c,'p',20000)
        calls=[]
        def cancel(path,payload):
            calls.append((path,payload))
            return {'id':'crt_cancel','status':'PENDING','kind':'CANCELLATION','amount':20000}
        self.assertTrue(cr.process_one(self.c,cancel))
        self.assertEqual(calls,[('/crt_original/cancel',{'amount':20000,'reason':'거래 취소'})])
        self.assertFalse(cr.process_one(self.c,cancel))
    def test_nonlive_and_disabled(self):
        cr.remember(self.c,'p',('PERSONAL','',1))
        self.paid()
        self.c.execute("UPDATE accounting_payments SET live=0")
        self.assertFalse(cr.process_one(self.c,lambda *args:self.fail('network')))
        self.c.execute("UPDATE accounting_payments SET live=1")
        with patch.dict(os.environ,{'PAYSYNC_AUTO_ISSUE':'0'}):
            self.assertFalse(cr.process_one(self.c,lambda *args:self.fail('network')))

    def ready(self):
        cr.remember(self.c,'p',('PERSONAL','01012345678',0))
        self.paid()
        cr.process_one(self.c,lambda *args:{'id':'crt_original','status':'ISSUED','kind':'ORIGINAL','amount':100000,'ntsConfirmNum':'123456789'})
        self.c.execute("UPDATE bank_cash_receipts SET next_check=0")
    def test_pdf_document_uses_documented_host(self):
        self.ready()
        for host in ('popbill.linkhub.co.kr','www.popbill.com','popbill.com'):
            url='https://'+host+'/example'
            self.assertEqual(cr.document(self.c,'p',lambda path:{'pdf':url}),url)
        for url in ('http://popbill.linkhub.co.kr/example','https://popbill.linkhub.co.kr.example.invalid/','https://user@popbill.linkhub.co.kr/','https://example.invalid/'):
            self.assertIsNone(cr.document(self.c,'p',lambda path:{'pdf':url}))
    def test_email_sent_once(self):
        self.ready()
        calls=[]
        def mail(path,payload=None):
            calls.append((path,payload))
        self.assertTrue(cr.process_one(self.c,mail))
        self.assertFalse(cr.process_one(self.c,mail))
        self.assertEqual(calls,[('/crt_original/send-email',{'email':'student@example.invalid'})])
        self.assertEqual(cr.summary(self.c,'p')['email_status'],'sent')
    def test_poll_pending_until_issued(self):
        cr.remember(self.c,'p',('PERSONAL','',1))
        self.paid()
        cr.process_one(self.c,lambda *args:{'id':'crt_original','status':'PENDING','kind':'ORIGINAL','amount':100000})
        self.c.execute("UPDATE bank_cash_receipts SET next_check=0")
        calls=[]
        def poll(path,payload=None):
            calls.append((path,payload))
            return {'id':'crt_original','status':'ISSUED','kind':'ORIGINAL','amount':100000,'ntsConfirmNum':'123456789'}
        self.assertTrue(cr.process_one(self.c,poll))
        self.assertEqual(calls,[('/crt_original',None)])
        self.assertEqual(cr.summary(self.c,'p')['approval'],'123456789')
        self.assertEqual(cr.summary(self.c,'p')['status'],'ISSUED')
    def test_rejected_order_erases_identifier(self):
        cr.remember(self.c,'p',('PERSONAL','01012345678',0))
        cr.reject(self.c,'p')
        self.assertEqual(cr.summary(self.c,'p')['status'],'skipped')
        self.assertEqual(self.c.execute("SELECT identifier FROM bank_cash_receipts").fetchone()[0],'')
        self.assertFalse(cr.process_one(self.c,lambda *args:self.fail('network')))
    def test_full_refund_and_confirmation(self):
        self.ready()
        cr.refund(self.c,'p',100000)
        def cancel(path,payload=None):
            self.assertEqual(path,'/crt_original/cancel')
            self.assertEqual(payload,{'amount':100000,'reason':'거래 취소'})
            return {'id':'crt_cancel','status':'PENDING','kind':'CANCELLATION','amount':100000}
        self.assertTrue(cr.process_one(self.c,cancel))
        self.c.execute("UPDATE bank_cash_receipts SET next_check=0")
        self.assertTrue(cr.process_one(self.c,lambda path:{'id':'crt_cancel','status':'ISSUED','kind':'CANCELLATION','amount':100000}))
        self.assertEqual(cr.summary(self.c,'p')['cancel_status'],'ISSUED')


if __name__=='__main__':
    unittest.main()
