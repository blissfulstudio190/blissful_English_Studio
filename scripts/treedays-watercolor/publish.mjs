// Offline conversion only. This never uploads, deploys or changes old artwork.
// Usage: node scripts/treedays-watercolor/publish.mjs masters report.json output-root
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const [masterRoot, reportPath, outputRoot] = process.argv.slice(2);
if (!masterRoot || !reportPath || !outputRoot) throw Error('Usage: publish.mjs masters report.json output-root');
const report = JSON.parse(fs.readFileSync(reportPath, 'utf8'));
const digest = b => createHash('sha256').update(b).digest('hex');
if (report.preview || !report.release_eligible || report.passed !== 3000 || report.frames?.length !== 3000 ||
    report.failures?.length !== 0 || !/^[a-z0-9][a-z0-9-]{0,39}$/.test(report.version)) throw Error('A complete approved release report is required');
if (digest(fs.readFileSync('frontend/js/garden-art.js')) !== report.source_sha256) throw Error('Source changed after review');
const final = path.join(outputRoot, report.version);
if (fs.existsSync(final)) throw Error('Immutable version already exists');
fs.mkdirSync(outputRoot, {recursive:true});
const staging = fs.mkdtempSync(path.join(outputRoot, '.watercolor-build-'));
const seen = new Set();
const output = [];
try {
  for (const f of report.frames) {
    if (!Number.isInteger(f.species) || f.species < 0 || f.species > 29 ||
        !Number.isInteger(f.point) || f.point < 0 || f.point > 99) throw Error('Invalid frame identity');
    const species = 'species-' + String(f.species).padStart(2,'0'), point = String(f.point).padStart(3,'0');
    const key = species + '/' + point;
    if (seen.has(key)) throw Error('Duplicate frame ' + key);
    seen.add(key);
    const source = path.join(masterRoot, key+'.png');
    if (digest(fs.readFileSync(source)) !== f.master_sha256) throw Error('Master changed after review: '+key);
    fs.mkdirSync(path.join(staging,species),{recursive:true});
    for (const size of [512,1024]) {
      const filename = key + '-' + size + '.webp';
      const file = path.join(staging, filename);
      execFileSync('magick', [source, '-alpha','on','-filter','Lanczos','-resize',size+'x'+size,
        '-define','webp:alpha-quality=100','-define','webp:method=6','-quality','95',file]);
      output.push({filename,sha256:digest(fs.readFileSync(file)),bytes:fs.statSync(file).size});
    }
  }
  fs.writeFileSync(path.join(staging,'manifest.json'), JSON.stringify({version:report.version,source_sha256:report.source_sha256,files:output},null,2)+'\n');
  fs.renameSync(staging,final);
  console.log('Validated immutable asset release created:', final);
} catch (error) {
  fs.rmSync(staging,{recursive:true,force:true});
  throw error;
}
