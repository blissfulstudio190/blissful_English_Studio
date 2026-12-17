const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const { APP_USER_AGENT } = require('../navigation.cjs');
const source = readFileSync(join(__dirname, '../../frontend/js/preferences-and-pwa.js'), 'utf8');

function browser(userAgent) {
  const nodes = new Map();
  const node = selector => {
    if (!nodes.has(selector)) nodes.set(selector, {
      hidden: false, classList: { add() {} }, querySelectorAll() { return []; },
    });
    return nodes.get(selector);
  };
  let registrations = 0;
  const context = vm.createContext({
    navigator: { userAgent, serviceWorker: { register() { registrations++; return Promise.resolve(); } } },
    window: { isSecureContext: true, matchMedia: () => ({ matches: false }), PushManager: 1, Notification: 1 },
    document: { body: { classList: { toggle() {} } } },
    location: { pathname: '/' },
    student: null, admin: false, config: {}, publicPage: null, local: false,
    currentStudioView: 'account', $: node,
  });
  for (const name of ['isStudioNativeApp', 'pushBrowserIssue', 'syncMobileNav', 'setupStudioPwa']) {
    const start = source.indexOf('function ' + name + '(');
    assert.notEqual(start, -1, name);
    const next = source.indexOf('\n', start);
    // syncMobileNav and pushBrowserIssue are formatted as multiline declarations.
    const end = source[next - 1] === '}' ? next : source.indexOf('\n}', next) + 2;
    assert.ok(end > start);
    vm.runInContext(source.slice(start, end), context);
  }
  return { context, node, registrations: () => registrations };
}

test('installed app hides redundant installation and does not promise browser push', () => {
  const b = browser('Mozilla/5.0 ' + APP_USER_AGENT);
  vm.runInContext('syncMobileNav();setupStudioPwa()', b.context);
  assert.equal(b.node('#installApp').hidden, true);
  assert.equal(b.registrations(), 0);
  assert.match(vm.runInContext('pushBrowserIssue()', b.context), /앱 푸시 알림은 준비 중/);
});

test('ordinary browser keeps the current PWA and push paths', () => {
  const b = browser('Mozilla/5.0 Mobile Safari');
  vm.runInContext('syncMobileNav();setupStudioPwa()', b.context);
  assert.equal(b.node('#installApp').hidden, false);
  assert.equal(b.registrations(), 1);
  assert.equal(vm.runInContext('pushBrowserIssue()', b.context), '');
});

test('configured native notification capability points to the app, not browser subscriptions',()=>{
  const b=browser('Mozilla/5.0 '+APP_USER_AGENT);
  b.context.config.nativePushEnabled=true;
  assert.match(vm.runInContext('pushBrowserIssue()',b.context),/앱 설정에서 수업·숙제 알림/);
  assert.equal(b.registrations(),0);
});
