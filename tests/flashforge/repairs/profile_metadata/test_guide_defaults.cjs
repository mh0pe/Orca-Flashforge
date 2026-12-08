'use strict';

// Uses the retained guide harness's real HTML, bundled jQuery, full script
// evaluation and offline CSS loader. Native messaging and timer scheduling are
// the only browser boundaries replaced. Historical guide tests are unchanged.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const inspector = require('node:inspector');
const { isDeepStrictEqual } = require('node:util');
const [sourceRoot, domInstall, outputDirectory, overrideScript] = process.argv.slice(2);
if (!sourceRoot || !domInstall || !outputDirectory)
  throw new Error('Usage: node test_guide_defaults.cjs SOURCE_ROOT DOM_INSTALL FRESH_OUTPUT_DIR [OVERRIDE_22_JS]');
if (fs.existsSync(outputDirectory)) throw new Error('Output directory already exists: ' + outputDirectory);
fs.mkdirSync(outputDirectory, { recursive: true });
const { JSDOM, ResourceLoader, VirtualConsole } = require(path.join(path.resolve(domInstall), 'node_modules/jsdom'));
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const target = 'resources/web/guide/22/22.js';
const sourceHashes = new Map(), compiled = new Map(), checks = [], results = [];
const clone = value => JSON.parse(JSON.stringify(value));
let active = '';
function check(name, actual, expected) {
  checks.push({ case: active, name, passed: isDeepStrictEqual(clone(actual), clone(expected)), actual: clone(actual), expected: clone(expected) });
}
function evaluate(source, resource, context) {
  const key = resource + ':' + hash(source);
  if (!compiled.has(key)) compiled.set(key, new vm.Script(source, { filename: 'orca-profile-defaults/' + resource }));
  sourceHashes.set(resource, hash(source));
  compiled.get(key).runInContext(context, { timeout: 3000 });
}
const filament = (name, vendor = 'Vendor A', models = '') => ({ name, vendor, type: 'PLA', models, selected: 0 });
const group = (vendor, name) => [vendor, name, 'PLA'];
const baseFilaments = [
  filament('Shared PLA @Printer A'), filament('Shared PLA @Printer B'),
  filament('Shared PLA @Printer C', 'Vendor B'), filament('Plain PLA'), filament('高性能 PLA @Printer A'),
];
const cases = [
  { id: 'empty-native-defaults', defaults: '', expected: [] },
  { id: 'exact-first-member', defaults: 'Shared PLA @Printer A', expected: [group('Vendor A', 'Shared PLA')] },
  { id: 'exact-second-member', defaults: 'Shared PLA @Printer B', expected: [group('Vendor A', 'Shared PLA')] },
  { id: 'same-short-name-distinct-vendor', defaults: 'Shared PLA @Printer C', expected: [group('Vendor B', 'Shared PLA')] },
  { id: 'short-name-must-not-select', defaults: 'Shared PLA', expected: [] },
  { id: 'missing-variant-must-not-select', defaults: 'Shared PLA @Printer D', expected: [] },
  { id: 'exact-name-without-at-sign', defaults: 'Plain PLA', expected: [group('Vendor A', 'Plain PLA')] },
  { id: 'unicode-exact-name', defaults: '高性能 PLA @Printer A', expected: [group('Vendor A', '高性能 PLA')] },
  { id: 'multiple-defaults-and-empty-members', defaults: ';Shared PLA @Printer B;;Plain PLA;', expected: [group('Vendor A', 'Shared PLA'), group('Vendor A', 'Plain PLA')] },
  { id: 'unselected-model-default-ignored', defaults: '', otherDefaults: 'Shared PLA @Printer C', expected: [] },
  { id: 'suppressed-template-defaults', defaults: '', expected: [] },
  { id: 'model-nozzle-compatibility-retained', defaults: 'Only A @Printer A', filaments: [filament('Only A @Printer A', 'Vendor A', '[Model A++0.4]'), filament('Only B @Printer B', 'Vendor B', '[Model B++0.6]')], expected: [group('Vendor A', 'Only A')] },
];
for (const diameter of ['0.4', '0.6', '0.8']) {
  const filaments = [filament('Standard PLA @Printer A', 'Vendor A', `[Model A++${diameter}]`), filament('HF PLA @Printer A HF', 'Vendor A', `[Model A++${diameter}HF]`)];
  cases.push({ id: `standard-${diameter}-excludes-HF`, selectedVariant: diameter, defaults: 'HF PLA @Printer A HF', filaments,
    expected: [], available: [group('Vendor A', 'Standard PLA')] });
  cases.push({ id: `HF-${diameter}-excludes-standard`, selectedVariant: diameter + 'HF', defaults: 'HF PLA @Printer A HF', filaments,
    expected: [group('Vendor A', 'HF PLA')], available: [group('Vendor A', 'HF PLA')] });
}
for (let count = 2; count <= 16; ++count) {
  const filaments = Array.from({ length: count }, (_, index) => filament(`Grouped PLA @Printer ${index}`));
  cases.push({ id: 'last-exact-member-of-' + count, defaults: `Grouped PLA @Printer ${count - 1}`, filaments, expected: [group('Vendor A', 'Grouped PLA')] });
}

