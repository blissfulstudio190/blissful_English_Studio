// Add this file to the private Apps Script project. Existing 7 properties are reused.
// Uses read-only preview unless the authenticated studio server explicitly enables automatic processing.
function previewBankDeposits() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const p = PropertiesService.getScriptProperties();
    if (p.getProperty("BANKAPI_STOPPED") === "1") return;
    const value = k => {
      const v = p.getProperty(k);
      if (!v) throw new Error("Missing property: " + k);
      return v;
    };
    const key = value("BANKAPI_KEY"), secret = value("BANKAPI_SECRET");
    const account = value("IBK_ACCOUNT").replace(/-/g, "");
    const pin = value("IBK_ACCOUNT_PASSWORD"), identity = value("IBK_IDENTITY");
    const type = value("IBK_ACCOUNT_TYPE"), token = value("BANKAPI_RELAY_TOKEN");
    if (!/^\d+$/.test(account) || !/^\d{4}$/.test(pin) ||
      !((type === "personal" && /^\d{6}$/.test(identity)) ||
        (type === "business" && /^\d{10}$/.test(identity))) || token.length < 32)
      throw new Error("Invalid private properties.");
    const now = Date.now();
    if (now < Number(p.getProperty("BANKAPI_NEXT_ALLOWED_MS") || 0)) {
      Logger.log("Skipped: cooldown");
      return;
    }
    const endpoint = "https://blissful-english.onrender.com/api/internal/bankapi/preview";
    const relayHeaders = {Authorization:"Bearer "+token,"X-Booking-Request":"1"};
    const ping = UrlFetchApp.fetch(endpoint,{method:"post",contentType:"application/json",muteHttpExceptions:true,followRedirects:false,headers:relayHeaders,payload:JSON.stringify({operation:"ping"})});
    let capability = {}; try {capability=JSON.parse(ping.getContentText());}catch(_){}
    if(ping.getResponseCode()!==200||capability.ok!==true)throw new Error("Studio relay unavailable: HTTP "+ping.getResponseCode());
    const operation = capability.automatic_enabled===true?"reconcile":"preview";
    p.setProperty("BANKAPI_NEXT_ALLOWED_MS", String(Date.now() + 360000));
    const date = t => Utilities.formatDate(new Date(t), "Asia/Seoul", "yyyyMMdd");
    const res = UrlFetchApp.fetch("https://api.bankapi.co.kr/v1/transactions", {
      method: "post", contentType: "application/json", muteHttpExceptions: true,
      followRedirects: false, headers: {Authorization: "Bearer " + key + ":" + secret},
      payload: JSON.stringify({bankCode:"IBK", accountNumber:account,
        accountPassword:pin, residentNumber:identity, accountType:type,
        startDate:date(now - 86400000), endDate:date(now)})
    });
    const status = res.getResponseCode();
    let data = {};
    try { data = JSON.parse(res.getContentText()); } catch (_) {}
    const rawCode = data.code || data.error;
    const code = typeof rawCode === "string" && /^[A-Z_]{1,80}$/.test(rawCode) ? rawCode : "UNKNOWN";
    if (status === 429) {
      const header = Object.entries(res.getHeaders()).find(([k]) => k.toLowerCase() === "retry-after");
      const delay = Math.max(360, Number(data.retryAfterSec) || 0, Number(header?.[1]) || 0);
      p.setProperty("BANKAPI_NEXT_ALLOWED_MS", String(Date.now() + delay * 1000));
      Logger.log("Skipped: BankAPI cooldown");
      return;
    }
    if ([400,401,403].includes(status) || code === "BANK_REJECTED") {
      p.setProperty("BANKAPI_STOPPED", "1");
      throw new Error("BankAPI paused: " + status + " " + code);
    }
    if (status !== 200 || data.success !== true || !Array.isArray(data.transactions))
      throw new Error("BankAPI lookup failed: " + status + " " + code);
    if (String(data.accountInfo?.accountNumber || "").replace(/-/g,"") !== account) {
      p.setProperty("BANKAPI_STOPPED", "1");
      throw new Error("Account mismatch. Lookup paused.");
    }
    const digest = text => Utilities.computeHmacSha256Signature(text, token, Utilities.Charset.UTF_8)
      .map(b => ("0" + ((b+256)%256).toString(16)).slice(-2)).join("");
    const deposits = [];
    for (const tx of data.transactions) {
      if (tx.type !== "deposit" || !Number.isSafeInteger(tx.amount) || tx.amount <= 0 ||
          !Number.isSafeInteger(tx.balance) || typeof tx.counterparty !== "string") continue;
      const name = tx.counterparty.normalize("NFKC").trim();
      const d = String(tx.date || "").replace(/[-/]/g,""), t = String(tx.time || "");
      if (!name || !/^\d{8}$/.test(d) || !/^\d{2}:\d{2}:\d{2}$/.test(t)) continue;
      const stamp = Date.parse(d.slice(0,4)+"-"+d.slice(4,6)+"-"+d.slice(6,8)+"T"+t+"+09:00")/1000;
      if (!Number.isSafeInteger(stamp) || stamp > Math.floor(Date.now()/1000)+5) continue;
      deposits.push({reference:digest(JSON.stringify([account,d,t,tx.amount,tx.balance])),
        name_digest:digest(name), name_digest_ci:digest("ci:"+name.replace(/[A-Z]/g,c=>c.toLowerCase())), amount:tx.amount, timestamp:stamp});
    }
    if (deposits.length > 1000 || new Set(deposits.map(x=>x.reference)).size !== deposits.length)
      throw new Error("Invalid or ambiguous transaction batch.");
    const relay = UrlFetchApp.fetch("https://blissful-english.onrender.com/api/internal/bankapi/preview", {
      method:"post", contentType:"application/json", muteHttpExceptions:true, followRedirects:false,
      headers:{Authorization:"Bearer "+token,"X-Booking-Request":"1"},
      payload:JSON.stringify({operation,deposits})
    });
    let result = {};
    try { result = JSON.parse(relay.getContentText()); } catch (_) {}
    if (relay.getResponseCode() !== 200 || result.ok !== true || result.mode !== (operation==="reconcile"?"automatic":"read_only") || (operation==="preview"&&result.issued!==0))
      throw new Error("Preview relay failed: HTTP " + relay.getResponseCode());
    Logger.log("SUCCESS: "+result.mode+"; received "+result.received+"; candidates "+result.candidate_orders+"; passes issued "+result.issued);
  } finally { lock.releaseLock(); }
}
function installFiveMinuteSchedule() {
  const p = PropertiesService.getScriptProperties();
  for (const k of ["BANKAPI_KEY","BANKAPI_SECRET","IBK_ACCOUNT","IBK_ACCOUNT_PASSWORD","IBK_IDENTITY","IBK_ACCOUNT_TYPE","BANKAPI_RELAY_TOKEN"])
    if (!p.getProperty(k)) throw new Error("Missing property: " + k);
  for (const trigger of ScriptApp.getProjectTriggers()) {
    if (["previewBankDeposits","testBankAPI","runBankSync","testDepositRead"].includes(trigger.getHandlerFunction()))
      ScriptApp.deleteTrigger(trigger);
  }
  ScriptApp.newTrigger("previewBankDeposits").timeBased().everyMinutes(1).create();
  Logger.log("SUCCESS: 6-minute bank lookup schedule installed");
}
function stopFiveMinuteSchedule() {
  for (const trigger of ScriptApp.getProjectTriggers()) {
    if (trigger.getHandlerFunction() === "previewBankDeposits") ScriptApp.deleteTrigger(trigger);
  }
  Logger.log("Preview schedule stopped");
}
