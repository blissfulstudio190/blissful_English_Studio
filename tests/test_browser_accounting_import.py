"""Review one uploaded Excel file in the composed Accounting page with synthetic rows."""
import unittest
from datetime import date
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from studio_accounting_validation import CATEGORIES
from studio_assets import public_scripts, public_styles, startup_shell


def entry(row, kind, description, amount, **extra):
    return dict(dict(row=row, kind=kind, day='2026-12-01', merchant=description, description=description,
                     amount=amount, method='Card', category='', student_id='', reference='', suggested=False,
                     recorded='', possible=''), **extra)


class AccountingImportPage(unittest.TestCase):
    def test_review_partial_save_undo_and_phone_rows(self):
        rows = [entry(2, 'expense', '월세', 500000, category='Rent', suggested=True),
                entry(3, 'expense', '한솔상사', 42000), entry(4, 'expense', '교보문고', None, category='Teaching materials'),
                entry(5, 'sale', '입금', 360000, possible='Pass payment · 2026-12-01 · Casey'),
                entry(6, 'sale', 'Casey 입금', 190000, recorded='Pass payment · 2026-12-01 · Casey')]
        zero = dict.fromkeys(('gross', 'estimated_fees', 'refund', 'legacy_gross', 'legacy_refund', 'manual_sales', 'expenses', 'fees',
                              'net_receipts', 'cash_surplus', 'settlements', 'pending_refunds', 'unused', 'reserved', 'expired',
                              'ended', 'noshow', 'teaching_minutes', 'students', 'output_vat_recorded', 'input_vat_recorded',
                              'unknown_vat', 'real_test_receipts', 'real_test_refunds'), 0)
        report = dict(start='2026-12-01', end='2026-12-31', payments=[], excluded_payments=[], entries=[], passes=[],
                      templates=[], categories=CATEGORIES, totals=zero, bundles={}, expense_categories={}, monthly={},
                      flow={}, performance={}, attention={}, exceptions={}, monthly_closes=[], excluded_order_ids=[], card_rates=[dict(start='2026-12-01', rate=230, debit=150)])
        data = {'/api/student/me': dict(teacher=True, student=None), '/api/config': dict(demo=True, business=[]),
                '/api/studio/workspace': dict(students=[dict(id='s', name='Casey', created=1)], adjustments=[], items=[]),
                '/api/admin/accounting': report, '/api/admin/accounting/import/preview': dict(rows=rows, categories=CATEGORIES, card_rates=report['card_rates']),
                '/api/admin/accounting/card-rate': dict(ok=True), '/api/admin/accounting/import/save': dict(ok=True), '/api/admin/accounting/import/undo': dict(ok=True)}
        shell = startup_shell(date(2026, 12, 26), (), 'teacher')
        assets = {f'/studio-assets/{key}-{h}.js': body for key, (h, body, _) in public_scripts().items()}
        assets[f'/studio-assets/styles-{public_styles()[0]}.css'] = public_styles()[1]
        errors, writes = [], []

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path == '/':
                return route.fulfill(content_type='text/html; charset=utf-8', body=shell)
            if url.path in assets:
                return route.fulfill(content_type='text/css' if url.path.endswith('.css') else 'application/javascript',
                                     body=assets[url.path])
            if '/import/' in url.path or url.path.endswith('/card-rate'):
                writes.append((url.path.rsplit('/', 1)[1], route.request.post_data_json))
            if url.path.startswith('/api/'):
                return route.fulfill(json=data.get(url.path, dict(items=[], rows=[], students=[], orders=[], messages=[],
                                                                  slots=[], notifications=[], records=[], bookings=[], threads=[])))
            return route.fulfill(status=204)

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 1460, 'height': 900}, service_workers='block', timezone_id='Asia/Seoul')
            page.clock.set_fixed_time('2026-12-26T03:00:00Z')
            page.route('**/*', serve)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto('https://studio.test/?page=accounting', wait_until='domcontentloaded')
            expect(page.locator('#acctUpload')).to_be_visible()
            for width in (320, 390, 600):
                page.set_viewport_size({'width': width, 'height': 844})
                # One reading: the header above may still be settling after the resize.
                # Add entry keeps the title row, as on every page; the upload pair shares the next one.
                title, add, upload, template = page.evaluate("""()=>['.teacher-page-heading h2','#acctAdd','#acctUpload','#acctTemplate'].map(k=>
                    document.querySelector('#accountingPage '+k).getBoundingClientRect().toJSON())""")
                self.assertLess(add['top'], title['bottom'])
                self.assertGreaterEqual(upload['top'], add['bottom'])
                self.assertEqual(upload['top'], template['top'])
                self.assertAlmostEqual(template['right'], add['right'], delta=1)
                self.assertLessEqual(add['right'], width)
            page.set_viewport_size({'width': 1460, 'height': 900})
            # A drop outside the Accounting section still opens the review, never the raw file.
            handled = page.evaluate("""()=>{const d=new DataTransfer();d.items.add(new File(['x'],'december.xlsx'));
                return !document.body.dispatchEvent(new DragEvent('drop',{dataTransfer:d,bubbles:true,cancelable:true}))}""")
            self.assertTrue(handled)
            review = page.locator('#acctImport')
            heads = review.locator('.acct-import-group h3')
            expect(heads).to_have_text(['Needs a check (2)', 'Ready (2)'])
            expect(review.locator('details')).not_to_have_attribute('open', '')
            expect(review.locator('.field-check')).to_have_count(1)
            expect(review.get_by_text('Suggested', exact=True)).to_have_count(1)
            boxes = review.locator('.acct-import-group').last.locator('.acct-import-row').first
            self.assertLess(boxes.bounding_box()['height'], 64)
            page.set_viewport_size({'width': 390, 'height': 844})
            ready = review.locator('.acct-import-group').last.locator('.acct-import-row').first
            tops = [ready.locator('.acct-import-'+k).bounding_box() for k in ('description', 'amount', 'day', 'category')]
            self.assertLess(abs(tops[0]['y']-tops[1]['y']), 4)
            self.assertGreater(tops[3]['y'], tops[0]['y']+tops[0]['height']-1)
            self.assertLess(tops[2]['y'], tops[3]['y']+tops[3]['height'])
            self.assertLess(ready.bounding_box()['height'], 100)
            expect(ready.get_by_role('button', name='Leave out')).to_be_hidden()
            ready.locator('.acct-import-more').click()
            expect(ready.get_by_role('button', name='Leave out')).to_be_visible()
            self.assertEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
            page.set_viewport_size({'width': 1460, 'height': 900})
            # A blank category is ready to save, and choosing one keeps the place in the list.
            expect(page.get_by_label('Category, row 3')).to_have_value('')
            picks = review.locator('.acct-import-picks')
            expect(picks).to_be_hidden()
            page.get_by_label('Select row 3').check()
            page.get_by_label('Select row 4').check()
            expect(picks).to_contain_text('2 selected')
            for width in (320, 390, 1024, 1460):
                page.set_viewport_size({'width': width, 'height': 844})
                # The page header settles a frame after the resize.
                page.wait_for_function('document.documentElement.scrollWidth<=innerWidth')
                box = review.locator('.acct-import-bar').bounding_box()
                self.assertLessEqual(box['y']+box['height'], 845)
                self.assertLess(box['height'], 200)
                self.assertEqual(review.locator('.acct-import-bar>.primary').is_visible(), width > 900)
            page.set_viewport_size({'width': 1460, 'height': 900})
            page.get_by_label('Set category for selected entries').fill('인쇄비')
            page.get_by_label('Set category for selected entries').press('Enter')
            expect(picks).to_be_hidden()
            for row in (3, 4):
                expect(page.get_by_label(f'Category, row {row}')).to_have_value('인쇄비')
            expect(page.get_by_label('Category, row 2')).to_have_value('Rent')
            # Shift picks the rows between, the heading picks its group, and only expenses take a category.
            page.get_by_label('Select row 4').click()
            page.get_by_label('Select row 3').click(modifiers=['Shift'])
            expect(picks).to_contain_text('4 selected')
            picks.get_by_role('button', name='Clear').click()
            page.get_by_label('Select all: Ready').check()
            expect(picks).to_contain_text('2 selected')
            picks.get_by_role('button', name='Leave out').click()
            expect(heads).to_have_text(['Needs a check (2)'])
            review.locator('details summary').click()
            for row in (2, 3):
                review.get_by_role('button', name=f'Add: row {row} ').click()
            # Card income carries its fee; the debit rate is separate and other methods cost nothing.
            page.get_by_role('button', name='No, add it').click()
            fee = review.locator('.acct-import-fee')
            expect(fee).to_have_text(['Fee ₩8,475'])
            page.get_by_label('Select row 5').check()
            page.get_by_label('Set method for selected entries').select_option('Debit card')
            expect(fee).to_have_text(['Fee ₩5,482'])
            expect(review.locator('.acct-import-totals')).to_contain_text('Income ₩365,482Refunds ₩0Expenses + fees ₩547,482')
            self.assertNotIn('Settlement', review.inner_text())
            page.get_by_label('Payment method, row 5').select_option('Bank transfer')
            expect(fee).to_have_count(0)
            page.get_by_label('Select row 5').check()
            expect(page.get_by_label('Set category for selected entries')).to_be_disabled()
            picks.get_by_role('button', name='Clear').click()
            page.get_by_label('Category, row 3').fill('')
            page.get_by_label('Category, row 3').press('Tab')
            review.get_by_role('button', name='Leave out: row 5 ').click()
            expect(heads).to_have_text(['Needs a check (1)', 'Ready (2)'])
            page.get_by_role('button', name='Save 2 entries').click()
            expect(page.locator('#acctImportStatus')).to_contain_text('2 entries saved.')
            expect(heads).to_have_text(['Needs a check (1)'])
            page.get_by_label('Amount, row 4').fill('33000')
            page.get_by_label('Amount, row 4').press('Tab')
            page.get_by_role('button', name='Save 1 entry').click()
            expect(page.locator('#acctImportStatus')).to_contain_text('3 entries saved.')
            expect(review).to_be_hidden()
            page.locator('#acctImportStatus').get_by_role('button', name='Undo').click()
            expect(page.locator('#acctImportStatus')).to_have_text('Upload removed.')
            saved = [w[1] for w in writes if w[0] == 'save']
            self.assertEqual([[r['row'] for r in s['entries']] for s in saved], [[2, 3], [4]])
            self.assertEqual(saved[0]['entries'][1]['category'], '')
            self.assertEqual([w[1]['import_id'] for w in writes if w[0] == 'undo'], [s['import_id'] for s in saved])
            page.locator('[data-acct-tab=expenses]').click()
            expect(page.locator('#acctCardRates')).to_contain_text('Credit 2.30%Debit 1.50%')
            page.locator('#acctCardRate').fill('0.4')
            page.locator('#acctDebitRate').fill('0.15')
            page.locator('#acctCardRateStart').fill('2027-02-14')
            page.get_by_role('button', name='Save rate').click()
            expect(page.locator('#acctCardRate')).to_have_value('')
            self.assertEqual(writes[-1], ('card-rate', dict(start='2027-02-14', rate=40, debit=15)))
            self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()


