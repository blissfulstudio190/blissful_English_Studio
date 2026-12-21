"""Real order history, preview and PDF code with fictional, offline receipt records."""
import base64
from contextlib import closing
from pathlib import Path
import re
import unittest

from playwright.sync_api import sync_playwright
import pypdfium2 as pdfium


ROOT = Path(__file__).resolve().parents[1]


class RefundReceiptBrowserTest(unittest.TestCase):
    def test_customer_history_and_archived_pdf(self):
        index = (ROOT / 'static/index.html').read_text(encoding='utf-8')
        styles = ''.join((ROOT / path).read_text(encoding='utf-8')
                         for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[\w.-]+)', index))
        dialog = re.search(r'<dialog id="receiptPreviewDialog".*?</dialog>', index, re.S)[0]
        profile = (ROOT / 'frontend/pages/student-profile.html').read_text(encoding='utf-8')
        card = profile[profile.index('<div id="profileHistorySlot">'):profile.index('<section class="card" id="profileCert')]
        js = ROOT / 'frontend/js'
        source = (js / 'booking-and-account.js').read_text(encoding='utf-8')

        def component(start, end):
            return source[source.index(start):source.index(end)]

        with sync_playwright() as p, closing(p.chromium.launch(headless=True)) as browser:
            page = browser.new_page(accept_downloads=True)
            page.route('**/*', lambda route: route.abort())
            page.route('**/static/top-banner.webp', lambda route: route.fulfill(
                content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="2048" height="240"/>'))
            page.route('https://fixture.invalid/', lambda route: route.fulfill(content_type='text/html', body='<!doctype html>'))
            page.goto('https://fixture.invalid/')
            page.set_content(styles + '<main class="wrap"><section id="purchaseHistory">' + card +
                             '</section></main><article id="printReceipt" hidden></article>' + dialog)
            for name in ('ui-controls', 'studio-dates', 'studio-browser', 'booking-receipts'):
                page.add_script_tag(path=js / (name + '.js'))
            page.add_script_tag(content="""
                const $=s=>document.querySelector(s),fmt=n=>'₩'+n.toLocaleString('en-US');
                const local=false,admin=false,config={business:[
                  {label:'상호명',value:'Example Studio'},{label:'사업자등록번호',value:'123-00-00000'},
                  {label:'사업장 주소',value:'서울특별시 영등포구 예시로 123 456호'},
                  {label:'전화번호',value:'010-0000-0000'},{label:'이메일',value:'studio@fixture.invalid'}]};
                let student={id:'owner'},passOrdersOwner='owner';
                const passOrders=[{id:'order',status:'refunded',payment_live:1,duration:50,quantity:4,
                  created:1797292800,amount:190000,refunded_amount:80000,has_refund_receipt:1}];
                const original={id:'PR-original',order_id:'order',order_number:'BS-1234',buyer:'민지',
                  paid_on:'2026-12-15',item:'영어 수업 50분 × 4회',amount:190000,method:'카드결제'};
                const refund={...original,id:'RR-test',kind:'refund',original_amount:original.amount,
                  amount:80000,original_receipt_id:original.id,refunded_on:'2026-12-21'};
                const calls=[];
                async function api(path,payload){
                 if(path!=='student/order-receipts'||payload.id!=='order')throw Error('wrong request');
                 calls.push(payload.kind||'payment');
                 return {receipt:payload.kind==='refund'?refund:original};
                }
                function draw(){renderOrders($('#passOrders'),passOrders)}
            """ + component('function studentPassOrders(', 'function receivedOrderById(') +
                component("$('#receiptPreviewDialog').addEventListener", 'const cashReceiptTimingGuide') +
                component('function pendingCardOrder(', 'async function openBankIssueOrder(') + 'draw();')
            actions = page.locator('#passOrders button')
            self.assertEqual(actions.all_text_contents(), ['결제 영수증', '환불 영수증'])
            for width, height, size in [(1366, 860, 100), (320, 568, 100), (780, 390, 100),
                                        (320, 568, 200), (390, 820, 200)]:
                page.set_viewport_size(dict(width=width, height=height))
                page.evaluate("size=>document.documentElement.style.fontSize=size+'%'", size)
                self.assertTrue(page.locator('#passOrders .topup-history-price').evaluate("""p=>
                    p.scrollWidth<=p.clientWidth+1 && p.clientHeight<=parseFloat(getComputedStyle(p).lineHeight)+1"""))
                self.assertTrue(actions.evaluate_all("""bs=>bs.every(b=>{
                    const r=b.getBoundingClientRect();
                    return r.width>0 && r.height>=32 && r.left>=0 && r.right<=innerWidth+1
                        && b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1;
                })"""))
            page.evaluate("document.documentElement.style.fontSize=''")
            actions.last.click()
            body = page.locator('#receiptPreviewBody')
            canvas = body.locator('canvas')
            canvas.wait_for()
            self.assertIn('부분 환불 영수증', body.locator('h1').text_content())
            self.assertEqual(body.locator('.receipt-total b').text_content(), '₩80,000')
            self.assertIn('환불 후 결제금액₩110,000', body.text_content())
            for value in ('PR-original', 'RR-test', '₩190,000', '2026-12-21', '2026-12-15'):
                self.assertIn(value, body.text_content())
            jpeg = base64.b64decode(canvas.evaluate("c=>c.toDataURL('image/jpeg',.97).split(',')[1]"))
            with page.expect_download() as download:
                page.locator('#printReceiptPreview').click()
            self.assertEqual(download.value.suggested_filename, 'RR-test-refund-receipt.pdf')
            data = Path(download.value.path()).read_bytes()
            self.assertIn(jpeg, data)
            with closing(pdfium.PdfDocument(data)) as pdf:
                self.assertEqual(len(pdf), 1)
                self.assertAlmostEqual(pdf[0].get_width() * 25.4 / 72, 210, places=2)
            page.locator('#closeReceiptPreview').click()
            canvas.wait_for(state='detached')
            actions.first.click()
            canvas.wait_for()
            self.assertIn('Payment Receipt', body.locator('h1').text_content())
            self.assertNotIn('RR-test', body.text_content())
            self.assertEqual(page.evaluate('calls'), ['refund', 'refund', 'payment'])
            page.locator('#closeReceiptPreview').click()
            canvas.wait_for(state='detached')
            page.evaluate("refund.amount=190000;passOrders[0].refunded_amount=190000;draw()")
            actions.last.click()
            canvas.wait_for()
            self.assertNotIn('부분', body.locator('h1').text_content())
            self.assertIn('환불 후 결제금액₩0', body.text_content())
            page.locator('#closeReceiptPreview').click()
            canvas.wait_for(state='detached')
            page.evaluate('passOrders[0].has_refund_receipt=0;draw()')
            self.assertEqual(actions.all_text_contents(), ['환불 내역 보기'])
            page.evaluate("passOrders[0].status='refund_pending';draw()")
            self.assertEqual(actions.count(), 0)
            page.evaluate("passOrders[0].status='refunded';passOrders[0].has_refund_receipt=1;"
                          "student.id='elsewhere';viewOrderReceipt('order','refund')")
            self.assertEqual(page.evaluate('calls.length'), 4)
            self.assertEqual(page.evaluate('receiptArchiveSummary(refund)'), '환불 영수증 · 2026-12-21 · ₩190,000')
            page.evaluate('''async()=>{
                const article=make('article','receipt-preview-body');
                buildManualReceipt({...refund,buyer:'김'.repeat(100)},article);
                await renderReceiptCanvas(article);
            }''')
