// Purchase and manual receipt presentation/export.
function orderDate(r){let t=Number(r.created);if(!Number.isFinite(t)||t<=0)return '기록 없음';return new Date(studioTimestampMillis(t)).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true})}
function receiptOrderDate(r){
 const t=studioTimestampMillis(r.created);
 return (t>0&&seoulDateTimeLabel(t,{padded:true}))||'기록 없음';
}
function receiptDisplayNumber(order){if(order.display_number)return order.display_number;const raw=String(order.id||'');const match=raw.match(/^(?:bank|bundle|card)_([a-f0-9]{32})$/i);return match?'BES-'+match[1].slice(-12).toUpperCase():raw;}
function receiptPaymentMethod(r){if(r.payment_method==='bank')return '계좌이체';const method=String(r.payment_detail||'').trim();return ({Card:'카드결제','Bank transfer':'계좌이체','Virtual account':'가상계좌','Mobile phone':'휴대폰결제','Easy pay':'간편결제',카드:'카드결제',계좌이체:'계좌이체',가상계좌:'가상계좌',휴대폰:'휴대폰결제',간편결제:'간편결제'})[method]||(method&&method!=='Unknown'?method:'결제수단 기록 없음');}
// Listed lesson prices are VAT-inclusive. Round the supply value to whole won
// and derive tax as the remainder so the two lines always sum to payment.
function appendReceiptIssuer(el,issuer){
 const currentContact=config.supportContact||{label:'고객센터',value:'/contact'};
 const entries=[...issuer.filter(v=>!['카카오톡','카카오톡 채널','고객센터'].includes(v.label)),currentContact];
 if(!entries.some(v=>v.label==='인스타그램'&&v.value))entries.push({label:'인스타그램',value:'@blissful_studio_190'});
 for(const group of [['상호명','사업자등록번호'],['사업장 주소'],['전화번호','이메일'],['카카오톡 채널','고객센터','인스타그램']]){
  const line=group.map(label=>entries.find(v=>v.label===label&&v.value)).filter(Boolean).map(v=>v.label+' '+v.value).join(' · ');
  if(line)el.append(make('p','receipt-issuer',line));
 }
}
function appendReceiptVat(el,amount){
 const total=Number(amount);
 if(!Number.isSafeInteger(total)||total<0)return;
 const supply=Math.round(total*10/11),vat=total-supply;
 for(const [label,value] of [['공급가액',supply],['부가세 (10%)',vat]]){
  const line=make('div','receipt-line receipt-tax-line');line.append(make('span','',label),make('b','',fmt(value)));el.append(line);
 }
}
function initReceiptBody(el,title,amount,order=false,totalLabel='총 결제금액'){
 el.replaceChildren();el.classList.remove('receipt-rendered');if(order)el.classList.remove('study-certificate');el.classList.add('compact-purchase-receipt');
 const logo=make('img','receipt-wordmark receipt-site-banner');logo.src='/static/top-banner.webp';logo.alt='Blissful English Studio';logo.width=2048;logo.height=240;if(order)logo.loading='eager';
 el.append(logo,make('h1','',title));
 const total=make('div','receipt-line receipt-total');total.append(make('span','',totalLabel),make('b','',amount));el.append(total);
}
function appendReceiptField(el,label,value){const line=make('div','receipt-line');line.append(make('span','',label),make('b','',value));el.append(line)}
function buildOrderReceipt(r,el,sample,cash=false){
 if(!r.amount||!['demo','paid'].includes(r.status))return;
 const preview=globalThis.studioSampleSession;
 if(preview)initReceiptBody(el,cash?'샘플 현금영수증 · 증빙 불가':'샘플 영수증 · 증빙 불가',fmt(r.amount),true);
 else initReceiptBody(el,sample?'테스트 영수증 — 실제 결제 없음':'영수증 · Payment Receipt',sample?'₩0 (테스트)':fmt(r.amount),true);
 const business=Array.isArray(config.business)?config.business:[];
 appendReceiptVat(el,sample?0:r.amount);
 const fields=[[r.paid_at?'결제 확인일시':'주문일시',receiptOrderDate({created:r.paid_at||r.created})],['구매자',student.name],['구매 항목',Number(r.amount)===1?'1원 결제 테스트 수강권 ('+r.duration+'분 × '+r.quantity+'회 · 실제 수업 예약 불가)':'영어 수업 '+orderPasses(r)],['결제수단',receiptPaymentMethod(r)],['주문번호',receiptDisplayNumber(r)]];
 for(const [label,value] of fields){appendReceiptField(el,label,value)}
 if(!preview)appendReceiptIssuer(el,business);
 el.append(make('p','receipt-notice',preview?'실제 결제나 영수증 발급이 이루어지지 않았습니다.':sample?'테스트용이며 결제 증빙으로 사용할 수 없습니다.':Number(r.amount)===1?'실제 1원 결제 확인용 · 실제 수업 예약 불가':'위 금액을 정히 영수하였습니다.'));
 return true
}
function isSampleReceipt(r){
 return r.status==='demo'||r.payment_live===0||(r.payment_live!==1&&(config.demo||config.test));
}
// One policy for receipt links in checkout completion and purchase history.
function orderReceiptButtons(order){
 if(!order||!student)return [];
 const result=[],refunded=order.status==='refunded',holding=order.status==='refund_pending';
 const member=!student.guest_trial,archived=!!(order.has_payment_receipt||order.has_refund_receipt);
 if(member&&Number(order.amount)>0&&(['demo','paid'].includes(order.status)||((refunded||holding)&&!local&&archived)))
  result.push(button(refunded||holding?'결제 영수증':'영수증 보기','secondary',()=>viewOrderReceipt(order.id)));
 if(refunded){
  if(member&&!local&&order.has_refund_receipt)
   result.push(button('환불 영수증','secondary',()=>viewOrderReceipt(order.id,'refund')));
  else result.push(button('환불 내역 보기','secondary',()=>showRefundHistory(order)));
 }
 return result;
}
let previewOrderId=null,previewReceiptKind='payment',receiptPreviewEpoch=0;
async function storedOrderReceipt(order,el,owner,kind){
 if(!order||student?.id!==owner||admin)return false;
 if(globalThis.studioSampleSession)return buildOrderReceipt(order,el,false,kind==='cash');
 const refund=kind==='refund';
 if(refund&&(local||order.status!=='refunded'||!order.has_refund_receipt))return false;
 const sample=isSampleReceipt(order);
 if(local||(sample&&!order.has_payment_receipt&&!order.has_refund_receipt))return buildOrderReceipt(order,el,sample);
 const out=await api('student/order-receipts',refund?{id:order.id,kind}:{id:order.id});
 if(student?.id!==owner||admin)return false;
 if(out.receipt?.order_id!==order.id||(out.receipt.kind==='refund')!==refund)throw Error('주문과 영수증 정보를 확인해 주세요.');
 buildManualReceipt(out.receipt,el);
 return out.receipt;
}
async function viewOrderReceipt(id,kind='payment'){
 const el=$('#receiptPreviewBody'),dialog=$('#receiptPreviewDialog'),owner=student?.id;
 const epoch=++receiptPreviewEpoch;
 try{
  const scratch=make('article','receipt-preview-body');if(!await storedOrderReceipt(studentOrderById(id),scratch,owner,kind)||epoch!==receiptPreviewEpoch||student?.id!==owner||admin)return;
  el.replaceChildren(...scratch.childNodes);el.classList.remove('receipt-rendered','study-certificate');el.classList.add('compact-purchase-receipt');previewOrderId=id;
  previewReceiptKind=kind;
  const heading=dialog.querySelector('h2'),title=kind==='refund'?'환불 영수증':'결제 영수증';
  dialog.setAttribute('aria-label',title);
  if(heading)heading.textContent=title;
  if(!dialog.open)dialog.showModal();
  if(globalThis.studioStudentPreview){$('#printReceiptPreview').hidden=true;return;}
  const canvas=await renderReceiptCanvas(el);
  if(epoch!==receiptPreviewEpoch||student?.id!==owner||previewOrderId!==id||!dialog.open||admin)return;
  el.append(canvas);el.classList.add('receipt-rendered');
 }catch(e){if(epoch===receiptPreviewEpoch&&student?.id===owner&&!admin)studioProblem(e.message||'영수증을 불러오지 못했습니다.');console.warn('Receipt preview rendering failed',e);}
}
function receiptFilename(order){const name=[student?.english_first_name,student?.english_last_name].filter(Boolean).join('').replace(/[^\p{L}\p{N}'-]/gu,'')||'Member';const stamp=Number(order?.paid_at||order?.created);const day=Number.isFinite(stamp)&&stamp>0?seoulDayKey(studioTimestampMillis(stamp)):today();return name+'-'+day+'-receipt.pdf';}
function buildManualReceipt(r,el,preview=false){
 const refund=r.kind==='refund';
 const fields=[];
 if(refund){
  const remaining=r.original_amount-r.amount;
  initReceiptBody(el,(remaining>0?'부분 환불':'환불')+' 영수증 · Refund Receipt',fmt(r.amount),false,'환불 금액');
  fields.push(['환불일',r.refunded_on],['원 결제금액',fmt(r.original_amount)],['환불 후 결제금액',fmt(remaining)]);
 }else{
  initReceiptBody(el,'영수증 · Payment Receipt',fmt(r.amount));
  appendReceiptVat(el,r.amount);
 }
 fields.push(['결제일',r.paid_on||''],['구매자',r.buyer],['구매 항목',r.item],['결제수단',r.method]);
 if(r.order_number)fields.push(['주문번호',r.order_number]);
 if(refund)fields.push(['결제 영수증 번호',r.original_receipt_id],['환불 영수증 번호',r.id]);
 else fields.push(['영수증 번호',r.id||'발행 시 부여'],['발행일',r.issued_at?receiptOrderDate({created:r.issued_at}):'발행 시 확정']);
 for(const [label,value] of fields){appendReceiptField(el,label,value)}
 let issuer=Array.isArray(config.business)?config.business:[];if(r.issuer){try{issuer=JSON.parse(r.issuer)}catch{}}
 for(const label of ['전화번호','사업장 주소','이메일']){if(!issuer.some(v=>v.label===label&&v.value)){const field=(config.business||[]).find(v=>v.label===label&&v.value);if(field)issuer=[...issuer.filter(v=>v.label!==label),field];}}
 appendReceiptIssuer(el,issuer);
 el.append(make('p','receipt-notice',preview?'미리보기 · 아직 발행되지 않았습니다.':r.voided_at?'발행 취소된 영수증 · 보관용':refund?'위 금액을 환불하였습니다.':r.order_id&&Number(r.amount)===1?'실제 1원 결제 확인용 · 실제 수업 예약 불가':'위 금액을 정히 영수하였습니다.'));
}
async function downloadReceiptPDF(el,filename,allowed){
 if(!allowed())return;
 const cv=await renderReceiptCanvas(el);
 const jpeg=await new Promise((resolve,reject)=>cv.toBlob(b=>b?resolve(b):reject(Error('PDF image export failed')),'image/jpeg',.97));
 const blob=receiptPdfBlob(new Uint8Array(await jpeg.arrayBuffer()),cv.width,cv.height);
 if(!allowed())return;
 downloadStudioBlob(blob,filename,30000);
}
async function downloadManualReceipt(r,el,identity){
 return downloadReceiptPDF(el,r.id+'-receipt.pdf',()=>qaIdentity()===identity);
}
async function showManualReceiptCanvas(article){
 const marker=article.firstElementChild;try{const canvas=await renderReceiptCanvas(article);if(article.firstElementChild!==marker||article.hidden||!article.isConnected)return;article.append(canvas);article.classList.add('receipt-rendered');}catch(e){console.warn('Manual receipt preview rendering failed',e)}
}
function viewManualReceipt(r){
 const identity=qaIdentity();if(!identity||(r.voided_at&&!admin))return;
 let d=$('#manualReceiptViewDialog');if(!d){d=make('dialog');d.id='manualReceiptViewDialog';d.setAttribute('aria-label','수동 발행 영수증');document.body.append(d)}
 const title=r.kind==='refund'?'환불 영수증':'결제 영수증';
 d.setAttribute('aria-label',title);
 d.replaceChildren();const head=make('div','month');head.append(make('h2','',title),button('닫기','secondary',()=>d.close()));const article=make('article','receipt-preview-body');buildManualReceipt(r,article);
 const status=make('p','message');status.setAttribute('role','status');
 const save=button('PDF 저장','primary',async()=>{if(qaIdentity()!==identity)return;save.disabled=true;try{await downloadManualReceipt(r,article,identity)}catch(e){status.textContent='PDF를 생성하지 못했습니다. 다시 시도해 주세요.'}finally{save.disabled=false}});
 d.append(head,article,save,status);showStudioViewDialog(d);void showManualReceiptCanvas(article);
}
// Manual refunds store a positive amount. Provider transactions are already signed.
function manualEntryAmount(entry){
 return entry.kind==='refund'?-entry.amount:entry.amount;
}
function renderStudentManualTransactions(){
 let host=$('#studentManualTransactions');if(!host){host=make('section');host.id='studentManualTransactions';$('#passHistoryCard').append(host)}
 host.replaceChildren();const rows=student&&!admin&&passOrdersOwner===student.id?studentManualTransactions:[];
 host.hidden=!rows.length;if(!rows.length)return;
 host.append(make('h3','','수동 등록 결제 및 환불 내역'));
 for(const r of rows)host.append(purchaseRow(make('b','',r.description),make('span','',fmt(manualEntryAmount(r))),
  make('span','',r.day),make('span','pill',r.method+' · '+(r.kind==='refund'?'환불':'결제')),make('div','history-actions'),r.kind));
}
function renderStudentManualReceipts(){
 let host=$('#studentManualReceipts');if(!host){host=make('section');host.id='studentManualReceipts';$('#passHistoryCard').append(host)}
 host.replaceChildren();const rows=student&&!admin&&passOrdersOwner===student.id?manualPaymentReceipts:[];host.hidden=!rows.length;if(!rows.length)return;
 host.append(make('h3','','별도 발행 영수증'));
 for(const r of rows){
  const actions=make('div','history-actions');
  actions.append(button('영수증 보기','secondary',()=>viewManualReceipt(r)));
  host.append(purchaseRow(make('b','',r.item),make('span','',fmt(r.amount)),make('span','',r.paid_on),make('span','pill','영수증 발행'),actions,'receipt'));
 }
}
function receiptArchiveSummary(r){
 const refund=r.kind==='refund';
 const day=refund?r.refunded_on:r.paid_on;
 return (refund?'환불 영수증':'결제 영수증')+' · '+day+' · '+fmt(r.amount)+(r.voided_at?' · 발행 취소':'');
}
function openManualReceiptManager(owner){
 if(!admin||student||local||config.review||!owner?.id)return;
 const viewAtOpen=currentStudioView;
 const active=()=>qaIdentity()==='teacher'&&currentStudioView===viewAtOpen&&
  (viewAtOpen==='accountingPage'||isManagedStudent(owner.id));
 if(!active())return;
 const d=studioFormDialog('manualReceiptDialog','manualReceiptHeading');
 if(d.open)return;
 d.replaceChildren();const head=make('div','month'),heading=make('h2','','영수증 발행 및 보관 내역');heading.id='manualReceiptHeading';
 const caption=make('div','studio-heading-caption');
 caption.append(heading,make('p','tiny','수납 확인용 영수증입니다. 수강권을 지급하거나 매출을 중복 기록하지 않으며 국세청 현금영수증은 별도입니다.'));
 head.append(caption,button('닫기','secondary',()=>d.close()));d.append(head);
 const f=make('form'),fields={};
 function field(label,name,type,value,max){const l=make('label','',label),input=make('input');input.type=type;input.name=name;input.value=value||'';input.required=true;if(max)input.maxLength=max;l.append(input);f.append(l);fields[name]=input;return input}
 field('구매자','buyer','text',owner.name||'',100);const paid=field('결제일','paid_on','date',today());paid.max=today();const itemLabel=make('label','','구매 수강권'),itemChoice=make('select');itemChoice.name='item_choice';itemChoice.required=true;itemChoice.append(new Option('수강권 선택',''));const addBundle=(group,name,price)=>{const option=new Option(name+' · '+fmt(price),name);option.dataset.price=String(price);group.append(option)};addBundle(itemChoice,'50분 체험 수업',trialPrice);
 for(const [minutes,quantities] of Object.entries(bundlePrices)){const group=make('optgroup');group.label=minutes+'분 수강권';for(const [quantity,price] of Object.entries(quantities)){addBundle(group,minutes+'분 수강권 × '+quantity+'회',price)}itemChoice.append(group)}
 for(const [minutes,quantities] of Object.entries(singlePrices)){const group=make('optgroup');group.label=minutes+'분 낱개';for(const [quantity,price] of Object.entries(quantities))addBundle(group,minutes+'분 낱개 수강권 × '+quantity+'회',price);itemChoice.append(group)}
 itemChoice.append(new Option('기타 (직접 입력)','custom'));itemLabel.append(itemChoice);f.append(itemLabel);
 const customItem=field('기타 구매 항목','item','text','',160),customLabel=customItem.parentElement;
 const amount=field('결제금액 (원)','amount','number','');amount.min='1';amount.max='100000000';amount.step='1';
 const syncItem=(fillPrice=false)=>{const custom=itemChoice.value==='custom';customLabel.hidden=!custom;customLabel.classList.toggle('hidden',!custom);customItem.disabled=!custom;customItem.required=custom;if(!custom)customItem.value='';if(fillPrice)amount.value=itemChoice.selectedOptions[0]?.dataset.price||'';};
 itemChoice.addEventListener('change',()=>{syncItem(true);preview.hidden=true;confirmBox.checked=false;});syncItem();
 f.append(make('p','tiny','선택한 수강권의 결제금액이 자동 입력됩니다. 실제 수납 금액에 맞게 수정할 수 있습니다.'));
 const methodLabel=make('label','','결제수단'),method=make('select');for(const m of ['계좌이체','카드결제','현금','기타'])method.append(new Option(m,m));methodLabel.append(method);f.append(methodLabel);
 const confirmLabel=make('label','check'),confirmBox=make('input');confirmBox.type='checkbox';confirmBox.required=true;confirmLabel.append(confirmBox,document.createTextNode('실제 수납된 금액과 내용을 확인했습니다.'));f.append(confirmLabel);
 const status=make('p','message');status.setAttribute('role','status');const preview=make('article','receipt-preview-body');preview.hidden=true;
 const actions=make('div','board-actions'),issue=submitButton('영수증 발행');
 let requestId=crypto.randomUUID();const valid=()=>d.open&&active()&&d.contains(f);
 const value=()=>({owner:owner.id,buyer:fields.buyer.value.trim(),paid_on:paid.value,item:itemChoice.value==='custom'?customItem.value.trim():itemChoice.value,amount:Number(amount.value),method:method.value,confirmed:confirmBox.checked,request_id:requestId});
 const previewButton=button('미리보기','secondary',()=>{if(!fields.buyer.reportValidity()||!paid.reportValidity()||!itemChoice.reportValidity()||(!customItem.disabled&&!customItem.reportValidity())||!amount.reportValidity())return;buildManualReceipt(value(),preview,true);preview.hidden=false;void showManualReceiptCanvas(preview)});
 actions.append(previewButton,issue);f.append(actions,status,preview);d.append(f);
 const list=make('div','manual-receipt-list');d.append(list);
 function paint(rows){if(!valid())return;list.replaceChildren(make('h3','','전체 영수증 발행 내역'));if(!rows.length)list.append(make('p','tiny','아직 발행한 영수증이 없습니다.'));for(const r of rows){const row=make('div','admin-row'),info=make('div');info.append(make('b','',r.item),make('p','tiny',receiptArchiveSummary(r)));const controls=make('div','studio-action-group');controls.append(button('보기 / PDF','secondary',()=>viewManualReceipt(r)));row.append(info,controls);if(!r.voided_at&&!r.order_id){const cancel=button('발행 취소','secondary',async()=>{if(cancel.disabled||!valid()||!confirm('이 영수증의 발행을 취소할까요? 결제나 수강권에는 영향이 없습니다.'))return;cancel.disabled=true;try{const out=await api('admin/manual-receipts',{owner:owner.id,action:'void',id:r.id});if(!valid())return;paint(out.receipts);status.textContent='영수증 발행이 취소되었어요.'}catch(e){if(valid())status.textContent=e.message}finally{cancel.disabled=false}});controls.append(cancel)}list.append(row)}}
 f.addEventListener('input',()=>{preview.hidden=true;});
 f.onsubmit=async e=>{e.preventDefault();if(issue.disabled)return;if(!valid()){setStudioNotice(status,reselectStudentMessage,'error');return}issue.disabled=true;status.textContent='';try{const out=await api('admin/manual-receipts',value());if(!valid())return;paint(out.receipts);f.reset();syncItem();fields.buyer.value=owner.name||'';paid.value=today();requestId=crypto.randomUUID();preview.hidden=true;status.textContent='영수증이 발행되었어요. 회원 구매내역에서도 확인할 수 있습니다.'}catch(err){if(valid())status.textContent=err.message}finally{issue.disabled=false}};
 showStudioViewDialog(d);api('admin/manual-receipts?owner='+encodeURIComponent(owner.id)).then(out=>paint(out.receipts)).catch(e=>{if(valid())status.textContent=e.message});
}
const RECEIPT_A4_WIDTH=210*72/25.4,RECEIPT_A4_HEIGHT=297*72/25.4;
function receiptPdfBlob(image,width,height){
 const enc=new TextEncoder(),parts=[],offsets=[0];let size=0;
 function add(value){const bytes=typeof value==='string'?enc.encode(value):value;parts.push(bytes);size+=bytes.length;}
 function obj(n,body){offsets[n]=size;add(n+' 0 obj\n');add(body);add('\nendobj\n');}
 add('%PDF-1.4\n');
 obj(1,'<< /Type /Catalog /Pages 2 0 R >>');
 obj(2,'<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
 obj(3,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+RECEIPT_A4_WIDTH.toFixed(5)+' '+RECEIPT_A4_HEIGHT.toFixed(5)+'] /Resources << /XObject << /Receipt 4 0 R >> >> /Contents 5 0 R >>');
 offsets[4]=size;add('4 0 obj\n<< /Type /XObject /Subtype /Image /Width '+width+' /Height '+height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+image.length+' >>\nstream\n');add(image);add('\nendstream\nendobj\n');
 const paint='q\n'+RECEIPT_A4_WIDTH.toFixed(5)+' 0 0 '+RECEIPT_A4_HEIGHT.toFixed(5)+' 0 0 cm\n/Receipt Do\nQ\n';obj(5,'<< /Length '+enc.encode(paint).length+' >>\nstream\n'+paint+'endstream');
 const xref=size;add('xref\n0 6\n0000000000 65535 f \n');for(let i=1;i<=5;i++)add(String(offsets[i]).padStart(10,'0')+' 00000 n \n');add('trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
 return new Blob(parts,{type:'application/pdf'});
}
async function renderReceiptCanvas(el){
 try{await el.querySelector('.receipt-wordmark').decode()}catch{}
 if(document.fonts?.ready)await document.fonts.ready;
 const W=RECEIPT_A4_WIDTH,H=RECEIPT_A4_HEIGHT,cv=document.createElement('canvas'),scale=3;
 cv.width=Math.round(W*scale);cv.height=Math.round(H*scale);cv.className='receipt-a4-canvas';cv.setAttribute('aria-hidden','true');
 const g=cv.getContext('2d');if(!g)throw Error('PDF canvas unavailable');
 g.scale(cv.width/W,cv.height/H);g.fillStyle='#fff';g.fillRect(0,0,W,H);
 const left=58,right=W-58,w=right-left,center=W/2;
 const font=(n,bold=false)=>{g.font=(bold?'600 ':'400 ')+n+'px "Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",Arial,sans-serif';};
 const text=(s,x,y,n=11,color='#39323d',align='left',bold=false)=>{font(n,bold);g.fillStyle=color;g.textAlign=align;g.textBaseline='top';g.fillText(String(s??''),x,y);};
 const wrap=(s,max)=>{const lines=[];let line='';for(const ch of Array.from(String(s??''))){if(line&&g.measureText(line+ch).width>max){lines.push(line);line=ch;}else line+=ch;}if(line)lines.push(line);return lines.length?lines:[''];};
 const rule=(y,color='#e3dce8')=>{g.strokeStyle=color;g.lineWidth=.65;g.beginPath();g.moveTo(left,y);g.lineTo(right,y);g.stroke();};
 const logo=el.querySelector('.receipt-wordmark');
 let y=65;
 if(logo?.naturalWidth){const k=Math.min(w/logo.naturalWidth,82/logo.naturalHeight),lw=logo.naturalWidth*k,lh=logo.naturalHeight*k;g.drawImage(logo,center-lw/2,y,lw,lh);y+=lh+20;}else{text('Blissful English Studio',center,y,16,'#503264','center',true);y+=34;}
 const heading=el.querySelector('h1').textContent;
 const headingFont='400 20px Georgia,"Gowun Dodum","Times New Roman","Malgun Gothic",serif';
 try{if(document.fonts?.load)await Promise.all([document.fonts.load('400 20px "Gowun Dodum"',heading),document.fonts.load('400 20px Georgia',heading)])}catch{}
 g.font=headingFont;g.fillStyle='#503264';g.textAlign='center';g.textBaseline='top';g.fillText(heading,center,y);y+=43;
 const total=el.querySelector('.receipt-total');g.fillStyle='#eee7f5';g.fillRect(left,y,w,60);text(total.firstElementChild.textContent,left+17,y+23,11,'#665575');text(total.lastElementChild.textContent,right-17,y+17,23,'#503264','right');y+=76;
 const rows=[...el.querySelectorAll('.receipt-line:not(.receipt-total)')];
 const footerRows=[...el.querySelectorAll('.receipt-issuer,.receipt-notice')];
 font(9);const footerLines=footerRows.map(row=>wrap(row.textContent,w));
 const footerHeight=footerLines.reduce((n,lines)=>n+lines.length*14+5,0);
 const footerLimit=H-58-footerHeight;
 let footerY=footerLimit;
 let rowFont=12,rowHeight=46,lineHeight=18,prepared;
 for(;;){
  font(rowFont);prepared=rows.map(row=>({label:row.firstElementChild.textContent,lines:wrap(row.lastElementChild.textContent,w-145)}));
  const height=prepared.reduce((sum,row)=>sum+Math.max(rowHeight,row.lines.length*lineHeight+22),0);
  if(y+height<=footerY-25)break;
  if(rowFont<=9)throw Error('Receipt too long for one page');
  rowFont--;rowHeight-=5;lineHeight-=1;
 }
 for(const row of prepared){
  const h=Math.max(rowHeight,row.lines.length*lineHeight+22),top=y+(h-row.lines.length*lineHeight)/2;
  text(row.label,left+2,top,rowFont,'#6c6473');
  row.lines.forEach((line,i)=>text(line,right-2,top+i*lineHeight,rowFont,'#302b36','right'));
  y+=h;rule(y);
 }
 footerY=Math.min(footerLimit,y+39);
 let fy=footerY;
 for(const lines of footerLines){for(const line of lines){text(line,center,fy,9,'#665e70','center');fy+=14;}fy+=5;}
 return cv;
}
async function exportReceiptPDF(el,filename,owner){
 return downloadReceiptPDF(el,filename,()=>student?.id===owner&&!admin);
}
async function printOrder(id){
 if(globalThis.studioStudentPreview)return;
 const button=$('#printReceiptPreview');if(button.disabled||admin)return;
 const el=$('#printReceipt');
 const order=studentOrderById(id);if(!order)return;
 const owner=student.id,kind=previewReceiptKind,epoch=receiptPreviewEpoch;
 button.disabled=true;
 try{
  const receipt=await storedOrderReceipt(order,el,owner,kind);
  if(!receipt||epoch!==receiptPreviewEpoch)return;
  const filename=kind==='refund'?receipt.id+'-refund-receipt.pdf':receiptFilename(order);
  await exportReceiptPDF(el,filename,owner);
 }
 catch(e){if(student?.id===owner&&!admin)studioProblem('영수증 PDF를 생성하지 못했습니다. 다시 시도해 주세요.');}
 finally{button.disabled=false;el.replaceChildren();el.classList.remove('compact-purchase-receipt');}
}
