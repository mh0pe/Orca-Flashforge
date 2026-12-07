'use strict';
// Execute the complete, unchanged bundle. Only browser/transport boundaries are supplied.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const crypto = require('node:crypto');
const inspector = require('node:inspector');
const zlib = require('node:zlib');

const [sourcePath, casesPath, outputPath, variant, selectedCase, profilePath] = process.argv.slice(2);
if (!sourcePath || !casesPath || !outputPath || !variant) throw new Error('Missing harness arguments');
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const bytes = fs.readFileSync(sourcePath);
const source = bytes.toString('utf8');
const scriptUrl = 'orca-hls-' + variant + '.js';
const script = new vm.Script(source, { filename: scriptUrl });
const allCases = JSON.parse(fs.readFileSync(casesPath, 'utf8')).cases;
const cases = selectedCase ? allCases.filter(item => item.id === selectedCase) : allCases;
if (!cases.length) throw new Error('No selected scenario');

function scenario(c, operation) {
  const values = {
    ordinary: () => 'ordinary', empty: () => '', null: () => null,
    false: () => false, true: () => true, integer: () => 42,
    fraction: () => 1.25, valid_symbol: () => Symbol('dash-token'),
    date: () => new Date(1000), bytes_ascii: () => new Uint8Array([65, 66, 67]),
    bytes_empty: () => new Uint8Array([]), bytes_binary: () => new Uint8Array([0, 255]),
    control_string: () => 'bad\n', array: () => [1], nested_array: () => [[1]], map: () => new Map([['x', 1]]),
    set: () => new Set([1]), object: () => ({ value: 1 }), bigint: () => 12n,
    invalid_symbol: () => Symbol('invalid token'), large_integer: () => 1000000000000000,
    large_decimal: () => 1000000000000.5,
    typed_proxy: () => new Proxy(new Uint8Array([65]), {}),
    typed_prototype: () => Object.create(Uint8Array.prototype),
    function: () => function invalidCid() { return 'poisoned'; },
    cyclic: () => { const value = {}; value.self = value; return value; },
  };
  const calls = [];
  class Loader {
    constructor() { this.stats = { loaded: 17 }; this.context = null; }
    load(context, config, callbacks) {
      this.context = context;
      calls.push({ context, config, callbacks });
    }
    destroy() {}
    abort() {}
  }
  const C = Hls.DefaultConfig.cmcdController;
  const makeHls = cid => ({
    config: { cmcd: {
      sessionId: 'audit-session', contentId: cid, useHeaders: c.use_headers,
      includeKeys: c.filter_cid ? ['mtp', 'ot', 'sf', 'sid', 'su'] : undefined,
    }, loader: Loader },
    on() {}, off() {}, bandwidthEstimate: 1000000, levels: [], audioTracks: [],
  });
  const hls = makeHls(values[c.value]());
  const controller = new C(hls);
  const wrapped = new hls.config.pLoader({});
  const request = () => ({ url: 'https://example.invalid/master.m3u8?keep=1',
    headers: { 'X-Existing': 'preserved' } });
  const context = request();
  const initialStats = wrapped.stats.loaded;
  let error = null;
  let repeat = null;
  const config = { fixture: 'loader-config' };
  const callbacks = { fixture: 'loader-callbacks' };
  try {
    if (operation === 'direct') controller.apply(context, { ot: 'm', su: true });
    else {
      wrapped.load(context, config, callbacks);
      repeat = request();
      wrapped.load(repeat, config, callbacks);
    }
  } catch (failure) { error = { name: failure.name, message: failure.message }; }
  let subsequent;
  try {
    const secondHls = makeHls('ordinary');
    new C(secondHls);
    const secondLoader = new secondHls.config.pLoader({});
    subsequent = { constructed: true,
      statsLoaded: secondLoader.stats === undefined ? 'undefined' : secondLoader.stats.loaded,
      contextNull: secondLoader.context === null };
  } catch (failure) {
    subsequent = { constructed: false, name: failure.name, message: failure.message };
  }
  return { version: Hls.version, initialStats, context, repeat, error,
    loaderCalls: calls.length,
    originalRequestForwarded: operation === 'wrapped' && calls[0]?.context === context,
    originalConfigForwarded: operation === 'wrapped' && calls[0]?.config === config,
    originalCallbacksForwarded: operation === 'wrapped' && calls[0]?.callbacks === callbacks,
    originalGetterSurvives: wrapped.stats.loaded === 17,
    subsequent };
}

function execute(c, operation) {
  const sandbox = {
    URL, performance: { now: () => 0 },
    console: { log() {}, warn() {}, error() {}, debug() {}, info() {} },
    atob, btoa: c.btoa_failure ? () => { throw new Error('btoa boundary failure'); } : btoa,
  };
  sandbox.self = sandbox;
  vm.createContext(sandbox);
  script.runInContext(sandbox, { timeout: 10000 });
  sandbox.__fixture = c;
  sandbox.__operation = operation;
  const value = vm.runInContext('(' + scenario.toString() + ')(__fixture, __operation)', sandbox,
    { filename: 'hls-cmcd-boundary-fixture.js', timeout: 10000 });
  // Do not retain VM objects or their realms in the long-lived evidence arrays.
  return JSON.parse(JSON.stringify(value));
}

