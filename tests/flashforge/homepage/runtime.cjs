'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const sourceCache = new Map();
const compiledCache = new Map();
const evaluatedSources = new Map();

function normalized(value, seen = new Set()) {
  if (value === undefined) return { $undefined: true };
  if (typeof value === 'number' && !Number.isFinite(value)) return { $number: String(value) };
  if (value === null || typeof value === 'string' || typeof value === 'boolean' || typeof value === 'number') return value;
  if (typeof value === 'bigint') return { $bigint: String(value) };
  if (typeof value === 'function') return { $function: value.name || '' };
  if (seen.has(value)) return { $cycle: true };
  seen.add(value);
  const result = Array.isArray(value) ? Array.from(value, v => normalized(v, seen)) : Object.fromEntries(Object.entries(value).map(([k, v]) => [k, normalized(v, seen)]));
  seen.delete(value);
  return result;
}

function sourceFor(config, resource) {
  const override = config.override_root && path.join(config.override_root, resource);
  const filename = override && fs.existsSync(override) ? override : path.join(config.source_root, resource);
  if (!sourceCache.has(filename)) sourceCache.set(filename, fs.readFileSync(filename));
  return sourceCache.get(filename);
}

function evaluate(source, url, context, details = {}) {
  const key = url + ':' + digest(source);
  if (!compiledCache.has(key)) compiledCache.set(key, new vm.Script(source, { filename: url }));
  evaluatedSources.set(key, { url, sha256: digest(source), utf16_code_units: source.length, ...details });
  return compiledCache.get(key).runInContext(context, { timeout: 8000 });
}

