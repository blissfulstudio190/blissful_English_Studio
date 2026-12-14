// Private Google Apps Script project only. Never commit credentials.
// Read-only diagnostics by default. No scheduled run or studio data transfer
// until the server integration and the relay token have been verified.
function readBankDeposits_() {
  const p=PropertiesService.getScriptProperties();
  const value=k=>{const v=p.getProperty(k);if(!v)throw new Error('Missing property: '+k);return v;};
  const account=value('IBK_ACCOUNT').replace(/-/g,'');
  const pin=value('IBK_ACCOUNT_PASSWORD');
  const identity=value('IBK_IDENTITY');
  const type=value('IBK_ACCOUNT_TYPE');
  const key=value('BANKAPI_KEY'), secret=value('BANKAPI_SECRET');
  if(!/^\d+$/.test(account)||!/^\d{4}$/.test(pin)||
     !((type==='personal'&&/^\d{6}$/.test(identity))||(type==='business'&&/^\d{10}$/.test(identity))))throw new Error('Invalid account configuration.');
  if(p.getProperty('BANKAPI_STOPPED')==='1')throw new Error('Lookup paused. Verify bank settings before resetting BANKAPI_STOPPED.');
  const now=Date.now();
  if(now<Number(p.getProperty('BANKAPI_NEXT_ALLOWED_MS')||0))throw new Error('Account cooldown: do not repeat lookup yet.');
  p.setProperty('BANKAPI_NEXT_ALLOWED_MS',String(now+360000));
  const response=UrlFetchApp.fetch('https://api.bankapi.co.kr/v1/transactions',{
    method:'post',contentType:'application/json',muteHttpExceptions:true,followRedirects:false,
    headers:{Authorization:'Bearer '+key+':'+secret},
    payload:JSON.stringify({bankCode:'IBK',accountNumber:account,accountPassword:pin,residentNumber:identity,accountType:type,
      startDate:Utilities.formatDate(new Date(now-86400000),'Asia/Seoul','yyyyMMdd'),
      endDate:Utilities.formatDate(new Date(now),'Asia/Seoul','yyyyMMdd')})
  });
  const status=response.getResponseCode();
  let data={};try{data=JSON.parse(response.getContentText());}catch(_){}
  const rawCode=data.code||data.error;
  const code=typeof rawCode==='string'&&/^[A-Z_]{1,80}$/.test(rawCode)?rawCode:'UNKNOWN';
  if(status===429){
    const seconds=Math.max(360,Number(data.retryAfterSec)||0);
    p.setProperty('BANKAPI_NEXT_ALLOWED_MS',String(now+seconds*1000));
    throw new Error('BankAPI cooldown: '+seconds+' seconds');
  }
  if(status===400||status===401||status===403||code==='BANK_REJECTED'){
    p.setProperty('BANKAPI_STOPPED','1');
    throw new Error('BankAPI paused: '+status+' '+code);
  }
  if(status!==200||data.success!==true||!Array.isArray(data.transactions))throw new Error('BankAPI lookup failed: '+status+' '+code);
  if(String(data.accountInfo?.accountNumber||'').replace(/-/g,'')!==account)throw new Error('Account response mismatch. No deposits accepted.');
  const deposits=[];
  let total=0;
  for(const tx of data.transactions){
    if(tx.type!=='deposit'||!Number.isSafeInteger(tx.amount)||tx.amount<=0)continue;
    total++;
    const date=String(tx.date||'').replace(/[-/]/g,'');
    const time=String(tx.time||'');
    if(!/^\d{8}$/.test(date)||!/^\d{2}:\d{2}:\d{2}$/.test(time)||!Number.isSafeInteger(tx.balance))continue;
    const timestamp=Date.parse(date.slice(0,4)+'-'+date.slice(4,6)+'-'+date.slice(6,8)+'T'+time+'+09:00')/1000;
    if(!Number.isSafeInteger(timestamp)||timestamp>Math.floor(Date.now()/1000)+5)continue;
    const name=typeof tx.counterparty==='string'?tx.counterparty.trim():'';
    if(!name||name.length>100)continue;
    deposits.push({fingerprint:JSON.stringify([account,date,time,tx.amount,tx.balance]),amount:tx.amount,timestamp,names:[name]});
  }
  return {deposits,total};
}
function testDepositRead() {
  const lock=LockService.getScriptLock();if(!lock.tryLock(1000))return;
  try{
    const result=readBankDeposits_();
    Logger.log('SUCCESS: deposit lookup');
    Logger.log('Deposit count: '+result.total);
    Logger.log('Usable deposit count: '+result.deposits.length);
  }finally{lock.releaseLock();}
}
// Intentionally no relay or trigger in this diagnostic version. 
// Verify real deposits and review the server reconciliation contract first.