const failures = [];
let assertions = 0;
function check(condition, id, assertion, actual, expected) {
  assertions++;
  if (!condition) failures.push({ id, assertion, actual, expected });
}
function equal(actual, expected, id, assertion) {
  check(JSON.stringify(actual) === JSON.stringify(expected), id, assertion, actual, expected);
}
function assess(c, operation, result) {
  const id = c.id + '/' + operation;
  equal(result.version, '1.5.6', id, 'actual bundle version');
  equal(result.initialStats, 17, id, 'wrapper exposes real underlying stats');
  equal(result.originalGetterSurvives, true, id, 'existing getters remain usable');
  if (operation === 'direct' && c.error_name) {
    equal(result.error?.name, c.error_name, id, 'direct serialization error type');
    check(typeof result.error?.message === 'string' &&
      result.error.message.toLowerCase().includes(c.error_contains.toLowerCase()),
      id, 'direct serialization error cause', result.error?.message, c.error_contains);
  } else equal(result.error, null, id, 'public loader handles errors or valid call succeeds');
  const expectedTokens = [c.cid_token, 'mtp=1000', 'ot=m', 'sf=h', 'sid="audit-session"', 'su']
    .filter(value => value !== null);
  const baseUrl = 'https://example.invalid/master.m3u8?keep=1';
  const expectedUrl = c.error_name || c.use_headers ? baseUrl :
    baseUrl + '&CMCD=' + encodeURIComponent(expectedTokens.join(','));
  const expectedHeaders = { 'X-Existing': 'preserved' };
  if (!c.error_name && c.use_headers) {
    expectedHeaders['CMCD-Object'] = 'ot=m';
    expectedHeaders['CMCD-Request'] = 'mtp=1000,su';
    expectedHeaders['CMCD-Session'] = [c.cid_token, 'sf=h', 'sid="audit-session"']
      .filter(value => value !== null).join(',');
  }
  function inspectRequest(request, label) {
    equal(request.url, expectedUrl, id, label + ' URL');
    // Header order is irrelevant, but header names and bytes are not.
    equal(Object.entries(request.headers).sort(), Object.entries(expectedHeaders).sort(), id, label + ' headers');
  }
  inspectRequest(result.context, 'first request');
  if (operation === 'wrapped') {
    equal(result.loaderCalls, 2, id, 'two real wrapper operations reach transport boundary');
    equal(result.originalRequestForwarded, true, id, 'request object identity');
    equal(result.originalConfigForwarded, true, id, 'loader config identity');
    equal(result.originalCallbacksForwarded, true, id, 'loader callbacks identity');
    if (result.repeat) inspectRequest(result.repeat, 'repeated request');
    else check(false, id, 'repeated request exists', null, true);
  } else equal(result.loaderCalls, 0, id, 'direct serialization does not send a request');
  const retainsDefect = variant === 'fork' || variant === 'restore_e';
  const defect = retainsDefect ? c.defect : 'none';
  if (defect === 'throws') {
    equal(result.subsequent.constructed, false, id, 'known shared-helper corruption is retained');
    equal(result.subsequent.name, 'TypeError', id, 'known subsequent construction failure type');
    equal(result.subsequent.message, 'n is not a function', id, 'known subsequent construction failure');
  } else {
    equal(result.subsequent.constructed, true, id, 'subsequent controller construction');
    equal(result.subsequent.statsLoaded, defect === 'getters_corrupted' ? 'undefined' : 17,
      id, 'subsequent loader stats getter');
    equal(result.subsequent.contextNull, defect !== 'getters_corrupted', id, 'subsequent loader context getter');
  }
}

async function main() {
  const session = profilePath ? new inspector.Session() : null;
  const post = method => new Promise((resolve, reject) => session.post(method, (error, result) =>
    error ? reject(error) : resolve(result)));
  if (session) {
    session.connect();
    await post('Profiler.enable');
    await new Promise((resolve, reject) => session.post('Profiler.startPreciseCoverage',
      { callCount: true, detailed: true }, error => error ? reject(error) : resolve()));
  }
  const observations = [];
  let executionFailure = null;
  try {
    for (const c of cases) {
      for (const operation of ['wrapped', 'direct']) {
        const result = execute(c, operation);
        observations.push({ case: c.id, operation, result });
        assess(c, operation, result);
      }
      if (global.gc) global.gc();
    }
  } catch (failure) { executionFailure = { name: failure.name, message: failure.message }; }
  let profile = null;
  if (session) {
    const raw = await post('Profiler.takePreciseCoverage');
    await post('Profiler.stopPreciseCoverage');
    session.disconnect();
    const compressed = zlib.gzipSync(JSON.stringify(raw));
    fs.writeFileSync(profilePath, compressed);
    profile = { path: path.basename(profilePath), sha256: digest(compressed), bytes: compressed.length,
      compression: 'gzip', protocol: 'Node Inspector Profiler.takePreciseCoverage',
      parameters: { callCount: true, detailed: true }, script_url: scriptUrl };
  }
  const result = {
    schema_version: 1, status: !executionFailure && !failures.length ? 'passed' : 'failed',
    variant, node: process.version, v8: process.versions.v8,
    source_sha256: digest(bytes), source_bytes: bytes.length, source_utf16_units: source.length,
    cases: cases.length, operations: observations.length, assertions,
    failed_assertions: failures, execution_failure: executionFailure,
    expected_known_defect_cases: (variant === 'fork' || variant === 'restore_e') ? cases.filter(c => c.defect !== 'none').length : 0,
    observations, profile, whole_file_branch_or_line_coverage_claimed: false,
  };
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify({ status: result.status, variant, cases: cases.length, assertions,
    failed_assertions: failures.length, execution_failure: executionFailure,
    expected_known_defect_cases: result.expected_known_defect_cases }));
  if (result.status !== 'passed') process.exitCode = 1;
}
main().catch(error => { console.error(error.name + ': ' + error.message); process.exitCode = 2; });
