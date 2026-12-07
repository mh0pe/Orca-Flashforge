'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const inspector = require('node:inspector');
const crypto = require('node:crypto');
const zlib = require('node:zlib');
const { isDeepStrictEqual } = require('node:util');
const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const corpus = JSON.parse(fs.readFileSync(config.cases, 'utf8'));
const inventory = JSON.parse(fs.readFileSync(config.inventory, 'utf8'));
const { JSDOM, ResourceLoader, VirtualConsole } = require(path.join(config.dom_install, 'node_modules/jsdom'));
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const clone = value => JSON.parse(JSON.stringify(value));
const compiled = new Map();
const evaluatedSources = new Map();
const results = [];
const assertions = [];
const executionErrors = [];
let activeCase = null;

function check(id, actual, expected) {
  const passed = isDeepStrictEqual(clone(actual), clone(expected));
  assertions.push({ case_id: activeCase, id, passed, actual: clone(actual), expected: clone(expected) });
}

function evaluate(source, name, context) {
  const key = name + ':' + digest(source);
  let script = compiled.get(key);
  if (!script) {
    script = new vm.Script(source, { filename: name });
    compiled.set(key, script);
  }
  evaluatedSources.set(key, { url: name, sha256: digest(source), utf16_code_units: source.length });
  return script.runInContext(context, { timeout: 3000 });
}

function sourcePath(resource) {
  const override = config.override_root && path.join(config.override_root, resource);
  if (override && fs.existsSync(override)) return override;
  return path.join(config.source_root, resource);
}

function sortedTriples(triples) {
  return clone(triples).sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b), 'en'));
}

function stateOf(w, context) {
  const visible = [...w.document.querySelectorAll('input:checked')].map(el =>
    ['vendor', 'model', 'nozzel'].map(name => el.getAttribute(name)));
  const cache = JSON.parse(vm.runInContext('JSON.stringify(ModelNozzleSelected)', context));
  const selected = [];
  for (const [vendor, models] of Object.entries(cache))
    for (const [model, nozzles] of Object.entries(models))
      for (const [nozzle, checked] of Object.entries(nozzles))
        if (checked) selected.push([vendor, model, nozzle]);
  return {
    visible_checked: visible,
    cached_selected: sortedTriples(selected),
    cached_state: cache,
    notice_display: ['NoticeMask', 'NoticeBody'].map(id => w.getComputedStyle(w.document.getElementById(id)).display),
    input_count: w.document.querySelectorAll('input[type=checkbox]').length,
  };
}

function chooseOracle(testCase, phase, mode) {
  return mode === 'entry' && config.expectation === 'restored' ? phase.restored_entry : phase.fork;
}

function expectedOutcome(testCase, page, phase, mode) {
  const oracle = chooseOracle(testCase, phase, mode);
  const events = [];
  let error = null;
  function native(command, data, hasData = true) {
    if (error || !testCase.native_delivery) return;
    if (testCase.native_missing) {
      error = { name: 'TypeError', message: null };
      return;
    }
    const message = { sequence_id: testCase.expected_sequence_id, command };
    if (hasData) message.data = data;
    const failed = testCase.native_fault === command;
    events.push({ kind: 'native', message, outcome: failed ? 'threw' : 'returned' });
    if (failed) error = { name: 'Error', message: 'guide native boundary failed: ' + command };
  }
  if (oracle.save_data !== null) native('save_userguide_models', oracle.save_data);
  if (!error && mode === 'entry' && oracle.count > 0) {
    if (page === '21') {
      events.push({ kind: 'navigation', url: '../22/index.html', target: '_self', outcome: testCase.navigation_fault ? 'threw' : 'returned' });
      if (testCase.navigation_fault) error = { name: 'Error', message: 'guide navigation boundary failed' };
    } else native('user_guide_finish', { action: 'finish' });
  }
  return {
    events,
    error,
    returned: error ? { type: 'threw' } : mode === 'entry' ? { type: 'undefined' } : { type: 'number', value: oracle.count },
    notice_display: oracle.notice_visible ? ['block', 'block'] : ['none', 'none'],
  };
}