async function createPage(config, testCase) {
  const { JSDOM, ResourceLoader, VirtualConsole } = require(path.join(config.dom_install, 'node_modules/jsdom'));
  const nativeEvents = [], rawMessages = [], hostDeliveries = [], resourceEvents = [], schedulerEvents = [], customEvents = [], observerEvents = [], diagnostics = [], clockReads = [];
  const clock = { value: testCase.clock_ms ?? 1700000000000, step: testCase.clock_step ?? 0 };
  const fault = { command: null, request_prefix: null, synchronous_response: null };
  const helpers = new Map();
  const rememberedReferences = new Map();
  const htmlResource = 'resources/web/homepage/index.html';
  const html = sourceFor(config, htmlResource).toString('utf8');
  const query = Object.hasOwn(testCase, 'query') ? testCase.query : 'lang=en_US';
  const prefix = 'orca-homepage/' + config.label + '/';
  class LocalResources extends ResourceLoader {
    constructor() { super({ userAgent: testCase.user_agent || 'BBL-Slicer/2.3.0 homepage-characterization' }); }
    fetch(url, options) {
      const u = new URL(url), resource = decodeURIComponent(u.pathname.slice(1));
      const local = u.origin === 'https://homepage.invalid' && resource.endsWith('.css') && fs.existsSync(path.join(config.source_root, resource));
      resourceEvents.push({ url, resource, element: options?.element?.tagName, action: local ? 'serve-original-CSS' : 'block-at-resource-boundary' });
      return local ? Promise.resolve(sourceFor(config, resource)) : null;
    }
  }
  const virtualConsole = new VirtualConsole();
  for (const type of ['jsdomError', 'warn', 'error', 'log']) {
    virtualConsole.on(type, (...args) => diagnostics.push({ type, values: args.map(value => value instanceof Error || value?.name?.endsWith('Error') ? { name: value.name, message: value.message } : normalized(value)) }));
  }
  const dom = new JSDOM(Buffer.from(html), {
    url: 'https://homepage.invalid/' + htmlResource + (query ? '?' + query : ''),
    runScripts: 'outside-only', resources: new LocalResources(), virtualConsole,
    pretendToBeVisual: true, storageQuota: testCase.storage_quota ?? 5000000,
  });
  const w = dom.window, context = dom.getInternalVMContext();
  let publicInstance;
  function readClock(kind) {
    const value = clock.value;
    clock.value += clock.step;
    clockReads.push({ kind, value });
    return value;
  }
  await new Promise((resolve, reject) => {
    if (w.document.readyState === 'complete') return resolve();
    const timeout = setTimeout(() => reject(new Error('Original homepage CSS did not finish loading')), 5000);
    w.addEventListener('load', () => { clearTimeout(timeout); resolve(); }, { once: true });
  });
  const RealDate = w.Date;
  w.Date = class FixedDate extends RealDate {
    constructor(...args) { super(...(args.length ? args : [readClock('constructor')])); }
    static now() { return readClock('now'); }
  };
  const actualTimeout = w.setTimeout.bind(w);
  w.setTimeout = (callback, delay, ...args) => {
    if (typeof callback === 'string' || delay >= 60000) {
      schedulerEvents.push({ type: 'deferred-timeout', callback: String(callback), delay });
      return -schedulerEvents.length;
    }
    return actualTimeout(callback, delay, ...args);
  };
  w.setInterval = (callback, delay) => { schedulerEvents.push({ type: 'interval-registration', callback: String(callback), delay }); return -schedulerEvents.length; };
  w.clearInterval = () => {};
  w.ResizeObserver = class ResizeObserver {
    constructor(callback) { this.callback = callback; observerEvents.push({ action: 'construct' }); }
    observe(element) { observerEvents.push({ action: 'observe', tag: element.tagName }); }
    unobserve(element) { observerEvents.push({ action: 'unobserve', tag: element.tagName }); }
    disconnect() { observerEvents.push({ action: 'disconnect' }); }
  };
  w.wx = { postMessage(raw) {
    if (typeof raw !== 'string') throw new Error('Native boundary requires the original serialized string');
    const message = JSON.parse(raw);
    const shouldThrow = fault.command === message.command && (!fault.request_prefix || message.data?.request_type?.startsWith(fault.request_prefix));
    rawMessages.push(raw);
    nativeEvents.push({ message, outcome: shouldThrow ? 'threw' : 'returned' });
    if (shouldThrow) throw new Error('homepage native boundary failed: ' + message.command);
    if (message.command === 'send_network_request_get' && fault.synchronous_response && fault.synchronous_response.request_type === message.data?.request_type) {
      hostDeliveries.push({ kind: 'native-synchronous-response', message: normalized(fault.synchronous_response) });
      w.postMessage(decode(fault.synchronous_response));
    }
  } };
  w.open = (url, target) => { nativeEvents.push({ navigation: { url, target }, outcome: 'returned' }); return null; };
  w.addEventListener('szOrcaMyPonitMounted', () => customEvents.push({ type: 'szOrcaMyPonitMounted' }));
  for (const [key, value] of Object.entries(testCase.storage || {})) w.localStorage.setItem(key, value);
  const executedScripts = [];
  try {
    for (const [index, element] of [...w.document.scripts].entries()) {
      const resource = element.src ? decodeURIComponent(new URL(element.src).pathname.slice(1)) : htmlResource + '#inline-' + index;
      const source = element.src ? sourceFor(config, resource).toString('utf8') : element.textContent;
      const details = { resource, kind: element.src ? 'original-external-script' : 'complete-original-inline-script' };
      if (!element.src) {
        const offset = html.indexOf(source);
        if (offset < 0 || html.indexOf(source, offset + 1) !== -1) throw new Error('Inline body does not bind uniquely to original HTML');
        details.html_resource = htmlResource;
        details.html_sha256 = digest(Buffer.from(html));
        details.html_start_utf16 = offset;
        details.html_end_utf16 = offset + source.length;
        details.html_start_byte = Buffer.byteLength(html.slice(0, offset));
        details.html_end_byte = details.html_start_byte + Buffer.byteLength(source);
      }
      evaluate(source, prefix + resource, context, details);
      executedScripts.push(resource);
    }
    // This obtains Vue's actual mounted public proxy. No setup call, ref or computed value is replaced.
    publicInstance = vm.runInContext('app._container._vnode.component.proxy', context);
    await w.Vue.nextTick();
  } catch (error) {
    w.close();
    throw error;
  }
  const initialHostHandler = w.postMessage;
  const originalVueRef = w.Vue.ref, originalVueCreateApp = w.Vue.createApp;

  async function flush() {
    await w.Vue.nextTick();
    await Promise.resolve();
    await w.Vue.nextTick();
    await new Promise(resolve => setImmediate(resolve));
  }
  function componentState() {
    const names = ['page_lang', 'user_name', 'show_user_points', 'user_email', 'user_points', 'channel_list', 'site_url', 'benefits_list', 'pointsList', 'request_type_channel_list', 'request_type_benefits_list', 'request_type_site_url', 'request_type_total_point', 'request_type_points_list', 'point_tab_current', 'total_income', 'total_expenditure', 'page', 'pageSize', 'total', 'table_loading', 'loading_total_point', 'loading_channel_list', 'loading_site_url', 'loading_benefits_list', 'loading_points_list', 'has_open_site_url'];
    return Object.fromEntries(names.map(name => [name, normalized(publicInstance[name])]));
  }
  function state() {
    return {
      app: componentState(),
      mounted: Boolean(vm.runInContext('app._container._vnode', context)),
      host_handler_is_base: w.postMessage === w.HandleStudio,
      host_handler_is_initial_mounted: w.postMessage === initialHostHandler,
      point_event_count: customEvents.length,
      selected_menus: [...w.document.querySelectorAll('.BtnItemSelected')].map(el => el.getAttribute('menu')),
      lang_storage: w.localStorage.getItem('BambuWebLang'),
      helpers: Object.fromEntries([...helpers].map(([id, helper]) => [id, { status: helper.status, value: normalized(helper.value), error: helper.error, loading: helper.loading ? normalized(helper.loading.value) : { $undefined: true }, handler_restored: w.postMessage === helper.originalHandler }])),
      reference_identity: Object.fromEntries([...rememberedReferences].map(([id, remembered]) => [id, vm.runInContext(remembered.expression, context) === remembered.value])),
      original_Vue_functions_preserved: w.Vue.ref === originalVueRef && w.Vue.createApp === originalVueCreateApp,
    };
  }
  function decode(value) {
    if (value && typeof value === 'object' && value.$undefined === true) return undefined;
    if (value && typeof value === 'object' && value.$number) return Number(value.$number);
    if (value && typeof value === 'object' && value.$circular === true) { const object = new w.Object(); object.self = object; return object; }
    return w.JSON.parse(JSON.stringify(value));
  }
  async function act(action) {
    if (action.op === 'host') {
      hostDeliveries.push({ kind: 'explicit-host-delivery', message: normalized(action.message) });
      return w.postMessage(decode(action.message));
    }
    if (action.op === 'global') return w[action.name](...(action.args || []).map(decode));
    if (action.op === 'component') return publicInstance[action.name](...(action.args || []).map(decode));
    if (action.op === 'clock') { clock.value = action.ms; clock.step = action.step || 0; return; }
    if (action.op === 'native_fault') { fault.command = action.command; fault.request_prefix = action.request_prefix || null; return; }
    if (action.op === 'native_response') { fault.synchronous_response = action.message; return; }
    if (action.op === 'remember_expression') { rememberedReferences.set(action.id, { expression: action.expression, value: vm.runInContext(action.expression, context) }); return; }
    if (action.op === 'missing_native') { w.wx = undefined; return; }
    if (action.op === 'storage') { w.localStorage.setItem(action.key, action.value); return; }
    if (action.op === 'fixture') {
      const container = w.document.createElement('div');
      container.setAttribute('data-characterization-fixture', action.name);
      container.innerHTML = fs.readFileSync(path.join(config.fixture_dir, action.name + '.html'), 'utf8');
      w.document.body.appendChild(container);
      return;
    }
    if (action.op === 'click') {
      const element = w.document.querySelectorAll(action.selector)[action.index || 0];
      if (!element) throw new Error('Fixture click target missing: ' + action.selector);
      if (action.original_attribute) {
        const text = element.getAttribute('onclick');
        if (text === null) throw new Error('Original event attribute missing');
        return evaluate(text, prefix + htmlResource + '#explicit-attribute-' + action.selector, context, { kind: 'explicit-original-attribute-delivery' });
      }
      element.click();
      return;
    }
    if (action.op === 'unmount') return vm.runInContext('app.unmount()', context);
    if (action.op === 'helper_start') {
      const factory = vm.runInContext('createRequestHandler', context);
      const loading = action.with_loading === false ? undefined : w.Vue.ref(false);
      const helper = { loading, status: 'pending', value: undefined, error: null, originalHandler: w.postMessage };
      helpers.set(action.id, helper);
      const promise = factory()(action.url, action.request_type, loading);
      promise.then(value => { helper.status = 'fulfilled'; helper.value = value; }, error => { helper.status = 'rejected'; helper.error = { name: error.name, message: error.message }; });
      return;
    }
    throw new Error('Unknown fixture operation: ' + action.op);
  }
  async function close() {
    try { if (vm.runInContext('app._container._vnode', context)) vm.runInContext('app.unmount()', context); await flush(); }
    finally { w.close(); }
  }
  return { w, context, publicInstance, executedScripts, nativeEvents, rawMessages, hostDeliveries, resourceEvents, schedulerEvents, customEvents, observerEvents, diagnostics, clockReads,
    state, act, flush, close, normalized,
    initialize: () => evaluate(w.document.body.getAttribute('onload'), prefix + htmlResource + '#explicit-onload-delivery', context, { kind: 'explicit-original-onload-delivery' }),
    readGlobal: expression => vm.runInContext(expression, context),
  };
}

module.exports = { createPage, normalized, evaluatedSources, digest };
