"""Accounting Excel upload: synthetic rows in a disposable database only."""
import base64
import sqlite3
import unittest
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import studio_accounting as a
import studio_accounting_import as imports
from studio_accounting_payssam_export import HEAD as NATIVE_HEAD, read_export, validate_native_refs
from studio_accounting_reconcile import import_rows

HEAD = ['Date', 'Withdrawal', 'Deposit', 'Details', '결제수단', 'Note']


def workbook(rows, head=HEAD):
    def cell(value, ref):
        if isinstance(value, date):
            value = (value - date(1899, 12, 30)).days
        if isinstance(value, (int, float)):
            return f'<c r="{ref}"><v>{value}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
    body = ''.join(f'<row r="{n}">' + ''.join(cell(v, 'ABCDEFGHIJKLM'[i]+str(n)) for i, v in enumerate(row) if v is not None)
                   + '</row>' for n, row in enumerate([head, *rows], 1))
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = BytesIO()
    with ZipFile(out, 'w') as z:
        z.writestr('xl/workbook.xml', f'<workbook {main} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="내역" sheetId="1" r:id="r1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet {main}><sheetData>{body}</sheetData></worksheet>')
    return dict(file=base64.b64encode(out.getvalue()).decode())


class AccountingImport(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        a.init(self.c)
        self.now = datetime(2026, 12, 26, 12, tzinfo=ZoneInfo('Asia/Seoul'))
        self.c.executescript("""
        CREATE TABLE students(id TEXT, name TEXT);
        CREATE TABLE pass_orders(id TEXT, student_id TEXT,duration INTEGER,quantity INTEGER,remaining REAL,amount INTEGER,status TEXT,created REAL,expires_at REAL,paymentKey TEXT,payment_method TEXT,bank_reference TEXT);
        CREATE TABLE pass_refund_events(order_id TEXT,action TEXT,amount INTEGER,created REAL,prior_status TEXT,id INTEGER);
        CREATE TABLE bookings(id TEXT,student_id TEXT,date TEXT,end TEXT,duration INTEGER,status TEXT,pass_order TEXT,pass_allocations TEXT);
        INSERT INTO students VALUES ('s','Kim Sample');
        """)
        stamp = datetime(2026, 12, 8, 12, tzinfo=self.now.tzinfo).timestamp()
        self.c.execute("INSERT INTO pass_orders VALUES('o','s',50,4,4,190000,'paid',?,?,'key',NULL,NULL)", (stamp, stamp+9e6))
        self.c.execute("INSERT INTO accounting_payments VALUES('o',?,'Card',1)", (stamp,))
        self.c.commit()

    def rows(self, *rows):
        return imports.preview(self.c, workbook(rows), self.now)['rows']

    def save(self, rows, ident='a'*32):
        imports.save(self.c, dict(import_id=ident, entries=rows), self.now)

    def test_template_file_has_the_expected_columns_and_no_entries(self):
        raw = (Path(__file__).parents[1]/'static/accounting-upload-template.xlsx').read_bytes()
        with self.assertRaisesRegex(ValueError, 'no entries'):
            imports.read_template(dict(file=base64.b64encode(raw).decode()))

    def test_reads_values_and_leaves_unclear_ones_for_review(self):
        good, bad, both = self.rows([date(2026, 12, 1), '500,000원', None, '월세', '계좌이체', '12월'],
                                    ['someday', -5, None, '한솔상사'], [date(2026, 12, 1), 10, 10, '확인'])
        self.assertEqual((good['day'], good['amount'], good['kind'], good['method'], good['category'], good['description']),
                         ('2026-12-01', 500000, 'expense', 'Bank transfer', '12월', '월세 · 12월'))
        self.assertEqual((bad['day'], bad['kind'], bad['amount'], bad['category']), ('', 'expense', None, ''))
        self.assertEqual((both['kind'], both['amount']), ('', None))

    def test_type_follows_the_column_and_wording_and_links_one_member(self):
        rows = self.rows([date(2026, 12, 20), None, 7000, 'Kim Sample 특강'], [date(2026, 12, 21), 7000, None, 'Kim Sample', None, '환불'],
                         [date(2026, 12, 22), None, 970000, '카드사 정산 입금'], [date(2026, 12, 22), None, 1000, '이자'])
        self.assertEqual([(r['kind'], r['student_id']) for r in rows],
                         [('sale', 's'), ('refund', 's'), ('sale', ''), ('sale', '')])

    def test_category_choice_is_remembered_for_the_same_merchant(self):
        first = self.rows([date(2026, 12, 9), 42000, None, '한솔상사'])[0]
        self.assertEqual(first['category'], '')
        self.save([dict(first, category='Equipment')])
        again = self.rows([date(2026, 12, 20), 9000, None, '한솔 상사'])[0]
        self.assertEqual((again['category'], again['suggested']), ('Equipment', True))

    def test_note_is_the_category_and_bank_times_and_totals_are_left_out(self):
        head = ['Date', 'Bank date', 'Withdrawal', 'Deposit', 'Details', '결제수단', 'Note']
        rows = imports.preview(self.c, workbook([
            [date(2026, 12, 1), '2026-12-01 13:22:10', 1200, None, '프린트카페', '카드', '인쇄비'],
            [None, '2026.12.02 09:10', 1300, None, '교보문고', None, 'rent'],
            [None, 46359.75, 1400, None, '교보문고', None, '교보문고'],
            ['Subtotal', None, 3900, 0], ['Total', None, None, -3900]], head), self.now)['rows']
        self.assertEqual([(r['day'], r['category']) for r in rows],
                         [('2026-12-01', '인쇄비'), ('2026-12-02', 'rent'), ('2026-12-03', 'Teaching materials')])
        self.save(rows)
        self.assertEqual([r[0] for r in self.c.execute('SELECT category FROM accounting_entries ORDER BY day')],
                         ['인쇄비', 'Rent', 'Teaching materials'])

    def test_card_type_follows_the_words_in_the_file(self):
        day = date(2026, 12, 20)
        rows = self.rows([day, None, 1000, '카드 (현대카드)'], [day, None, 1000, '현대카드 가맹점', '기타'],
                         [day, None, 1000, '가맹점 입금'], [day, None, 1000, 'KB국민 체크'], [day, None, 1000, '현대카드', '체크카드'],
                         [day, None, 1000, '비씨카드', '카드', '체크'], [day, None, 1000, '삼성', '체크'],
                         [day, None, 1000, '현대카드', '계좌이체'], [day, 1000, None, '현대카드 대금', '계좌이체'],
                         [day, 1000, None, '카페', '현대카드'])
        self.assertEqual([r['method'] for r in rows], ['Card'] * 3 + ['Debit card'] * 4 + ['Bank transfer'] * 2 + ['Card'])
        self.assertEqual([r['kind'] for r in rows], ['sale'] * 8 + ['expense'] * 2)
        self.assertEqual(self.rows([day, None, 1000, 'KB국민 체크', '신용카드'])[0]['method'], 'Card')

    def test_category_is_optional_and_a_blank_one_is_not_learned(self):
        row = self.rows([date(2026, 12, 9), 1200, None, '프린트카페'])[0]
        self.assertEqual(row['category'], '')
        self.save([row])
        self.assertEqual(self.c.execute('SELECT category FROM accounting_entries').fetchone()[0], 'Other')
        again = self.rows([date(2026, 12, 20), 1300, None, '프린트카페'])[0]
        self.assertEqual((again['category'], again['suggested']), ('', False))

    def test_amounts_include_vat(self):
        self.save(self.rows([date(2026, 12, 1), 5900, None, '카공족'], [date(2026, 12, 2), None, 110000, '특강'],
                            [date(2026, 12, 15), None, 970000, '카드사 정산']))
        rows = self.c.execute('SELECT amount,vat FROM accounting_entries ORDER BY day').fetchall()
        self.assertEqual([tuple(r) for r in rows], [(5900, 536), (110000, 10000), (992835, 90258)])
        totals = a.snapshot(self.c, '2026-12-01', '2026-12-31', self.now)['totals']
        # VAT is part of the amount, never added on top.
        self.assertEqual((totals['expenses'], totals['input_vat_recorded'], totals['output_vat_recorded'],
                          totals['unknown_vat']), (5900, 536, 100258, 0))

    def test_pass_payments_and_repeated_uploads_are_not_counted_twice(self):
        deposit = [date(2026, 12, 9), None, 190000, 'Kim Sample 입금']
        named = self.rows(deposit, deposit)
        self.assertTrue(named[0]['recorded'])
        self.assertFalse(named[1]['recorded'])
        self.assertTrue(self.rows([date(2026, 12, 9), None, 190000, '입금'])[0]['possible'])
        self.assertFalse(self.rows([date(2026, 12, 13), *deposit[1:]])[0]['recorded'])
        book = [date(2026, 12, 3), 5000, None, '교보문고']
        self.save(self.rows(book))
        self.assertEqual([bool(r['recorded']) for r in self.rows(book, book)], [True, False])

    def test_save_is_all_or_nothing_idempotent_and_undoable(self):
        rows = self.rows([date(2026, 12, 1), 500000, None, '월세'], [date(2026, 12, 15), None, 970000, '카드사 정산'])
        with self.assertRaisesRegex(ValueError, 'Row 3'):
            with self.c:
                self.save([rows[0], dict(rows[1], amount=-1)])
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_entries').fetchone()[0], 0)
        self.save(rows)
        self.save(rows)
        totals = lambda: a.snapshot(self.c, '2026-12-01', '2026-12-31', self.now)['totals']
        # No card sale in Accounting explains this deposit, so it is income.
        self.assertEqual((totals()['expenses'], totals()['settlements'], totals()['net_receipts']), (500000, 0, 1182835))
        self.assertEqual(imports.undo(self.c, dict(import_id='a'*32), self.now), 2)
        self.assertEqual((totals()['expenses'], totals()['settlements']), (0, 0))

    def test_unusable_files_are_refused(self):
        for data in ({}, dict(file='!!'), dict(file=base64.b64encode(b'not a workbook').decode()),
                     workbook([['x']], ['Date', 'Withdrawal'])):
            with self.subTest(data=str(data)[:30]), self.assertRaises(ValueError):
                imports.preview(self.c, data, self.now)



NOW = datetime(2027, 1, 2, 12, tzinfo=ZoneInfo('Asia/Seoul'))


def native_row(*, tag=False, amount='190,000', status='승인', method='간편결제',
               approval='FIXTURE1', stamp='2027-01-01 13:20:00', cancel=None, cancel_number=None):
    return [status, stamp, '청구서', 'Synthetic learner', '010-0000-0000',
            'Example class BES-ABCDEF123456' if tag else 'Example class', approval,
            amount, method, '예시카드사', '일시불', cancel, cancel_number]


def native_book(*rows, head=NATIVE_HEAD):
    return workbook(rows, head)['file']


class PaySsamExportTest(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        a.init(self.c)
        self.c.execute('CREATE TABLE card_invoice_payments(order_id TEXT,state TEXT,proof TEXT)')
        self.c.execute('CREATE TABLE pass_orders(id TEXT,paymentKey TEXT,amount INTEGER)')
        self.c.commit()

    def test_verified_native_columns_privacy_and_replay(self):
        raw = read_export(native_book(native_row(tag=True), native_row(approval='FIXTURE2', method='일반결제(키인)')))
        self.assertEqual(raw[0]['reference'], 'BES-ABCDEF123456')
        self.assertTrue(raw[1]['reference'].startswith('native:approval:'))
        self.assertNotIn('FIXTURE2', str(raw))
        self.assertNotIn('010-0000-0000', str(raw))
        self.assertNotIn('Example class', str(raw))
        self.assertEqual([r['amount'] for r in raw], [190000, 190000])
        first=import_rows(self.c,raw,NOW)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_external_evidence').fetchone()[0],0)
        self.assertTrue(all(not r['recorded'] for r in first))
        validate_native_refs(self.c,raw,NOW,save=True)
        import_rows(self.c,raw,NOW,save=True)
        self.assertTrue(all(r['recorded'] for r in import_rows(self.c,raw,NOW)))
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_external_evidence').fetchone()[0],2)
        with self.assertRaisesRegex(ValueError,'different evidence'):
            import_rows(self.c,read_export(native_book(native_row(approval='FIXTURE2',amount='200,000'))),NOW)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_entries').fetchone()[0],0)
        with self.assertRaisesRegex(ValueError,'Conflicting native approval'):
            validate_native_refs(self.c,read_export(native_book(native_row(tag=True,approval='DIFFERENT'))),NOW)
        with self.assertRaisesRegex(ValueError,'Conflicting native approval'):
            validate_native_refs(self.c,read_export(native_book(native_row(tag=True),native_row(tag=True,approval='DIFFERENT'))),NOW)

    def test_never_guesses_refunds_channels_or_references(self):
        for invalid in (native_row(status='승인취소',cancel='2027-01-02 10:00:00',cancel_number='CANCEL1'),
                        native_row(status='취소'),native_row(method='계좌이체'),native_row(approval=''),
                        native_row(amount='-190,000'),native_row(stamp='2027-02-30 13:00:00'),
                        native_row(cancel='2027-01-02 10:00:00')):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError,'Excel row 3'):
                read_export(native_book(native_row(),invalid))
        with self.assertRaisesRegex(ValueError,'original 결제선생'):
            read_export(native_book(native_row(),head=(*NATIVE_HEAD[:12],'Unknown')))

    def test_endpoint_native_preview_confirmation_and_atomicity(self):
        from flask import Flask, jsonify, request
        from studio_accounting_reconcile_routes import register
        app=Flask(__name__)
        register(app,connect=lambda:self.c,auth=lambda:request.headers.get('X-Test-Admin')=='yes',
                 error=lambda message,status:(jsonify(error=message),status),body=lambda:request.get_json(),now=lambda:NOW)
        client=app.test_client(); admin={'X-Test-Admin':'yes'}
        payload={'payssam_file':native_book(native_row())}
        self.assertEqual(client.post('/api/admin/accounting/reconcile/preview',json=payload).status_code,403)
        self.assertEqual(client.post('/api/admin/accounting/reconcile/import',json=payload,headers=admin).status_code,400)
        preview=client.post('/api/admin/accounting/reconcile/preview',json=payload,headers=admin)
        self.assertEqual(preview.status_code,200)
        self.assertFalse(preview.json['rows'][0]['recorded'])
        mixed=dict(payssam_file=native_book(native_row(),native_row(status='취소')),verified=True)
        self.assertEqual(client.post('/api/admin/accounting/reconcile/import',json=mixed,headers=admin).status_code,400)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_external_evidence').fetchone()[0],0)
        saved=client.post('/api/admin/accounting/reconcile/import',json=dict(payload,verified=True),headers=admin)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_external_evidence').fetchone()[0],1)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_payssam_native_refs').fetchone()[0],1)
        # An existing normalized tag with a different amount must reject the entire alias write.
        other=read_export(native_book(native_row(tag=True,approval='FIXTURE2')))[0]
        import_rows(self.c,[dict(other,amount=200000)],NOW,save=True);self.c.commit()
        conflict=dict(payssam_file=native_book(native_row(tag=True,approval='FIXTURE2')),verified=True)
        self.assertEqual(client.post('/api/admin/accounting/reconcile/import',json=conflict,headers=admin).status_code,400)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_payssam_native_refs').fetchone()[0],1)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM accounting_entries').fetchone()[0],0)

if __name__ == '__main__':
    unittest.main()