async function execute(testCase, page, mode) {
  activeCase = testCase.id + '/page-' + page + '/' + mode;
  const caseId = activeCase;
  const firstAssertion = assertions.length;
  const events = [], rawMessages = [], resources = [], timers = [], jsdomErrors = [];
  const prefix = 'orca-guide/' + config.label + '/';
  const htmlName = `resources/web/guide/${page}/index.html`;
  class LocalResources extends ResourceLoader {
    constructor() { super({ userAgent: testCase.user_agent }); }
    fetch(url) {
      const u = new URL(url);
      const resource = u.pathname.slice(1);
      resources.push({ url, resource });
      if (u.origin !== 'https://guide.invalid' || !resource.endsWith('.css'))
        throw new Error('Unexpected resource request: ' + url);
      const filename = path.join(config.source_root, resource);
      if (!fs.existsSync(filename)) throw new Error('Unpinned resource: ' + resource);
      return Promise.resolve(fs.readFileSync(filename));
    }
  }
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', error => jsdomErrors.push({ name: error.name, message: error.message }));
  let dom;
  try {
    dom = new JSDOM(fs.readFileSync(path.join(config.source_root, htmlName)), {
      url: 'https://guide.invalid/' + htmlName + '?lang=en', runScripts: 'outside-only',
      resources: new LocalResources(), virtualConsole,
    });
    const w = dom.window, context = dom.getInternalVMContext();
    await new Promise((resolve, reject) => {
      if (w.document.readyState === 'complete') return resolve();
      const timeout = setTimeout(() => reject(new Error('Local DOM styles did not finish loading')), 5000);
      w.addEventListener('load', () => { clearTimeout(timeout); resolve(); }, { once: true });
    });
    const OriginalDate = w.Date;
    w.Date = class FixedDate extends OriginalDate {
      constructor(...args) { super(...(args.length ? args : [testCase.clock_ms])); }
      static now() { return testCase.clock_ms; }
    };
    w.setInterval = (callback, delay) => { timers.push({ callback: String(callback), delay }); return timers.length; };
    w.clearInterval = () => {};
    w.wx = { postMessage(raw) {
      if (typeof raw !== 'string') throw new Error('Native boundary requires original JSON string');
      const message = JSON.parse(raw);
      rawMessages.push(raw);
      const failed = testCase.native_fault === message.command;
      events.push({ kind: 'native', message, outcome: failed ? 'threw' : 'returned' });
      if (failed) throw new Error('guide native boundary failed: ' + message.command);
    } };
    w.open = (url, target) => {
      events.push({ kind: 'navigation', url, target, outcome: testCase.navigation_fault ? 'threw' : 'returned' });
      if (testCase.navigation_fault) throw new Error('guide navigation boundary failed');
      return null;
    };
    const scripts = [];
    for (const [index, element] of [...w.document.scripts].entries()) {
      const resource = element.src ? new URL(element.src).pathname.slice(1) : htmlName + '#inline-' + index;
      const source = element.src ? fs.readFileSync(sourcePath(resource), 'utf8') : element.textContent;
      evaluate(source, prefix + resource, context);
      scripts.push(resource);
    }
    const expectedScripts = page === '21'
      ? ['resources/web/guide/21/test.js', 'resources/web/guide/js/jquery-3.6.0.min.js', 'resources/web/guide/js/json2.js', 'resources/web/data/text.js', 'resources/web/guide/js/globalapi.js', 'resources/web/guide/js/common.js', 'resources/web/guide/21/21.js', htmlName + '#inline-7']
      : ['resources/web/guide/js/jquery-3.6.0.min.js', 'resources/web/guide/js/json2.js', 'resources/web/data/text.js', 'resources/web/guide/js/globalapi.js', 'resources/web/guide/24/24.js', htmlName + '#inline-5'];
    check('original-script-order', scripts, expectedScripts);
    check('actual-bundled-jquery', w.jQuery.fn.jquery, '3.6.0');
    check('original-css-request-order', resources.map(r => r.resource), ['resources/web/guide/css/common.css', `resources/web/guide/${page}/${page}.css`, 'resources/web/guide/css/dark.css']);
    check('original-notices-initially-hidden', stateOf(w, context).notice_display, ['none', 'none']);
    check('native-UA-gate', w.IsInSlicer() !== null, testCase.native_delivery);
    check('actual-dark-mode-scheduler-call', timers, [{ callback: "ExecuteDarkMode('../css/dark.css')", delay: 1000 }]);
    const target = inventory.variants[config.inventory_variant].pages[page];
    const fullSource = fs.readFileSync(sourcePath(`resources/web/guide/${page}/${page}.js`), 'utf8');
    for (const name of [corpus.pages[page].entrypoint, 'OnExit', 'OnExitFilter']) {
      const item = target.functions.find(f => f.name === name);
      check('loaded-function-identity/' + name, w.Function.prototype.toString.call(w[name]), fullSource.slice(item.start_offset, item.end_offset));
    }
    const initAttribute = w.document.body.getAttribute('onload');
    check('original-onload-attribute', initAttribute, 'OnInit()');
    evaluate(initAttribute, prefix + htmlName + '#onload-delivery', context);
    const expectedInit = testCase.native_delivery ? [{ kind: 'native', message: { sequence_id: testCase.expected_sequence_id, command: 'request_userguide_profile' }, outcome: 'returned' }] : [];
    check('original-initialization-message', events, expectedInit);
    check('actual-language-storage', w.localStorage.getItem('BambuWebLang'), 'en');
    const initialization = clone(events);
    events.length = 0;
    rawMessages.length = 0;
    function loadProfile() {
      w.HandleStudio(w.JSON.parse(JSON.stringify({ command: 'response_userguide_profile', response: testCase.profile })));
    }
    function act(action) {
      if (action.op === 'check') {
        const matches = [...w.document.querySelectorAll('input[type=checkbox]')].filter(el =>
          el.getAttribute('vendor') === action.vendor && el.getAttribute('model') === action.model && el.getAttribute('nozzel') === action.nozzle);
        if (!matches.length) throw new Error('Fixture checkbox not found');
        for (const el of matches) { el.checked = action.checked; w.CheckBoxOnclick(el); }
      } else if (action.op === 'all') w.SelectPrinterAll(action.vendor);
      else if (action.op === 'none') w.SelectPrinterNone(action.vendor);
      else if (action.op === 'filter') {
        const el = w.document.querySelector('.searchTerm');
        el.value = action.keyword;
        w.textInput(el);
      } else if (action.op === 'notice') w.ShowNotice(action.show);
      else if (action.op === 'reload_profile') loadProfile();
      else throw new Error('Unknown fixture action: ' + action.op);
    }
    loadProfile();
    for (const action of testCase.setup) act(action);
    if (testCase.native_missing) w.wx = undefined;
    const observations = [];
    for (const [index, phase] of testCase.phases.entries()) {
      for (const action of phase.actions) act(action);
      const before = stateOf(w, context);
      check('phase-' + index + '/visible-checked-inputs', before.visible_checked, phase.visible_checked);
      check('phase-' + index + '/cached-selected-inputs', before.cached_selected, sortedTriples(phase.cached_selected));
      const eventStart = events.length, rawStart = rawMessages.length;
      let value, error = null;
      try {
        if (mode === 'direct_exit') value = w.OnExit();
        else {
          const attribute = w.document.getElementById('AcceptBtn').getAttribute('onclick');
          check('phase-' + index + '/original-accept-attribute', attribute, corpus.pages[page].entrypoint + '()');
          value = evaluate(attribute, prefix + htmlName + '#accept-delivery', context);
        }
      } catch (caught) { error = { name: caught.name, message: caught.message }; }
      const returned = error ? { type: 'threw' } : typeof value === 'undefined' ? { type: 'undefined' } : { type: typeof value, value };
      const after = stateOf(w, context);
      const actual = { returned, error, events: clone(events.slice(eventStart)), notice_display: after.notice_display };
      const expected = expectedOutcome(testCase, page, phase, mode);
      check('phase-' + index + '/return-value', returned, expected.returned);
      check('phase-' + index + '/ordered-effects', actual.events, expected.events);
      check('phase-' + index + '/error-category', error && error.name, expected.error && expected.error.name);
      if (expected.error && expected.error.message !== null)
        check('phase-' + index + '/boundary-error-message', error && error.message, expected.error.message);
      check('phase-' + index + '/notice-display', after.notice_display, expected.notice_display);
      check('phase-' + index + '/selection-DOM-preserved', after.visible_checked, before.visible_checked);
      check('phase-' + index + '/selection-cache-preserved', after.cached_state, before.cached_state);
      observations.push({ phase_index: index, before, actual, expected, raw_native_messages: clone(rawMessages.slice(rawStart)), after });
    }
    check('no-DOM-implementation-errors', jsdomErrors, []);
    const ownAssertions = assertions.slice(firstAssertion);
    results.push({ case_id: caseId, logical_case: testCase.id, page, mode, kind: testCase.kind, status: ownAssertions.every(a => a.passed) ? 'passed' : 'assertion_failed', initialization, resources, timers, scripts, observations, assertion_count: ownAssertions.length, assertion_failure_count: ownAssertions.filter(a => !a.passed).length });
  } catch (error) {
    executionErrors.push({ case_id: caseId, name: error.name, message: error.message, stack: error.stack });
    results.push({ case_id: caseId, logical_case: testCase.id, page, mode, status: 'execution_error' });
  } finally {
    if (dom) dom.window.close();
  }
}

