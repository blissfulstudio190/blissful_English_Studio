const test = require('node:test');
const assert = require('node:assert/strict');
const { PRODUCTION_ORIGIN: origin, studioOrigin, classifyNavigation: classify, APP_USER_AGENT } = require('../navigation.cjs');

test('uses the existing studio origin and not a second backend', () => {
  assert.equal(studioOrigin(), origin);
  assert.equal(studioOrigin(origin + '/'), origin);
  assert.equal(classify(origin + '/?page=admin'), 'studio');
  assert.equal(classify(origin + '/api/student/me'), 'studio');
  assert.match(APP_USER_AGENT, /^BlissfulStudioApp\//);
});

test('rejects non-HTTPS or ambiguous build origins', () => {
  for (const value of ['http://example.com', 'https://example.com/path', 'https://user:pass@example.com',
    'https://example.com?x=1', 'https://example.com#frag', 'https://example.com:8443',
    ' https://example.com', 'https://example.com\\', 'https://exa\nmple.com', '', null]) {
    assert.throws(() => studioOrigin(value));
  }
});

test('top-level only exact origin allowed; HTTPS embeds remain external to app session', () => {
  for (const url of [origin + '.evil.test', 'https://evil.test/' + origin,
    'https://evil.blissful-english.onrender.com', origin + ':8443/', 'https://meet.google.com/abc-defg-hij']) {
    assert.equal(classify(url), 'external', url);
    assert.equal(classify(url, origin, { isTopFrame: false }), 'frame', url);
  }
  assert.equal(classify('https://example.org', origin, { isTopFrame: undefined }), 'external');
});

test('unsafe, local and untrusted custom schemes never navigate', () => {
  for (const url of ['http://blissful-english.onrender.com', 'javascript:alert(1)',
    'file:///etc/passwd', 'content://contacts', 'data:text/html,hi', 'intent://open', 'blob:' + origin + '/1',
    'https://evil.test@blissful-english.onrender.com', 'https://blissful-english.onrender.com@evil.test',
    ' https://evil.test', 'https://evil.test\\x', 'https://evil.test/\nfoo', '', null]) {
    assert.equal(classify(url), 'block', String(url));
  }
  assert.equal(classify('about:blank'), 'block');
  assert.equal(classify('about:blank', origin, { isTopFrame: false }), 'frame');
});

test('external contact/calendar actions never receive embedded session', () => {
  for (const url of ['mailto:studio@example.com', 'tel:01012345678', 'webcal://example.com/calendar']) {
    assert.equal(classify(url), 'external');
    assert.equal(classify(url, origin, { isTopFrame: false }), 'block');
  }
});

test('configured test origin and navigation share the same trust boundary', () => {
  const testOrigin = studioOrigin('https://studio-test.example.com/');
  assert.equal(classify(testOrigin + '/?page=account', testOrigin), 'studio');
  assert.equal(classify(origin + '/', testOrigin), 'external');
  assert.equal(classify('https://studio-test.example.com\\@evil.test/', testOrigin), 'block');
});
