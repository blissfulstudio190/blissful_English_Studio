"""Real order history, preview and PDF code with fictional, offline receipt records."""
import base64
from contextlib import closing, contextmanager
from pathlib import Path
import re
import unittest

from playwright.sync_api import sync_playwright
import pypdfium2 as pdfium


ROOT = Path(__file__).resolve().parents[1]


class RefundReceiptBrowserTest(unittest.TestCase):
    @contextmanager
    def _checkout(self):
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
            page.set_content(styles + '<main class="wrap"><section class="hidden" id="student"></section>'
                             '<section id="orderReceived"></section><section id="purchaseHistory">' + card +
                             '</section></main><article id="printReceipt" hidden></article>' + dialog)
            for name in ('ui-controls', 'studio-dates', 'studio-browser', 'booking-receipts'):
                page.add_script_tag(path=js / (name + '.js'))
            from studio_page import compose_studio_page
            page.add_script_tag(content=compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/js/customer-support.js -->'))
            yield page, component

    def test_card_payment_updates_order_history_and_alert_once(self):
        with self._checkout() as (page, component):
            # No wall-clock timers or external data. Exercise the actual watchers and
            # renderer against a server snapshot that changes after the order opens.
            page.add_script_tag(content="""
                const $=s=>document.querySelector(s),fmt=n=>'₩'+n.toLocaleString('en-US');
                const local=false,config={},calls=[],approved=[],routes=[];
                const pending={id:'card_order',status:'card_pending',payment_method:'card',
                   duration:50,quantity:4,created:Date.now()/1000,amount:190000,
                   watch_payment:true,invoice_auto:true,invoice_phone_last4:'0000',
                   can_request_card_cancel:true};
                const paid={...pending,status:'paid',remaining:4,payment_live:1,watch_payment:false};
                let admin=false,student={id:'owner'},passOrders=[],server=[pending];
                let currentStudioView='orderReceived';
                function view(route){routes.push(route)}
                function renderPasses(){renderOrders($('#passOrders'),passOrders)}
                function renderProgressPasses(){} function renderDur(){} function summary(){}
                function isTrialPass(row){return row.quantity===1}
                function sessionStorageKey(key){return key}
                window.blissfulAnalytics={purchase:order=>approved.push(order.id)};
                async function api(path){
                  calls.push(path);
                  if(path!=='student/passes')throw Error('unexpected request');
                  return {orders:structuredClone(server)};
                }
            """ + component('let passOrdersOwner=', 'function weeklyDate(') +
                component('function showCardInstructions(', 'function syncCardDelivery(') +
                component('function appendCashReceipt(', 'async function openBankIssueOrder(') +
                component('let receivedBankOrder=', 'function editBankDepositor(') +
                component('function makeBankGrowthIndicator(', 'setInterval(pollBankOrderPayment,') +
                'rememberBankOrder(pending,{n:50,q:4});renderBankOrderReceived();')
            section = page.locator('#orderReceived')
            actions = section.locator('button')
            self.assertIn('청구서가 곧 도착할 거예요.', section.text_content())
            self.assertIn('청구서가 3~5분 이내에 도착하지 않으면 고객센터에 문의해 주세요.', section.text_content())
            self.assertIn('고객센터에 문의해 주세요.', section.text_content())
            for width,height,zoom in [(1366,860,100),(320,568,100),(780,390,100),(320,568,200)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("size=>document.documentElement.style.fontSize=size+'%'",zoom)
                self.assertTrue(section.locator('.bank-card-payment-guide').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
            page.evaluate("document.documentElement.style.fontSize=''")
            self.assertEqual(actions.all_text_contents(), ['구매 내역 확인', '홈으로 돌아가기'])
            page.evaluate('async()=>{await pollBankOrderPayment();await pollStudentPaymentHistory()}')
            self.assertEqual(page.evaluate('calls'), ['student/passes'])
            self.assertEqual(page.evaluate('approved'), [])
            self.assertEqual(page.locator('#passOrders button').all_text_contents(), ['취소 요청', '주문 보기'])
            page.evaluate('''async()=>{
                server=[paid];studentPaymentWatchRetryAt=0;
                await pollStudentPaymentHistory();await pollStudentPaymentHistory();
                noticePaymentApprovals([{id:'content:payment_notice:card_order:owner',created:Date.now()/1000}]);
            }''')
            self.assertEqual(page.evaluate('calls'), ['student/passes'] * 2)
            self.assertEqual(page.evaluate('approved'), ['card_order'])
            self.assertEqual(page.locator('.payment-approved-toast').count(), 1)
            self.assertEqual(page.locator('#passOrders button').all_text_contents(), ['영수증 보기', '환불 요청'])
            expected = ['수업 예약하기', '영수증 보기', '구매 내역 확인', '홈으로 돌아가기']
            self.assertEqual(actions.all_text_contents(), expected)
            self.assertNotIn('청구서', section.text_content())
            for width, height, zoom in [(1366, 860, 100), (320, 568, 100), (780, 390, 100), (320, 568, 200)]:
                page.set_viewport_size(dict(width=width, height=height))
                page.evaluate("size=>document.documentElement.style.fontSize=size+'%'", zoom)
                self.assertTrue(section.evaluate("""section=>{
                    const toast=document.querySelector('.payment-approved-toast');
                    return !toast||toast.getBoundingClientRect().bottom<=section.getBoundingClientRect().top;
                }"""))
                self.assertTrue(actions.evaluate_all("""buttons=>buttons.every((b,i)=>{
                    const r=b.getBoundingClientRect(),first=buttons[0].getBoundingClientRect();
                    return r.height>=44 && r.left>=0 && r.right<=innerWidth+1
                      && Math.abs(r.width-first.width)<1 && Math.abs(r.height-first.height)<1
                      && b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1
                      && (!i||r.top>=buttons[i-1].getBoundingClientRect().bottom+6);
                })"""))
            actions.first.click()
            self.assertEqual(page.evaluate('routes'), ['student'])
            page.evaluate("passOrders[0].payment_method='bank';renderBankOrderReceived()")
            self.assertEqual(actions.all_text_contents(), expected)
            page.evaluate("student.guest_trial=true;renderBankOrderReceived();renderPasses()")
            self.assertNotIn('영수증 보기', actions.all_text_contents())
            self.assertEqual(page.locator('#passOrders button').count(), 0)
            page.evaluate('''()=>{
               student.guest_trial=false;
               const review={...pending,invoice_state:'sent',invoice_payment_state:'review'};
               renderOrders($('#passOrders'),[review]);
            }''')
            self.assertNotIn('납부 확인 필요', page.locator('#passOrders').text_content())
            page.evaluate('''()=>{
               admin=true;student=null;
               renderOrders($('#passOrders'),[{...pending,invoice_state:'sent',invoice_payment_state:'review'}],true);
            }''')
            self.assertIn('납부 확인 필요', page.locator('#passOrders').text_content())
            page.evaluate('''async()=>{
                student={id:'owner'};admin=false;currentStudioView='purchaseHistory';
                passOrders=[{...pending,id:'late',watch_payment:false,created:pending.created-4000}];
                server=[{...paid,id:'late'}];studentPaymentWatchRetryAt=0;
                await pollStudentPaymentHistory();
                const row={id:'content:payment_notice:late:owner',created:Date.now()/1000};
                noticePaymentApprovals([row,row]);noticePaymentApprovals([row]);
            }''')
            page.wait_for_function("()=>studentOrderById('late')?.status==='paid'")
            self.assertEqual(page.evaluate('calls'), ['student/passes'] * 3)
            page.evaluate("""queuePaymentApproval({...paid,id:'test',payment_live:0},'owner');
                             queuePaymentApproval({...paid,id:'wrong'},'other')""")
            self.assertEqual(page.evaluate('approved'), ['card_order', 'late'])

    def test_customer_history_and_archived_pdf(self):
        with self._checkout() as (page, component):
            page.add_script_tag(content="""
                const $=s=>document.querySelector(s),fmt=n=>'₩'+n.toLocaleString('en-US');
                const local=false,admin=false,config={business:[
                  {label:'상호명',value:'Example Studio'},{label:'사업자등록번호',value:'123-00-00000'},
                  {label:'사업장 주소',value:'서울특별시 영등포구 예시로 123 456호'},
                  {label:'전화번호',value:'010-0000-0000'},{label:'이메일',value:'studio@fixture.invalid'}]};
                let student={id:'owner'},passOrdersOwner='owner';
                const passOrders=[{id:'order',status:'refunded',payment_live:1,duration:50,quantity:4,
                  created:1797292800,amount:190000,refunded_amount:80000,has_payment_receipt:1,has_refund_receipt:1}];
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
            self.assertEqual(actions.all_text_contents(), ['결제 영수증', '환불 내역 보기'])
            page.evaluate("passOrders[0].status='refund_pending';draw()")
            self.assertEqual(actions.all_text_contents(), ['결제 영수증'])
            actions.first.click()
            canvas.wait_for()
            self.assertIn('Payment Receipt', body.locator('h1').text_content())
            page.locator('#closeReceiptPreview').click()
            canvas.wait_for(state='detached')
            page.evaluate("passOrders[0].has_payment_receipt=0;draw()")
            self.assertEqual(actions.count(), 0)
            page.evaluate("passOrders[0].status='refunded';draw()")
            self.assertEqual(actions.all_text_contents(), ['환불 내역 보기'])
            page.evaluate("passOrders[0].has_refund_receipt=1;"
                          "student.id='elsewhere';viewOrderReceipt('order','refund')")
            self.assertEqual(page.evaluate('calls.length'), 5)
            self.assertEqual(page.evaluate('receiptArchiveSummary(refund)'), '환불 영수증 · 2026-12-21 · ₩190,000')
            page.evaluate('''async()=>{
                const article=make('article','receipt-preview-body');
                buildManualReceipt({...refund,buyer:'김'.repeat(100)},article);
                await renderReceiptCanvas(article);
            }''')
