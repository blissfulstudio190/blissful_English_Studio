// Paste into a private Google Apps Script project. Keep existing script properties.
// Verification only: this code cannot issue passes.
function testStudioRelay() {
  const p=PropertiesService.getScriptProperties();
  const token=p.getProperty('BANKAPI_RELAY_TOKEN');
  if(!token||token.length<32)throw new Error('Missing private BANKAPI_RELAY_TOKEN.');
  const response=UrlFetchApp.fetch('https://blissful-english.onrender.com/api/internal/bankapi/preview',{
    method:'post',contentType:'application/json',muteHttpExceptions:true,followRedirects:false,
    headers:{Authorization:'Bearer '+token,'X-Booking-Request':'1'},
    payload:JSON.stringify({operation:'ping'})
  });
  let result={};try{result=JSON.parse(response.getContentText());}catch(_){}
  if(response.getResponseCode()!==200||result.ok!==true||result.mode!=='read_only'||result.issued!==0)throw new Error('Relay verification failed: HTTP '+response.getResponseCode());
  Logger.log('SUCCESS: Studio relay connected (read-only)');
}
