'use strict';

const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const inspector = require('node:inspector');
const crypto = require('node:crypto');
const { createEnvironment } = require('./collaborators.cjs');

function argumentsMap() {
  const result = {};
  for (let index = 2; index < process.argv.length; index += 2) result[process.argv[index]] = process.argv[index + 1];
  for (const name of ['--source', '--source-url', '--result']) if (!result[name]) throw new Error('Missing ' + name);
  return result;
}
function digest(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function plain(value) { return JSON.parse(JSON.stringify(value)); }

async function main() {
  const options = argumentsMap();
  if (process.env.TZ !== 'UTC') throw new Error('This deterministic date profile requires TZ=UTC');
  const bytes = fs.readFileSync(options['--source']);
  const source = bytes.toString('utf8');
  const session = options['--raw-coverage'] ? new inspector.Session() : null;
  const post = (method, params = {}) => new Promise((resolve, reject) => session.post(method, params, (error, result) => error ? reject(error) : resolve(result)));
  const result = { schema_version: 1, status: 'running', source_url: options['--source-url'], source_sha256: digest(bytes),
    source_utf16_units: source.length, cases: [], assertions_passed: 0, failures: [],
    runtime: { executable: process.execPath, node: process.version, v8: process.versions.v8, versions: process.versions,
      platform: process.platform, arch: process.arch, flags: process.execArgv, timezone: process.env.TZ },
    coverage_requested: Boolean(session), custom_functions_replaced: false };
  const env = createEnvironment();
  let assertions = 0;
  const equal = (actual, expected, label) => { assert.equal(actual, expected, label); assertions++; };
  const deep = (actual, expected, label) => { assert.deepEqual(plain(actual), plain(expected), label); assertions++; };
  const throws = (action, name) => { assert.throws(action, error => error?.name === name); assertions++; };
  const run = (name, action, config) => {
    if (config !== false) env.reset(config);
    const before = assertions;
    try {
      action();
      result.cases.push({ name, status: 'passed', assertions_passed: assertions - before });
    } catch (error) {
      const failure = { name, error_name: error.name, code: error.code || null, message: error.message };
      result.failures.push(failure);
      result.cases.push({ ...failure, status: 'failed', assertions_passed: assertions - before });
    }
  };
  try {
    if (session) {
      session.connect();
      await post('Profiler.enable');
      await post('Profiler.startPreciseCoverage', { callCount: true, detailed: true, allowTriggeredUpdates: false });
    }
    new vm.Script(source, { filename: options['--source-url'] }).runInContext(env.context, { timeout: 1000 });
    const api = env.sandbox;
    const functionNames = ['GetFullToday', 'GetFullDate', 'Unixtimestamp2Date', 'GetQueryString', 'GetGetStr', 'IsJson',
      'HttpReq', 'setCookie', 'getCookie', 'checkCookie', 'clearCookie', 'IsInSlicer', 'SendWXMessage', 'RemoveCssLink',
      'AddCssLink', 'CheckCssLinkExist', 'SwitchDarkMode', 'ExecuteDarkMode'];
    const functionIdentities = new Map(functionNames.map(name => [name, api[name]]));
    const prototypeIdentities = env.evaluate('[Array.prototype.in_array, String.prototype.trim, String.prototype.ltrim, String.prototype.rtrim]');

    run('startup_light_theme_and_interval', () => {
      equal(env.state.links.length, 0);
      deep(env.state.timers, [{ id: 1, code: "ExecuteDarkMode('css/dark.css')", milliseconds: 1000 }]);
    }, false);
    run('today_padded', () => equal(api.GetFullToday(), '2024-01-02'));
    run('today_double_digits', () => equal(api.GetFullToday(), '2024-11-23'), { now: '2024-11-23T12:34:56.000Z' });
    run('today_leap_day', () => equal(api.GetFullToday(), '2000-02-29'), { now: '2000-02-29T00:00:00.000Z' });
    run('full_date_padded_fields', () => deep(api.GetFullDate(), {
      nyear: 2024, nmonth: 1, nday: 2, nhour: 3, nminute: 4, nsecond: 5, nweek: 2, ndate: 2,
      strdate: '2024-01-02', strFulldate: '2024-01-02 03:04:05',
    }));
    run('full_date_double_digit_fields', () => deep(api.GetFullDate(), {
      nyear: 2024, nmonth: 11, nday: 23, nhour: 12, nminute: 34, nsecond: 56, nweek: 6, ndate: 23,
      strdate: '2024-11-23', strFulldate: '2024-11-23 12:34:56',
    }), { now: '2024-11-23T12:34:56.000Z' });
    run('full_date_midnight_year_rollover', () => {
      equal(api.GetFullDate().strFulldate, '2025-01-01 00:00:00');
      equal(api.GetFullDate().nweek, 3);
    }, { now: '2025-01-01T00:00:00.000Z' });
    run('full_date_nine_ten_boundaries', () => equal(api.GetFullDate().strFulldate, '2024-10-09 09:10:09'), { now: '2024-10-09T09:10:09.000Z' });
    for (const [name, value, expected] of [
      ['epoch', 0, '1970-01-01'], ['negative', -1, '1969-12-31'], ['leap', 951782400, '2000-02-29'],
      ['padded', 1704153600, '2024-01-02'], ['numeric_string', '1704153600', '2024-01-02'],
      ['fraction', 0.999, '1970-01-01'], ['invalid', NaN, 'NaN-NaN-NaN'],
    ]) run('unix_' + name, () => equal(api.Unixtimestamp2Date(value), expected));

    run('array_element_boundaries', () => {
      equal(env.evaluate('[10, 20].in_array(1)'), false);
      equal(env.evaluate('[10, 20].in_array(10)'), true);
      equal(env.evaluate('["file-long", "other"].in_array("file")'), false);
      equal(env.evaluate('["first", "last"].in_array("last")'), true);
    });
    run('array_coercion_and_duplicates', () => {
      equal(env.evaluate('[1, 1].in_array("1")'), true);
      equal(env.evaluate('[false, null].in_array(false)'), true);
    });
    run('array_delimiter_and_empty_characterization', () => {
      equal(env.evaluate('["a,b"].in_array("a")'), true);
      equal(env.evaluate('[].in_array("")'), true);
      equal(env.evaluate('[].in_array("missing")'), false);
    });
    run('array_custom_separator_characterization', () => {
      equal(env.evaluate('let custom = ["a", "b"]; custom.S = "|"; custom.in_array("a")'), false);
      equal(env.evaluate('custom.in_array("a|b")'), true);
    });
    for (const [name, input, expected] of [
      ['both_sides', '  a b  ', ['a b', 'a b  ', '  a b']],
      ['no_spaces', 'word', ['word', 'word', 'word']],
      ['empty', '', ['', '', '']],
      ['all_whitespace', '\t\n ', ['', '', '']],
      ['unicode', '\u00a0x\ufeff', ['x', 'x\ufeff', '\u00a0x']],
    ]) run('string_' + name, () => {
      const value = JSON.stringify(input);
      deep(env.evaluate('[' + value + '.trim(), ' + value + '.ltrim(), ' + value + '.rtrim()]'), expected);
    });
    run('string_override_non_string_receiver_characterization', () => throws(() => env.evaluate('String.prototype.trim.call(17)'), 'TypeError'));

    run('query_percent_decoding', () => {
      equal(api.GetQueryString('name'), 'a b');
      equal(api.GetQueryString('unicode'), '中');
      equal(api.GetQueryString('plus'), 'a+b');
    }, { url: 'https://fixture.invalid/?name=a%20b&unicode=%u4E2D&plus=a+b' });
    run('query_order_duplicates_and_empty_value', () => {
      equal(api.GetQueryString('id'), 'first');
      equal(api.GetQueryString('empty'), '');
      equal(api.GetQueryString('last'), 'end');
    }, { url: 'https://fixture.invalid/?id=first&id=second&empty=&last=end' });
    run('query_missing_or_empty_search', () => equal(api.GetQueryString('missing'), null));
    run('query_similar_key_is_not_plain_match', () => equal(api.GetQueryString('id'), null), { url: 'https://fixture.invalid/?userid=other' });
    run('query_regex_name_characterization', () => equal(api.GetQueryString('a.b'), 'wildcard'), { url: 'https://fixture.invalid/?aXb=wildcard' });
    run('query_malformed_regex_name_throws', () => throws(() => api.GetQueryString('['), 'SyntaxError'));
    run('get_string_includes_fragment_after_question', () => equal(api.GetGetStr(), 'a=1#part'), { url: 'https://fixture.invalid/page?a=1#part' });
    run('get_string_no_question', () => equal(api.GetGetStr(), ''), { url: 'https://fixture.invalid/page#part' });
    run('get_string_trailing_question', () => equal(api.GetGetStr(), ''), { url: 'https://fixture.invalid/page?' });

    run('json_objects_arrays_and_scalars', () => {
      deep(api.IsJson('{"a":[1,true,null],"b":"x"}'), { a: [1, true, null], b: 'x' });
      equal(api.IsJson('0'), 0); equal(api.IsJson('false'), false); equal(api.IsJson('"text"'), 'text'); equal(api.IsJson('null'), null);
    });
    run('json_invalid_is_null', () => {
      for (const value of ['', '{', '[1,]', 'undefined', undefined]) equal(api.IsJson(value), null);
    });
    run('post_forwards_data_and_callback', () => {
      let calls = 0; const callback = value => { calls += value; };
      const data = { exact: 'payload' };
      equal(api.HttpReq('/endpoint', 'PoSt', data, callback), undefined);
      equal(env.state.ajax.length, 1); equal(env.state.ajax[0].method, 'post');
      equal(env.state.ajax[0].args[0], '/endpoint'); equal(env.state.ajax[0].args[1], data); equal(env.state.ajax[0].args[2], callback);
      env.state.ajax[0].args[2](3); equal(calls, 3);
    });
    run('get_forwards_only_url_and_callback', () => {
      const callback = () => 'callback';
      api.HttpReq('/endpoint?q=1', 'GET', { deliberately: 'not forwarded' }, callback);
      equal(env.state.ajax[0].method, 'get'); equal(env.state.ajax[0].args.length, 2);
      equal(env.state.ajax[0].args[0], '/endpoint?q=1'); equal(env.state.ajax[0].args[1], callback);
    });
    run('unsupported_http_method_ignored', () => { equal(api.HttpReq('/x', 'PUT', 'data', null), undefined); equal(env.state.ajax.length, 0); });
    run('invalid_http_action_throws', () => throws(() => api.HttpReq('/x', null, null, null), 'TypeError'));
    run('http_collaborator_failure_propagates', () => { env.state.ajaxError = new Error('external failure'); throws(() => api.HttpReq('/x', 'post', '', null), 'Error'); });

    run('cookie_expiry_and_path', () => {
      api.setCookie('name', 'a b', 60, '/app');
      deep(env.state.cookieWrites, ['name=a%20b;expires=Tue, 02 Jan 2024 03:05:05 GMT;path=/app']);
    });
    run('cookie_expiry_without_path', () => { api.setCookie('name', 'value', 2); deep(env.state.cookieWrites, ['name=value;expires=Tue, 02 Jan 2024 03:04:07 GMT']); });
    run('cookie_path_without_expiry', () => { api.setCookie('name', 'value', 0, '/'); deep(env.state.cookieWrites, ['name=value;path=/']); });
    run('cookie_default_arguments', () => { api.setCookie('name', 'value'); deep(env.state.cookieWrites, ['name=value']); });
    run('cookie_truthy_numeric_zero_string', () => { api.setCookie('name', 'value', '0'); deep(env.state.cookieWrites, ['name=value;expires=Tue, 02 Jan 2024 03:04:05 GMT']); });
    run('cookie_legacy_unicode_encoding', () => { api.setCookie('name', '中'); deep(env.state.cookieWrites, ['name=%u4E2D']); });
    run('cookie_read_middle_and_last', () => { equal(api.getCookie('second'), 'a b'); equal(api.getCookie('last'), 'tail'); }, { cookie: 'first=x; second=a%20b; last=tail' });
    run('cookie_read_missing', () => equal(api.getCookie('missing'), ''), { cookie: 'present=value' });
    run('cookie_read_empty_header', () => equal(api.getCookie('present'), ''));
    run('cookie_partial_name_characterization', () => equal(api.getCookie('id'), 'prefix'), { cookie: 'userid=prefix; id=correct' });
    run('cookie_encoding_mismatch_throws', () => throws(() => api.getCookie('name'), 'URIError'), { cookie: 'name=%u4E2D' });
    run('cookie_reserved_escape_characterization', () => equal(api.getCookie('name'), 'a%3Fb'), { cookie: 'name=a%3Fb' });
    run('cookie_globals_and_check', () => {
      equal(api.checkCookie('name'), true); equal(api.username, 'value'); equal(api.c_start, 5); equal(api.c_end, 10);
      deep(env.state.logs, [['value']]);
    }, { cookie: 'name=value' });
    run('cookie_empty_check_false', () => { equal(api.checkCookie('name'), false); deep(env.state.logs, [['']]); }, { cookie: 'name=' });
    run('clear_cookie_uses_past_expiry', () => { api.clearCookie('name'); deep(env.state.cookieWrites, ['name=;expires=Tue, 02 Jan 2024 03:04:04 GMT']); });

    run('slicer_match_returns_match_array', () => {
      const matched = api.IsInSlicer(); equal(Array.isArray(matched), true); equal(matched[0], 'bBl-sLiCeR');
    }, { userAgent: 'platform bBl-sLiCeR 2.0' });
    run('ordinary_browser_has_no_slicer_match', () => equal(api.IsInSlicer(), null));
    run('wx_without_slicer_logs_but_does_not_dispatch', () => { api.SendWXMessage('plain'); equal(env.state.messages.length, 0); deep(env.state.logs, [['plain']]); });
    run('wx_slicer_transmits_exact_payload', () => {
      const payload = '{"command":"x","text":"中 \\"quoted\\""}';
      equal(api.SendWXMessage(payload), undefined);
      deep(env.state.messages, [payload]); deep(env.state.events, [['log', payload], ['wx', payload]]);
    }, { userAgent: 'BBL-Slicer' });
    run('wx_object_identity_is_preserved', () => { const payload = { exact: 1 }; api.SendWXMessage(payload); equal(env.state.messages[0], payload); }, { userAgent: 'BBL-Slicer dark' });
    run('wx_missing_bridge_in_browser_is_not_accessed', () => { delete api.wx; api.SendWXMessage('ignored'); equal(env.state.messages.length, 0); });
    run('wx_missing_bridge_in_slicer_throws', () => { delete api.wx; throws(() => api.SendWXMessage('expected failure'), 'TypeError'); }, { userAgent: 'BBL-Slicer' });
    run('wx_native_failure_propagates_after_log', () => { env.state.wxError = new Error('native failure'); throws(() => api.SendWXMessage('sent'), 'Error'); deep(env.state.logs, [['sent']]); }, { userAgent: 'BBL-Slicer' });

    run('css_append_link_attributes', () => {
      equal(api.AddCssLink('custom/theme.css'), undefined); equal(env.state.links.length, 1);
      const item = env.state.links[0]; equal(item.href, 'custom/theme.css'); equal(item.rel, 'stylesheet'); equal(item.type, 'text/css');
      equal(api.CheckCssLinkExist('custom/theme.css'), 1); equal(api.CheckCssLinkExist('absent.css'), 0);
    });
    run('remove_multiple_css_links', () => {
      equal(api.CheckCssLinkExist('theme.css'), 3); api.RemoveCssLink('theme.css');
      deep(env.state.links.map(item => item.href), ['other.css']); equal(api.CheckCssLinkExist('theme.css'), 0);
    }, { links: ['theme.css', 'other.css', 'theme.css', 'theme.css'] });
    run('remove_css_no_matches', () => { api.RemoveCssLink('absent.css'); deep(env.state.links.map(item => item.href), ['other.css']); }, { links: ['other.css'] });
    run('light_mode_removes_matching_links', () => {
      api.ExecuteDarkMode('theme.css'); deep(env.state.links.map(item => item.href), ['other.css']);
    }, { userAgent: 'ordinary light browser', links: ['theme.css', 'other.css', 'theme.css'] });
    run('light_mode_without_matching_link_is_stable', () => {
      api.ExecuteDarkMode('theme.css'); deep(env.state.links.map(item => item.href), ['other.css']);
    }, { links: ['other.css'] });
    run('dark_mode_idempotent', () => {
      api.ExecuteDarkMode('theme.css'); api.ExecuteDarkMode('theme.css');
      deep(env.state.links.map(item => item.href), ['other.css', 'theme.css']);
    }, { userAgent: 'BBL-Slicer DARK', links: ['other.css'] });
    run('dark_mode_preserves_existing_duplicate_links', () => {
      api.ExecuteDarkMode('theme.css'); equal(api.CheckCssLinkExist('theme.css'), 2);
    }, { userAgent: 'dark', links: ['theme.css', 'theme.css'] });
    run('dark_substring_matching_characterization', () => {
      api.ExecuteDarkMode('theme.css'); equal(api.CheckCssLinkExist('theme.css'), 1);
    }, { userAgent: 'DarknessBrowser' });
    run('switch_mode_poll_drives_both_transitions', () => {
      api.SwitchDarkMode('custom.css');
      deep(env.state.timers, [{ id: 1, code: "ExecuteDarkMode('custom.css')", milliseconds: 1000 }]);
      equal(api.CheckCssLinkExist('custom.css'), 0);
      api.navigator.userAgent = 'dark'; env.tick(); equal(api.CheckCssLinkExist('custom.css'), 1);
      env.tick(); equal(api.CheckCssLinkExist('custom.css'), 1);
      api.navigator.userAgent = 'light'; env.tick(); equal(api.CheckCssLinkExist('custom.css'), 0);
    });
    run('repeated_switch_registers_repeated_intervals', () => {
      api.SwitchDarkMode('theme.css'); api.SwitchDarkMode('theme.css');
      equal(env.state.timers.length, 2); equal(api.CheckCssLinkExist('theme.css'), 1);
    }, { userAgent: 'dark' });
    run('custom_function_identities_preserved', () => {
      for (const [name, identity] of functionIdentities) equal(api[name], identity, name);
      const current = env.evaluate('[Array.prototype.in_array, String.prototype.trim, String.prototype.ltrim, String.prototype.rtrim]');
      for (let index = 0; index < current.length; index++) equal(current[index], prototypeIdentities[index]);
    });
    result.status = result.failures.length ? 'failed' : 'passed';
  } catch (error) {
    result.status = 'failed'; result.load_or_collection_error = { name: error.name, message: error.message, stack: error.stack };
  } finally {
    if (session) {
      try {
        const raw = await post('Profiler.takePreciseCoverage');
        fs.writeFileSync(options['--raw-coverage'], JSON.stringify(raw, null, 2) + '\n');
        await post('Profiler.stopPreciseCoverage');
        await post('Profiler.disable');
      } catch (error) { result.status = 'failed'; result.coverage_error = { name: error.name, message: error.message }; }
      session.disconnect();
    }
    result.cases_run = result.cases.length;
    result.cases_passed = result.cases.filter(item => item.status === 'passed').length;
    result.assertions_passed = assertions;
    fs.writeFileSync(options['--result'], JSON.stringify(result, null, 2) + '\n');
    console.log(JSON.stringify({ status: result.status, cases: result.cases_run, assertions: assertions, failures: result.failures,
      load_or_collection_error: result.load_or_collection_error || null }));
  }
  return result.status === 'passed' ? 0 : 1;
}

main().then(code => { process.exitCode = code; }).catch(error => { console.error(error); process.exitCode = 1; });