async function main() {
  let session;
  const post = (method, params = {}) => new Promise((resolve, reject) => session.post(method, params, (err, result) => err ? reject(err) : resolve(result)));
  if (config.profile) {
    session = new inspector.Session(); session.connect();
    await post('Profiler.enable');
    await post('Profiler.startPreciseCoverage', { callCount: true, detailed: true });
  }
  for (const testCase of corpus.cases) {
    if (config.case_filter && testCase.id !== config.case_filter.id) continue;
    for (const page of testCase.pages) {
      if (config.case_filter && page !== config.case_filter.page) continue;
      for (const mode of ['entry', 'direct_exit']) {
        await execute(testCase, page, mode);
        if (global.gc) global.gc();
      }
    }
  }
  if (session) {
    const profile = await post('Profiler.takePreciseCoverage');
    fs.writeFileSync(config.profile, zlib.gzipSync(JSON.stringify(profile)));
    await post('Profiler.stopPreciseCoverage'); await post('Profiler.disable'); session.disconnect();
  }
  const failedAssertions = assertions.filter(a => !a.passed);
  const status = executionErrors.length ? 'execution_error' : failedAssertions.length ? 'assertion_failed' : 'passed';
  const output = {
    schema_version: 1, label: config.label, status, platform: process.platform,
    runtime: { node: process.version, v8: process.versions.v8, executable: process.execPath, executable_sha256: digest(fs.readFileSync(process.execPath)), flags: process.execArgv, jsdom: require(path.join(config.dom_install, 'node_modules/jsdom/package.json')).version },
    logical_cases_executed: new Set(results.map(r => r.logical_case)).size,
    page_cases_executed: new Set(results.map(r => r.logical_case + '/' + r.page)).size,
    operations: results.length,
    phase_observations: results.reduce((n, r) => n + (r.observations?.length || 0), 0),
    assertions: assertions.length, assertion_failures: failedAssertions.length,
    evaluated_sources: [...evaluatedSources.values()], results, assertion_results: assertions,
    execution_errors: executionErrors, boundary_doubles: ['native wx.postMessage', 'window.open navigation', 'clock Date constructor/now', 'setInterval/clearInterval scheduling', 'offline ResourceLoader serving exact local CSS bytes', 'explicit original event-attribute/handler delivery in outside-only mode'],
    OnExit_wrapped_or_replaced_at_runtime: false,
    SendWXMessage_wrapped_or_replaced_at_runtime: false,
    browser_rendering_or_native_persistence_claimed: false,
  };
  fs.writeFileSync(config.output, JSON.stringify(output, null, 2) + '\n');
  process.stdout.write(JSON.stringify({ label: config.label, status, operations: results.length, phase_observations: output.phase_observations, assertions: assertions.length, assertion_failures: failedAssertions.length, execution_errors: executionErrors.length }) + '\n');
  process.exitCode = status === 'passed' ? 0 : status === 'assertion_failed' ? 1 : 2;
}

main().catch(error => { process.stderr.write(error.stack + '\n'); process.exitCode = 3; });
