// No browser or third party dependencies: test the production SVG art entry point.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
function load(file) {
  const raw = fs.readFileSync(file, 'utf8');
  const source = raw.replace('return Object.freeze({speciesCount:', 'return Object.freeze({testBlossom:blossom,testHeads:heads,speciesCount:');
  assert.notEqual(raw, source, 'art entry point changed; update test');
  const growth = fs.readFileSync(path.resolve(__dirname, '../../frontend/js/garden-growth.js'), 'utf8');
  return vm.runInNewContext(growth + '\n' + source + '\nStudioGardenArt');
}
const art = load(path.resolve(__dirname, '../../frontend/js/garden-art.js'));
const baseline = process.argv[2] ? load(process.argv[2]) : null;
let count = 0;
const varieties = new Set();
for (let cycle = 0; cycle < art.speciesCount; cycle++) {
  const plant = art.variety('quality-gate', cycle);
  varieties.add(plant.index);
  const heads = art.testHeads(plant);
  for (let p = 0; p < 100; p++) {
    const growth = art.growth('', p, cycle, null, 'quality-gate');
    if (baseline) {
      const previous = baseline.growth('', p, cycle, null, 'quality-gate');
      assert.equal(JSON.stringify(growth), JSON.stringify(previous), 'stored growth mapping changed');
      if (p < 35 || p >= 60) {
        assert.equal(art.plant(growth.stage,p,cycle,'quality-gate','test',0,undefined,true), baseline.plant(previous.stage,p,cycle,'quality-gate','test',0,undefined,true), 'non-flower art changed');
      }
    }
    if (p < 35 || p >= 60) continue;
    for (let i = 0; i < heads.length; i++) {
      // Exercise every bloom delay, even when one kind flowers later than another.
      for (const delay of [0,2,5,8]) {
        const svg = art.testBlossom(plant, p, i, delay);
        for (const [,sx,sy] of svg.matchAll(/scale\(\s*([-+.\d]+)[, ]+([-+.\d]+)\s*\)/g)) {
          assert.equal(Math.abs(Number(sx)), Math.abs(Number(sy)), 'flower is squashed');
        }
        const tile = svg.match(/<svg x="[^"]+" y="[^"]+" width="([^"]+)" height="([^"]+)"/);
        assert.ok(tile, 'missing flower tile');
        assert.equal(tile[1], tile[2], 'flower image ratio changed');
        if (svg.includes('/static/garden/species-')) assert.match(svg, /<image x="-5" y="0"/, 'must use original painted profile, not warped view');
        count++;
      }
    }
  }
}
assert.equal(varieties.size, 30);
console.log('Flower-ratio checks:', count, '30 species; no non-uniform flower transform');
if(baseline)console.log('Growth and all non-flower states byte-identical:', 30*100, 'growth states');