class ReconciliationPage(unittest.TestCase):
    def test_reconciliation_preview_and_manual_pass_links(self):
        zero = dict.fromkeys(('gross','estimated_fees','refund','legacy_gross','legacy_refund','manual_sales',
                              'expenses','fees','net_receipts','cash_surplus','settlements','pending_refunds',
                              'unused','reserved','expired','ended','noshow','teaching_minutes','students',
                              'output_vat_recorded','input_vat_recorded','unknown_vat','real_test_receipts','real_test_refunds'),0)
        report = dict(start='2027-01-01',end='2027-01-31',payments=[],excluded_payments=[],entries=[],passes=[],
                      templates=[],categories=CATEGORIES,totals=zero,bundles={},expense_categories={},monthly={},
                      flow={},performance={},attention={},exceptions={},monthly_closes=[],excluded_order_ids=[],
                      card_rates=[dict(start='2026-12-01',rate=230,debit=150)])
        evidence = dict(id='test',source='payssam',day='2027-01-02',kind='purchase',amount=190000,
                        buyer='Casey',method='Card',reference_hint='testref',allocated=0,links=[],
                        candidates=[dict(id='entry:sale',name='Casey',day='2027-01-02',amount=190000,available=190000)])
        grant = dict(id='grant_test',name='Casey',day='2027-01-02',duration=50,quantity=4,remaining=3,
                     status='paid',state='unreviewed',funded=0,units=4,links=[],
                     candidates=[dict(id='sale',description='Tuition',day='2027-01-02',amount=190000,available=190000)])
        recon = dict(evidence=[evidence],grants=[grant],students=[dict(id='s',name='Casey')])
        data = {'/api/student/me':dict(teacher=True,student=None),'/api/config':dict(demo=True,business=[]),
                '/api/studio/workspace':dict(students=[],adjustments=[],items=[]),'/api/admin/accounting':report,
                '/api/admin/accounting/reconcile':recon,
                '/api/admin/accounting/reconcile/preview':dict(rows=[dict(evidence,recorded=False)])}
        from studio_accounting_gl_store import ACCOUNTS
        from studio_accounting_gl import statements
        accounts=[dict(account=code,name=name,type=kind,opening=0,debit=0,credit=0,closing=0)
                  for code,(name,kind) in ACCOUNTS.items()]
        accounts[1].update(debit=190000,closing=190000)
        next(row for row in accounts if row['account']=='2000').update(credit=190000,closing=-190000)
        data['/api/admin/accounting/journal']=dict(month='2026-12',status='open',last_sync=1798848000,
            closed_through='',next_close='2026-12',can_close=True,revision=1,review_token='fixture',accounts=accounts,
            totals=statements(accounts),warnings={},entries=[dict(id=1,source='purchase:fixture',day='2026-12-01',
            origin_day='2026-12-01',memo='Pass receipt',lines=[dict(account='1010',debit=190000,credit=0),
            dict(account='2000',debit=0,credit=190000)],reverse_of=None,reversed=False)])
        shell=startup_shell(date(2027,1,2),(),'teacher')
        assets={f'/studio-assets/{key}-{h}.js':body for key,(h,body,_) in public_scripts().items()}
        assets[f'/studio-assets/styles-{public_styles()[0]}.css']=public_styles()[1]
        writes,errors=[],[]

        def serve(route):
            url=urlsplit(route.request.url)
            if url.hostname!='studio.test': return route.abort()
            if url.path=='/': return route.fulfill(content_type='text/html; charset=utf-8',body=shell)
            if url.path in assets:
                return route.fulfill(content_type='text/css' if url.path.endswith('.css') else 'application/javascript',body=assets[url.path])
            if route.request.method=='POST' and 'reconcile' in url.path:
                writes.append((url.path,route.request.post_data_json))
            if url.path.startswith('/api/'):
                return route.fulfill(json=data.get(url.path,dict(ok=True,items=[],rows=[],students=[],orders=[],messages=[],
                                                                 slots=[],notifications=[],records=[],bookings=[],threads=[])))
            return route.fulfill(status=204)

        with sync_playwright() as pw,pw.chromium.launch() as browser:
            page=browser.new_page(viewport={'width':1440,'height':900},service_workers='block',timezone_id='Asia/Seoul')
            page.clock.set_fixed_time('2027-01-02T03:00:00Z')
            page.route('**/*',serve)
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('https://studio.test/?page=accounting',wait_until='domcontentloaded')
            page.get_by_role('button',name='Reconciliation',exact=True).click()
            expect(page.locator('#reconEvidence')).to_contain_text('Casey')
            page.locator('#reconGrants details summary').click()
            for width in (320,390,844,1440):
                page.set_viewport_size({'width':width,'height':844})
                page.wait_for_function('document.documentElement.scrollWidth<=innerWidth')
                expect(page.locator('#reconGrants').get_by_role('button',name='Confirm link')).to_be_visible()
            page.locator('#reconImport summary').click()
            page.locator('#reconInput').fill('source,reference,day,kind,amount,method,buyer\npayssam,example,2027-01-02,purchase,190000,Card,Casey')
            page.locator('#reconPreview').click()
            expect(page.locator('#reconReview')).to_contain_text('Casey')
            self.assertEqual(writes[-1][0].rsplit('/',1)[-1],'preview')
            page.on('dialog',lambda dialog:dialog.accept())
            page.locator('#reconReview').get_by_role('button',name='Save verified evidence').click()
            expect(page.locator('#reconReview')).to_be_hidden()
            self.assertEqual(writes[-1][0].rsplit('/',1)[-1],'import')
            # Native workbook upload follows the same read-only preview and explicit save.
            from base64 import b64decode
            from test_accounting_import import native_book,native_row
            encoded=native_book(native_row())
            page.locator('#reconFile').set_input_files(dict(name='payssam-example.xlsx',
                mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer=b64decode(encoded)))
            expect(page.locator('#reconStatus')).to_contain_text('Excel ready')
            page.locator('#reconPreview').click()
            expect(page.locator('#reconReview')).to_contain_text('Casey')
            self.assertEqual(writes[-1][1],{'payssam_file':encoded})
            page.locator('#reconReview').get_by_role('button',name='Save verified evidence').click()
            expect(page.locator('#reconReview')).to_be_hidden()
            self.assertEqual(writes[-1][1],{'payssam_file':encoded,'verified':True})
            form=page.locator('#reconEvidence form').first
            form.locator('select').select_option('entry:sale')
            expect(form.locator('[name=amount]')).to_have_value('190000')
            form.locator('[name=reason]').fill('Verified payment')
            form.get_by_role('button',name='Confirm link').click()
            page.wait_for_function("document.querySelector('#reconStatus').textContent.trim()===''")
            self.assertEqual(writes[-1][1]['target'],'entry:sale')
            self.assertTrue(writes[-1][1]['verified'])
            page.locator('#accountingMonth').fill('2026-12')
            page.get_by_role('button',name='Journal & closing').click()
            expect(page.locator('#glAccounts')).to_contain_text('Deferred tuition')
            page.locator('[data-acct-panel=journal] details summary').first.click()
            expect(page.locator('#glEntries')).to_contain_text('Pass receipt')
            page.locator('#glManual summary').click()
            for width in (320,390,844,1440):
                page.set_viewport_size({'width':width,'height':844})
                page.wait_for_function('document.documentElement.scrollWidth<=innerWidth')
                expect(page.locator('#glManualLines input')).to_have_count(4)
                expect(page.locator('#glClose')).to_be_visible()
            self.assertEqual(errors,[])
