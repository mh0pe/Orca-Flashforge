'use strict';

const fs = require('node:fs');
const path = require('node:path');
const inspector = require('node:inspector');
const zlib = require('node:zlib');
const { isDeepStrictEqual } = require('node:util');
const { createPage, normalized, evaluatedSources, digest } = require('./runtime.cjs');

const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const corpus = JSON.parse(fs.readFileSync(config.cases, 'utf8'));
const assertions = [], results = [], executionErrors = [], rejections = [];
let activeCase = null, activePhase = null;
process.on('unhandledRejection', error => rejections.push({ case_id: activeCase, phase: activePhase, name: error?.name || typeof error, message: error?.message || String(error) }));

function assertEqual(id, actual, expected, category = 'behavior') {
  assertions.push({ id, category, expected: normalized(expected), actual: normalized(actual), passed: isDeepStrictEqual(normalized(actual), normalized(expected)) });
}
function subset(id, actual, expected) {
  if (expected && typeof expected === 'object' && !Array.isArray(expected) && Object.keys(expected).length && !Object.keys(expected).some(k => k.startsWith('$'))) {
    for (const [key, value] of Object.entries(expected)) subset(id + '/' + key, actual?.[key], value);
  } else assertEqual(id, actual, expected);
}
function domObservation(page, specification) {
  const nodes = [...page.w.document.querySelectorAll(specification.selector)];
  const node = nodes[specification.index || 0];
  const value = { selector: specification.selector, count: nodes.length };
  if ('text' in specification) value.text = node ? (specification.trim === false ? node.textContent : node.textContent.trim()) : null;
  if ('html' in specification) value.html = node ? node.innerHTML : null;
  if (specification.attribute) value.attribute = node ? node.getAttribute(specification.attribute.name) : null;
  if (specification.property) value.property = normalized(node?.[specification.property.name]);
  if (specification.style) value.style = node ? page.w.getComputedStyle(node).getPropertyValue(specification.style.name) : null;
  return value;
}
function checkDOM(id, actual, specification) {
  if ('count' in specification) assertEqual(id + '/count', actual.count, specification.count);
  for (const key of ['text', 'html']) if (key in specification) assertEqual(id + '/' + key, actual[key], specification[key]);
  for (const key of ['attribute', 'property', 'style']) if (specification[key]) assertEqual(id + '/' + key, actual[key], specification[key].value);
}
function errorValue(error) { return error ? { name: error.name, message: error.message } : null; }
function checkError(id, actual, expected) {
  if (!expected) return assertEqual(id, actual, null);
  assertEqual(id + '/name', actual?.name, expected.name);
  if ('message' in expected) assertEqual(id + '/message', actual?.message, expected.message);
  if ('includes' in expected) assertEqual(id + '/message-includes', Boolean(actual?.message?.includes(expected.includes)), true);
}
function expectedEvents(values) { return values.map(value => value.message || value.navigation ? value : { message: value, outcome: 'returned' }); }
function diagnosticsSummary(values) { return { errors: values.filter(v => v.type === 'error' || v.type === 'jsdomError').length, warnings: values.filter(v => v.type === 'warn').length }; }
function sequenceMessages(sequence) { return ['get_login_info', 'get_recent_projects', 'modelmall_model_advise_get'].map(command => ({ sequence_id: sequence, command })); }

