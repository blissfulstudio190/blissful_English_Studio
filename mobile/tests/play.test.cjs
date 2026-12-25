const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const listing = require('../play/listing.json');
const config = require('../app.config.js')();
const eas = require('../eas.json');
const file = path => readFileSync(join(__dirname, '..', path));

test('Play listing fields fit the limits for both locales', () => {
  for (const locale of ['ko-KR', 'en-US']) {
    for (const [field, limit] of Object.entries({title:30, short:80, full:4000, release:500})) {
      const text = listing[locale][field].trim();
      assert.ok(text && text.length <= limit, locale + ' ' + field);
    }
  }
});

test('store artwork uses the Play icon and opaque feature graphic formats', () => {
  for (const [name, width, height, color] of [['icon',512,512,6], ['feature',1024,500,2]]) {
    const png = file('play/' + name + '.png');
    assert.equal(png.subarray(0,8).toString('hex'), '89504e470d0a1a0a');
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20), png[24], png[25]], [width,height,8,color]);
    assert.ok(png.length <= 1024 * 1024);
  }
});

test('release builds target the studio package and keep APK previews internal', () => {
  assert.equal(config.android.package, 'com.blissfulstudio.english');
  assert.equal(config.version, require('../package.json').version);
  assert.ok(Number.isInteger(config.android.versionCode) && config.android.versionCode > 0);
  assert.equal(config.android.allowBackup, false);
  assert.equal(eas.build.production.android.buildType, 'app-bundle');
  assert.equal(eas.build.preview.distribution, 'internal');
  assert.equal(eas.build.preview.android.buildType, 'apk');
});

test('web deletion instructions lead back to the existing guarded student flow', () => {
  const help = file('../static/account-deletion.html').toString();
  const profile = file('../frontend/pages/student-profile.html').toString();
  for (const url of ['/?page=profile', '/?page=login', '/policy/privacy']) {
    assert.ok(help.includes('href="' + url + '"'));
  }
  assert.doesNotMatch(help, /<form|<script|https?:\/\//i);
  assert.match(profile, /data-profile-pane="personal"/);
  assert.match(profile, /id="withdrawForm"/);
});

test('the Play graphic and both introduction pages share the banner and headline', () => {
  const artwork = file('play/feature.html').toString();
  assert.ok(artwork.includes('../../static/top-banner.webp'));
  assert.ok(artwork.includes('../assets/icon.png'));
  assert.equal(config.icon, './assets/icon.png');
  const home = file('../frontend/pages/home.html').toString();
  const introduction = file('../frontend/pages/studio-introduction.html').toString();
  assert.ok(artwork.includes('<h1>영어로 소통하는 즐거움</h1>'));
  assert.ok(introduction.includes('<h1>영어로 소통하는 즐거움</h1>'));
  // The homepage's primary task is availability; keep its introduction under H2.
  assert.ok(home.includes('<h2>영어로 소통하는 즐거움</h2>'));
  assert.match(home, /<h1 id="homeCalendarTitle">[\s\S]*?<span>예약 가능 시간<\/span><\/h1>/);
  // The teacher drawing beside the introduction is decorative; the headline and location stay together.
  assert.match(home, /id="guestIntro"><img class="guest-intro-art"[^>]* alt=""[^>]*><div class="guest-intro-copy"><div class="studio-heading-caption"><h2>영어로 소통하는 즐거움<\/h2><p class="tiny">[^<]+<\/p><\/div>/);
  assert.equal((home.match(/<h1(?:\s|>)/g) || []).length, 1);
});
