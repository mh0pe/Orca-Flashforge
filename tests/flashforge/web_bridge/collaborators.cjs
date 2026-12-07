'use strict';

// Explicit external collaborators for the original script. These do not model
// browser layout, cookie storage/expiry, jQuery's selector engine, HTTP or WX.
const vm = require('node:vm');

function createEnvironment() {
  const NativeDate = Date;
  const state = { now: 0, links: [], cookieHeader: '', cookieWrites: [], ajax: [], messages: [], logs: [], events: [], timers: [] };
  class ControlledDate extends NativeDate {
    constructor(...args) { super(...(args.length ? args : [state.now])); }
    static now() { return state.now; }
  }
  const head = {
    appendChild(element) {
      element.parentNode = head;
      state.links.push(element);
      state.events.push(['append', element.href]);
      return element;
    },
  };
  function link(href) {
    return {
      href, rel: '', type: '', parentNode: null,
      remove() {
        const index = state.links.indexOf(this);
        if (index >= 0) state.links.splice(index, 1);
        this.parentNode = null;
        state.events.push(['remove', this.href]);
      },
    };
  }
  const document = {
    location: null,
    getElementsByTagName(name) {
      if (name !== 'head') throw new Error('Unsupported external DOM lookup: ' + name);
      return [head];
    },
    createElement(name) {
      if (name !== 'link') throw new Error('Unsupported external DOM creation: ' + name);
      state.events.push(['create', name]);
      return link('');
    },
    get cookie() { return state.cookieHeader; },
    set cookie(value) { state.cookieWrites.push(String(value)); },
  };
  function $(selector) {
    const prefix = "head link[href='", suffix = "']";
    if (typeof selector !== 'string' || !selector.startsWith(prefix) || !selector.endsWith(suffix)) {
      throw new Error('Unsupported external jQuery selection: ' + String(selector));
    }
    const href = selector.slice(prefix.length, -suffix.length);
    state.events.push(['select', selector]);
    // A recorded snapshot collection, matching the shape used by the source.
    return state.links.filter(element => element.href === href);
  }
  $.post = (...args) => {
    state.ajax.push({ method: 'post', args });
    if (state.ajaxError) throw state.ajaxError;
  };
  $.get = (...args) => {
    state.ajax.push({ method: 'get', args });
    if (state.ajaxError) throw state.ajaxError;
  };
  const wx = {
    postMessage(message) {
      state.events.push(['wx', message]);
      state.messages.push(message);
      if (state.wxError) throw state.wxError;
      return 37;
    },
  };
  const sandbox = {
    Date: ControlledDate, document, navigator: { userAgent: '' }, $, wx,
    console: { log(...args) { state.logs.push(args); state.events.push(['log', ...args]); } },
    setInterval(code, milliseconds) {
      const id = state.timers.length + 1;
      state.timers.push({ id, code, milliseconds });
      return id;
    },
  };
  sandbox.window = sandbox;
  const context = vm.createContext(sandbox, { name: 'frozen-globalapi-with-declared-external-collaborators' });
  function reset(options = {}) {
    state.now = NativeDate.parse(options.now || '2024-01-02T03:04:05.000Z');
    state.links = [];
    state.cookieHeader = options.cookie || '';
    for (const name of ['cookieWrites', 'ajax', 'messages', 'logs', 'events', 'timers']) state[name] = [];
    state.ajaxError = null;
    state.wxError = null;
    sandbox.navigator.userAgent = options.userAgent || 'ordinary-browser';
    sandbox.location = new URL(options.url || 'https://fixture.invalid/index.html');
    document.location = sandbox.location;
    sandbox.wx = wx;
    for (const href of options.links || []) head.appendChild(link(href));
    state.events = [];
  }
  reset();
  return {
    context, sandbox, state, reset,
    evaluate(code) { return vm.runInContext(code, context, { filename: 'fixture-expression.js', timeout: 1000 }); },
    tick(index = 0) {
      const timer = state.timers[index];
      if (!timer || typeof timer.code !== 'string') throw new Error('Expected a captured string interval');
      return vm.runInContext(timer.code, context, { filename: 'external-timer-dispatch.js', timeout: 1000 });
    },
  };
}

module.exports = { createEnvironment };