async function executeCase(testCase) {
  activeCase = testCase.id;
  activePhase = 'setup';
  let page;
  const entry = { case_id: testCase.id, purpose: testCase.purpose, known_defect: testCase.known_defect || null, behavior_note: testCase.behavior_note || null, boundary: testCase.boundary || 'actual_mounted_homepage', observations: [] };
  results.push(entry);
  try {
    page = await createPage(config, testCase);
    for (const [name, actual, expected] of [
      ['Vue', page.w.Vue.version, '3.5.17'], ['ElementPlus', page.w.ElementPlus.version, '2.10.2'], ['jQuery', page.w.jQuery.fn.jquery, '2.1.1'],
      ['vue-ready', page.w.document.body.classList.contains('vue-ready'), true],
      ['script-count', page.executedScripts.length, 20], ['actual-Vue-preserved', page.state().original_Vue_functions_preserved, true],
      ['UTC-process-timezone', process.env.TZ, 'UTC'],
    ]) assertEqual(testCase.id + '/setup/' + name, actual, expected, 'integrity');
    entry.executed_scripts = page.executedScripts;
    entry.initial_resources = [...page.resourceEvents];
    if (!testCase.skip_init) page.initialize();
    await page.flush();
    const initialSequence = Math.round((testCase.clock_ms ?? 1700000000000) / 1000);
    const initialMessages = testCase.initial_messages || (testCase.skip_init || testCase.native_disabled ? [] : sequenceMessages(initialSequence));
    assertEqual(testCase.id + '/initial/native-events', page.nativeEvents, expectedEvents(initialMessages));
    assertEqual(testCase.id + '/initial/diagnostics', diagnosticsSummary(page.diagnostics), testCase.initial_diagnostics || { errors: 0, warnings: 0 });
    if (testCase.initial_state) subset(testCase.id + '/initial/state', page.state(), testCase.initial_state);
    entry.initial = { state: page.state(), native_events: [...page.nativeEvents], raw_messages: [...page.rawMessages], diagnostics: [...page.diagnostics], scheduler: [...page.schedulerEvents] };
    for (const [phaseIndex, phase] of testCase.phases.entries()) {
      activePhase = phase.id || String(phaseIndex);
      const id = testCase.id + '/' + activePhase;
      const expected = phase.controls?.[config.oracle_variant] || phase.expect || {};
      const start = { native: page.nativeEvents.length, raw: page.rawMessages.length, host: page.hostDeliveries.length, diagnostics: page.diagnostics.length, events: page.customEvents.length, clocks: page.clockReads.length, rejections: rejections.length };
      const before = page.state(), actions = [];
      let error = null, flushError = null;
      for (const [index, action] of phase.actions.entries()) {
        try { const returned = await page.act(action); actions.push({ index, action, returned: normalized(returned), error: null }); }
        catch (caught) { error = errorValue(caught); actions.push({ index, action, returned: null, error }); break; }
      }
      try { await page.flush(); } catch (caught) { flushError = errorValue(caught); }
      const actual = {
        state: page.state(), native_events: page.nativeEvents.slice(start.native), raw_messages: page.rawMessages.slice(start.raw),
        host_deliveries: page.hostDeliveries.slice(start.host),
        error, flush_error: flushError, actions,
        diagnostics: page.diagnostics.slice(start.diagnostics), unhandled_rejections: rejections.slice(start.rejections),
        custom_events: page.customEvents.slice(start.events), clock_reads: page.clockReads.slice(start.clocks),
        dom: (expected.dom || []).map(specification => domObservation(page, specification)),
        expressions: Object.fromEntries(Object.keys(expected.expressions || {}).map(expression => [expression, normalized(page.readGlobal(expression))])),
      };
      assertEqual(id + '/native-events', actual.native_events, expectedEvents(expected.messages || []));
      checkError(id + '/error', error, expected.error);
      checkError(id + '/flush-error', flushError, expected.flush_error);
      assertEqual(id + '/executed-actions', actions.length, expected.executed_actions ?? phase.actions.length);
      if (expected.returned) assertEqual(id + '/returned', actions.map(a => a.returned), expected.returned);
      else assertEqual(id + '/returned', actions.filter(a => !a.error).map(a => a.returned), actions.filter(a => !a.error).map(() => ({ $undefined: true })));
      assertEqual(id + '/diagnostics', diagnosticsSummary(actual.diagnostics), expected.diagnostics || { errors: 0, warnings: 0 });
      if ('diagnostic_entries' in expected) assertEqual(id + '/diagnostic-entries', actual.diagnostics, expected.diagnostic_entries);
      const expectedRejections = (expected.unhandled_rejections || []).map(value => ({ case_id: testCase.id, phase: activePhase, ...value }));
      assertEqual(id + '/unhandled-rejections', actual.unhandled_rejections, expectedRejections);
      assertEqual(id + '/actual-Vue-preserved', actual.state.original_Vue_functions_preserved, true, 'integrity');
      if (expected.state) subset(id + '/state', actual.state, expected.state);
      if ('point_events' in expected) assertEqual(id + '/point-events', actual.custom_events.length, expected.point_events);
      for (const [index, specification] of (expected.dom || []).entries()) checkDOM(id + '/dom/' + index, actual.dom[index], specification);
      for (const [expression, value] of Object.entries(expected.expressions || {})) assertEqual(id + '/expression/' + expression, actual.expressions[expression], value);
      entry.observations.push({ phase_index: phaseIndex, phase_id: activePhase, before, expected, actual });
    }
    entry.final_resources = [...page.resourceEvents];
    entry.observer_events = [...page.observerEvents];
  } catch (error) {
    executionErrors.push({ case_id: testCase.id, phase: activePhase, ...errorValue(error), stack: error.stack });
  } finally {
    if (page) { try { await page.close(); } catch (error) { executionErrors.push({ case_id: testCase.id, phase: 'cleanup', ...errorValue(error) }); } }
    if (global.gc) global.gc();
  }
}

