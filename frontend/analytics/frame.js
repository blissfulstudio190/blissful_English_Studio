if(window.parent===window || navigator.webdriver===true)return;
let started=false, first=true, lastLocation='';
function frameAllowed(){
    try{return localStorage.getItem('blissful.analytics.consent.v1')==='yes' && localStorage.getItem('blissful.analytics.internal.v1')!=='1' && !document.cookie.split(';').some(c=>c.trim()==='blissful_analytics_excluded=1');}catch(_){return false;}
}
function init(locationValue,title,referrer){
    if(started)return true;
    // Mask the blank transport document before the external script runs. The
    // first route is canonical and contains only validated acquisition values.
    // Do not change iframe history after initialization (enhanced measurement).
    try{history.replaceState(null,'',locationValue);document.title=title;}catch(_){return false;}
    started=true;
    window.dataLayer=window.dataLayer||[];
    window.gtag=function(){window.dataLayer.push(arguments);};
    window.gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
    window.gtag('js',new Date());
    window.gtag('config',GA_ID,{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false,page_location:locationValue,page_title:title,page_referrer:referrer,cookie_domain:location.hostname});
    const script=document.createElement('script');script.async=true;script.src='https://www.googletagmanager.com/gtag/js?id='+GA_ID;script.referrerPolicy='no-referrer';document.head.append(script);
    return true;
}
window.addEventListener('message',e=>{
    if(e.origin!==location.origin||e.source!==window.parent||e.data?.type!=='blissful-ga-event'||!frameAllowed())return;
    const m=e.data;
    if(!Object.hasOwn(GA_VIEWS,m.view))return;
    const params=gaClean(m.name,m.params);if(!params)return;
    const [path,title]=GA_VIEWS[m.view],u=new URL(path,location.origin);
    if(first && GA_CHANNELS.includes(m.source) && GA_MEDIA.includes(m.medium)){
        u.searchParams.set('utm_source',m.source);u.searchParams.set('utm_medium',m.medium);
    }
    const referrer=first?(Object.values(GA_REF_HOSTS).some(h=>m.ref==='https://'+h+'/')?m.ref:''):(lastLocation===new URL(path,location.origin).href?'':lastLocation);
    if(!init(u.href,title,referrer))return;
    // Set canonical context for automatically generated events as well as every
    // manual event. The tag never receives the raw parent URL or path.
    const pageContext={page_location:u.href,page_title:title,page_referrer:referrer};
    window.gtag('set',pageContext);
    window.gtag('event',m.name,{...params,...pageContext,send_to:GA_ID});
    lastLocation=new URL(path,location.origin).href;
    first=false;
});
window.parent.postMessage({type:'blissful-ga-ready'},location.origin);
})();