async function runCase(test) {
  active = test.id;
  const first = checks.length, requests = [], errors = [], messages = [], timers = [];
  const html = 'resources/web/guide/22/index.html';
  class LocalResources extends ResourceLoader {
    fetch(url) {
      const parsed = new URL(url), resource = parsed.pathname.slice(1);
      if (parsed.origin !== 'https://guide.invalid' || !resource.endsWith('.css'))
        throw new Error('Unexpected resource request: ' + url);
      requests.push(resource);
      const bytes = fs.readFileSync(path.join(sourceRoot, resource));
      sourceHashes.set(resource, hash(bytes));
      return Promise.resolve(bytes);
    }
  }
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', error => errors.push(error.message));
  const htmlBytes = fs.readFileSync(path.join(sourceRoot, html));
  sourceHashes.set(html, hash(htmlBytes));
  const dom = new JSDOM(htmlBytes, { url: 'https://guide.invalid/' + html + '?lang=en', runScripts: 'outside-only', resources: new LocalResources(), virtualConsole });
  try {
    const w = dom.window, context = dom.getInternalVMContext();
    await new Promise((resolve, reject) => {
      if (w.document.readyState === 'complete') return resolve();
      const timeout = setTimeout(() => reject(new Error('Offline CSS load timed out')), 5000);
      w.addEventListener('load', () => { clearTimeout(timeout); resolve(); }, { once: true });
    });
    w.setInterval = (callback, delay) => { timers.push({ callback: String(callback), delay }); return timers.length; };
    w.clearInterval = () => {};
    w.wx = { postMessage(raw) { messages.push(JSON.parse(raw)); } };
    for (const [index, element] of [...w.document.scripts].entries()) {
      const resource = element.src ? new URL(element.src).pathname.slice(1) : html + '#inline-' + index;
      const filename = overrideScript && resource === target ? overrideScript : path.join(sourceRoot, resource);
      evaluate(element.src ? fs.readFileSync(filename, 'utf8') : element.textContent, resource, context);
    }
    check('bundled-jquery', w.jQuery.fn.jquery, '3.6.0');
    check('original-css-order', requests, ['resources/web/guide/css/common.css', 'resources/web/guide/22/22.css', 'resources/web/guide/css/dark.css']);
    const profile = {
      model: [
        { model: 'Model A', vendor: 'Printer vendor A', nozzle_selected: test.selectedVariant || '0.4', nozzle_diameter: '0.4;0.6;0.8;0.4HF;0.6HF;0.8HF', materials: test.defaults },
        { model: 'Model B', vendor: 'Printer vendor B', nozzle_selected: '', nozzle_diameter: '0.6', materials: test.otherDefaults || '' },
      ], machine: {}, filament: Object.fromEntries((test.filaments || baseFilaments).map(item => [item.name, item])),
      network_plugin_install: '1', network_plugin_compability: '1',
    };
    w.HandleStudio({ command: 'response_userguide_profile', response: clone(profile) });
    const checked = () => [...w.document.querySelectorAll('#ItemBlockArea input:checked')].map(node =>
      [node.getAttribute('vendor'), node.getAttribute('name'), node.getAttribute('filatype')]).sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
    const expected = clone(test.expected).sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
    if (test.available)
      check('exact-model-variant-groups', [...w.document.querySelectorAll('#ItemBlockArea input')].map(node =>
        [node.getAttribute('vendor'), node.getAttribute('name'), node.getAttribute('filatype')]), test.available);
    check('automatic-exact-default-picks', checked(), expected);
    w.SelectAllFilament(1);
    w.ShowNotice(1);
    w.ChooseDefaultFilament();
    check('repeated-default-picks-clear-old-selection', checked(), expected);
    check('notice-closed', ['NoticeMask', 'NoticeBody'].map(id => w.getComputedStyle(w.document.getElementById(id)).display), ['none', 'none']);
    check('no-native-side-effects', messages, []);
    check('no-dom-errors', errors, []);
    results.push({ id: test.id, status: checks.slice(first).every(check => check.passed) ? 'pass' : 'fail', assertions: checks.length - first });
  } finally { dom.window.close(); }
}

async function main() {
  const session = new inspector.Session();
  session.connect();
  const post = (method, params = {}) => new Promise((resolve, reject) => session.post(method, params, (error, result) => error ? reject(error) : resolve(result)));
  await post('Profiler.enable');
  await post('Profiler.startPreciseCoverage', { callCount: true, detailed: true });
  for (const test of cases) await runCase(test);
  const coverage = await post('Profiler.takePreciseCoverage');
  await post('Profiler.stopPreciseCoverage');
  session.disconnect();
  const rawCoverage = coverage.result.filter(item => item.url === 'orca-profile-defaults/' + target);
  fs.writeFileSync(path.join(outputDirectory, 'v8-target-coverage.json'), JSON.stringify(rawCoverage, null, 2) + '\n');
  const failed = checks.filter(check => !check.passed);
  const result = {
    schema: 'orca.guide-exact-default-regression.v1', status: failed.length ? 'fail' : 'pass',
    cases: results.length, assertions: checks.length, failed_assertions: failed.length,
    node: process.version, jsdom: require(path.join(path.resolve(domInstall), 'node_modules/jsdom/package.json')).version,
    source_sha256: Object.fromEntries(sourceHashes), dom_package_lock_sha256: hash(fs.readFileSync(path.join(domInstall, 'package-lock.json'))),
    scope: 'Full production page 22 scripts and original HTML/CSS; focused default-pick behavior, not complete JavaScript or native coverage',
    boundary_doubles: ['wx.postMessage records only', 'interval scheduling records only', 'offline CSS loader', 'explicit native-profile delivery'],
    results, checks,
  };
  fs.writeFileSync(path.join(outputDirectory, 'js-results.json'), JSON.stringify(result, null, 2) + '\n');
  console.log(`${result.status.toUpperCase()} ${result.cases} cases, ${result.assertions} assertions, ${failed.length} failures`);
  process.exitCode = failed.length ? 1 : 0;
}
main().catch(error => { console.error(error); process.exitCode = 2; });