async function main() {
  const session = config.profile ? new inspector.Session() : null;
  const post = (method, parameters = {}) => new Promise((resolve, reject) => session.post(method, parameters, (error, result) => error ? reject(error) : resolve(result)));
  if (session) { session.connect(); await post('Profiler.enable'); await post('Profiler.startPreciseCoverage', { callCount: true, detailed: true }); }
  const selected = corpus.cases.filter(testCase => !config.case_filter || config.case_filter.includes(testCase.id));
  if (!selected.length) throw new Error('Case filter selected no cases');
  for (const testCase of selected) await executeCase(testCase);
  await new Promise(resolve => setImmediate(resolve));
  const accountedRejections = results.flatMap(entry => entry.observations.flatMap(observation => observation.actual.unhandled_rejections));
  assertEqual('run/all-unhandled-rejections-accounted', rejections, accountedRejections);
  if (session) {
    const profile = await post('Profiler.takePreciseCoverage');
    fs.writeFileSync(config.profile, zlib.gzipSync(JSON.stringify(profile), { level: 9 }));
    await post('Profiler.stopPreciseCoverage'); session.disconnect();
  }
  const failures = assertions.filter(a => !a.passed);
  const output = {
    schema_version: 1, suite: 'flashforge_homepage_characterization', label: config.label,
    status: executionErrors.length ? 'execution_failed' : failures.length ? 'assertion_failed' : 'passed',
    runtime: { node: process.version, v8: process.versions.v8, executable_sha256: digest(fs.readFileSync(process.execPath)), timezone: process.env.TZ },
    cases: results.length, operations: results.reduce((n, r) => n + r.observations.reduce((m, o) => m + o.actual.actions.length, 0), 0),
    phase_observations: results.reduce((n, r) => n + r.observations.length, 0), assertions: assertions.length, assertion_failures: failures.length,
    assertion_results: assertions, results, execution_errors: executionErrors, all_unhandled_rejections: rejections,
    evaluated_sources: [...evaluatedSources.values()],
    boundary_doubles: ['recorded WX message receiver with explicit failure or synchronous-response injection', 'fixed or explicitly advancing Date', 'recorded long and string timeouts plus intervals', 'original local CSS resource loader; other resource I/O blocked', 'inactive ResizeObserver with no synthetic geometry events', 'window.open recorder'],
    actual_public_proxy_access: 'app._container._vnode.component.proxy, solely to obtain the actual mounted Vue public instance',
    modeled_Vue_or_computed_state: false, browser_layout_or_native_integration_claimed: false,
    whole_source_100_percent_claimed: false, universal_equivalence_claimed: false,
  };
  fs.writeFileSync(config.output, JSON.stringify(output, null, 2) + '\n');
  process.stdout.write(JSON.stringify({ status: output.status, cases: output.cases, operations: output.operations, assertions: output.assertions, assertion_failures: output.assertion_failures, execution_errors: executionErrors.length }) + '\n');
  process.exitCode = executionErrors.length ? 2 : failures.length ? 1 : 0;
}
main().catch(error => { process.stderr.write(error.stack + '\n'); process.exitCode = 3; });
