// Analytics only receives allowlisted fields, never form values or raw URLs.
const GA_ID='G-YWMWYKKNP3';
const GA_VIEWS={account:['/','Home'],about:['/public/about','About Blissful Studio'],board:['/public/student-board','Community'],dailyBeatitudes:['/public/beatitudes','The Beatitudes'],reviews:['/public/reviews','Reviews'],loginPage:['/?page=login','Sign in'],signupPage:['/?page=signup','Create account'],guestTrialPage:['/?page=trial','Trial lesson'],student:['/?page=booking','Book a lesson'],myLessons:['/?page=learning','Learning'],profile:['/?page=profile','Account'],passes:['/?page=passes','Lesson passes'],cart:['/?page=cart','Cart'],checkout:['/?page=order','Checkout'],orderReceived:['/?page=order-received','Order received'],sevenBeatitudes:['/?page=seven-days-beatitudes','Favbread'],studentJournalPage:['/?page=my-journal','My Journal'],teacherReaderPage:['/?page=reader','Reader'],studentMaterialsPage:['/?page=materials','Lesson Materials'],learningNotes:['/?page=learning&tab=lessons','Lesson Notes'],learningVocabulary:['/?page=learning&tab=vocab','My Vocabulary'],learningOPIc:['/?page=learning&tab=opic','OPIc'],learningTOEIC:['/?page=learning&tab=toeic-speaking','TOEIC Speaking']};
const GA_MEMBER_VIEWS=new Set(['myLessons','learningNotes','learningVocabulary','learningOPIc','learningTOEIC','studentJournalPage','teacherReaderPage','studentMaterialsPage','student','profile','passes','cart','checkout','orderReceived']);
const GA_LEARNING_VIEWS={journey:'myLessons',lessons:'learningNotes',vocab:'learningVocabulary',materials:'studentMaterialsPage',opic:'learningOPIc',toeicSpeaking:'learningTOEIC'};
const GA_TOPICS={business_english:['business english','business','비즈니스 영어','비지니스 영어','비즈니스','비지니스','직장인 영어','비즈니스 회화'],opic:['opic','o pic','오픽'],toeic_speaking:['toeic speaking','toeic','토익스피킹','토익 스피킹','토스','토쓰','toss'],conversation:['english conversation','conversation','일상 회화','영어회화','일상 영어','일상 영어회화'],movie_english:['movie english','movie','film','영화 영어','영화'],reading:['reading','book recommendations','책','영어 원서','원서 읽기'],vocabulary:['vocabulary','vocab','단어','어휘'],pronunciation:['pronunciation','shadowing','쉐도잉','발음'],grammar:['grammar','문법'],listening:['listening','듣기'],speaking:['speaking','말하기']};
const GA_EXTENSIONS=['pdf','png','jpg','jpeg','txt','docx','xlsx','pptx','mp3','wav','m4a','webm','ogg'];
const GA_AREAS=['beatitudes','student_board','lesson_material','lesson_note','other'];
const GA_CHANNELS=['google','google_maps','naver','daangn','instagram','facebook','youtube','kakao','tiktok','bing','threads','x'];
const GA_MEDIA=['organic','social','referral','cpc','qr','email'];
const GA_REF_HOSTS={google:'www.google.com',google_maps:'maps.google.com',naver:'www.naver.com',daangn:'www.daangn.com',instagram:'www.instagram.com',facebook:'www.facebook.com',youtube:'www.youtube.com',kakao:'www.kakao.com',tiktok:'www.tiktok.com',bing:'www.bing.com',threads:'www.threads.com',x:'x.com'};
const GA_PRICES={'25:4':100000,'25:8':192000,'50:4':190000,'50:8':370000,'100:4':360000,'100:8':700000,'50:1':24000};
// Passes bought one by one. Each quantity has one price next to its bundle or trial price.
const GA_SINGLE_PRICES={'25:1':30000,'25:2':60000,'25:3':90000,'25:4':100000,'25:5':125000,'25:6':150000,'25:7':175000,'25:8':192000,'25:9':217000,'25:10':242000,'25:11':267000,'25:12':292000,'50:1':50000,'50:2':100000,'50:3':150000,'50:4':190000,'50:5':238000,'50:6':286000,'50:7':334000,'50:8':370000,'50:9':418000,'50:10':466000,'50:11':514000,'50:12':562000,'100:1':95000,'100:2':190000,'100:3':285000,'100:4':360000,'100:5':450000,'100:6':540000,'100:7':630000,'100:8':700000,'100:9':790000,'100:10':880000,'100:11':970000,'100:12':1060000};
function gaPassPrice(sku,value){return GA_PRICES[sku]===value||GA_SINGLE_PRICES[sku]===value;}
function gaTopic(value,exact=false){const text=String(value||'').normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ').trim();for(const [key,aliases] of Object.entries(GA_TOPICS))if(aliases.some(a=>exact?text===a:text.includes(a)))return key;return 'other';}
function gaNumber(v,min,max){return Number.isInteger(v)&&v>=min&&v<=max;}
function gaClean(name,p={}){if(!p||typeof p!=='object')return null;switch(name){
 case 'page_view':case 'trial_interest':case 'generate_lead':case 'sign_up':case 'scroll':case 'cart_added':case 'checkout_started':case 'order_submitted':case 'signup_email_verified':case 'signup_phone_verified':return {};
 case 'view_search_results':return ['beatitudes','student_board'].includes(p.search_area)&&([...Object.keys(GA_TOPICS),'other'].includes(p.search_term))?{search_area:p.search_area,search_term:p.search_term}:null;
 case 'file_download':return GA_EXTENSIONS.includes(p.file_extension)&&[...Object.keys(GA_TOPICS),'other'].includes(p.material_topic)&&GA_AREAS.includes(p.material_area)?{file_extension:p.file_extension,file_name:p.material_topic+'.'+p.file_extension,material_topic:p.material_topic,material_area:p.material_area}:null;
 case 'lesson_booked':case 'trial_booked':return [25,30,50,60,90,100,120].includes(p.duration)&&gaNumber(p.lesson_count,1,13)&&['online','in_person'].includes(p.lesson_mode)&&['online','yeongdeungpo','bangbae','mixed'].includes(p.lesson_location)?{duration:p.duration,lesson_count:p.lesson_count,lesson_mode:p.lesson_mode,lesson_location:p.lesson_location}:null;
 case 'purchase':{const sku=p.duration+':'+p.quantity;return gaPassPrice(sku,p.value)&&/^[a-f0-9]{64}$/.test(p.transaction_id||'')?{transaction_id:p.transaction_id,currency:'KRW',value:p.value,items:[{item_id:'pass_'+sku.replace(':','_'),item_name:p.quantity===1&&p.value===GA_PRICES['50:1']?'50 min trial lesson':p.duration+' min lesson pass / '+p.quantity+' sessions',price:p.value,quantity:1}]}:null;}
 case 'support_open':case 'support_handoff':return {};
 case 'support_started':return ['ai','agent'].includes(p.method)?{method:p.method}:null;
 case 'outbound_click':return GA_CHANNELS.includes(p.provider)?{provider:p.provider}:null;
 // A journal shared as pictures: only how and in which size.
 case 'share':return ['instagram','save'].includes(p.method)&&['journal_post','journal_story'].includes(p.content_type)?{method:p.method,content_type:p.content_type}:null;
 case 'studio_engagement':return gaNumber(p.engagement_time_msec,1000,1800000)?{engagement_time_msec:p.engagement_time_msec}:null;
 default:return null;
}}
function gaChannel(host){host=String(host||'').toLowerCase();const names={google:['google.com','google.co.kr'],naver:['naver.com'],daangn:['daangn.com','karrotmarket.com','karrot.com'],instagram:['instagram.com'],facebook:['facebook.com','fb.com'],youtube:['youtube.com','youtu.be'],kakao:['kakao.com','daum.net'],tiktok:['tiktok.com'],bing:['bing.com'],threads:['threads.com','threads.net'],x:['x.com','twitter.com']};for(const [k,domains] of Object.entries(names))if(domains.some(d=>host===d||host.endsWith('.'+d)))return k;return '';}

// Only canonical, non-identifying acquisition values are retained.
function gaAcquisition(url,referrer){
 let source='',medium='',ref='';
 try{const r=new URL(referrer);if(r.origin!==url.origin){const channel=gaChannel(r.hostname);if(channel){ref='https://'+GA_REF_HOSTS[channel]+'/';source=channel;medium=['google','naver','bing'].includes(channel)?'organic':['instagram','facebook','youtube','kakao','tiktok','threads','x'].includes(channel)?'social':'referral';}}}catch(_){}
 const supplied=(url.searchParams.get('utm_source')||'').toLowerCase();
 const normalized=({karrot:'daangn',daum:'kakao',twitter:'x'})[supplied]||supplied;
 const suppliedMedium=(url.searchParams.get('utm_medium')||'').toLowerCase();
 if(GA_CHANNELS.includes(normalized)){source=normalized;medium=GA_MEDIA.includes(suppliedMedium)?suppliedMedium:'referral';}
 return {source,medium,ref};
}
