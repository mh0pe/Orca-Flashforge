'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const parserSource = process.binding('natives')['internal/deps/acorn/acorn/dist/acorn'];
const parserModule = { exports: {} };
vm.runInNewContext(parserSource, { module: parserModule, exports: parserModule.exports });
const acorn = parserModule.exports;
fs.writeFileSync(process.argv[4], parserSource);
const { JSDOM } = require(path.join(config.dom_install, 'node_modules/jsdom'));
const HOME = 'resources/web/homepage/js/home.js';
const TEXT = 'resources/web/homepage/js/text.js';
const HTML = 'resources/web/homepage/index.html';
const changedHome = new Set(['OnInit', 'HandleStudio', 'GotoMenu', 'SetLoginInfo', 'ShowStaffPick']);
const addedHome = new Set(['OnClickOpenImageGenerate3D', 'OpenUrl', 'SendNetworkRequestGet', 'SendShowPromoShare', 'SendTrackShopifyClick']);
const functionTypes = new Set(['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression']);

function strip(node) {
  if (Array.isArray(node)) return node.map(strip);
  if (node && typeof node === 'object') return Object.fromEntries(Object.entries(node).filter(([key]) => !['start', 'end', 'loc', 'raw'].includes(key)).map(([key, value]) => [key, strip(value)]));
  return node;
}
function expressionName(node) {
  if (!node) return '';
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'MemberExpression') return expressionName(node.object) + '.' + expressionName(node.property);
  if (node.type === 'Literal') return String(node.value);
  return node.type;
}
function parse(source, resource, sourceDetails = {}) {
  const ast = acorn.parse(source, { ecmaVersion: 2024, sourceType: 'script', locations: true });
  const definitions = [];
  function visit(node, parent = null, ancestors = []) {
    if (!node || typeof node !== 'object') return;
    let following = ancestors;
    if (functionTypes.has(node.type)) {
      let name = node.id?.name || '';
      if (!name && parent?.type === 'VariableDeclarator') name = expressionName(parent.id);
      if (!name && parent?.type === 'AssignmentExpression') name = expressionName(parent.left);
      if (!name && parent?.type === 'Property') name = expressionName(parent.key);
      if (!name && parent?.type === 'CallExpression') name = expressionName(parent.callee) + ':callback';
      if (!name && parent?.type === 'NewExpression') name = expressionName(parent.callee) + ':executor';
      if (!name && parent?.type === 'ReturnStatement') name = 'returned-function';
      if (!name) name = 'anonymous';
      const method = parent?.type === 'Property' && parent.method && parent.value === node;
      const extents = [{ kind: 'Acorn_function_value', start_offset: node.start, end_offset: node.end }];
      if (method && parent.start !== node.start) extents.push({ kind: 'Acorn_method_property', start_offset: parent.start, end_offset: parent.end });
      const definition = {
        id: resource + '#' + node.start + ':' + node.end,
        name, type: node.type, start_offset: node.start, end_offset: node.end,
        source_sha256: sha(source), definition_sha256: sha(source.slice(node.start, node.end)),
        loc: node.loc, async: Boolean(node.async), generator: Boolean(node.generator),
        parent_type: parent?.type || null, enclosing_function_ids: ancestors.map(a => a.id),
        qualified_name: [...ancestors.map(a => a.name), name].join('/'),
        exact_syntactic_extents: extents,
      };
      definition.role = resource === HOME ? (changedHome.has(name) && !ancestors.length ? 'changed_home_function' : addedHome.has(name) && !ancestors.length ? 'added_home_function' : 'inherited_home_dependency') : resource === TEXT ? 'added_translation_function' : 'added_inline_application_function';
      definitions.push(definition);
      following = [...ancestors, definition];
    }
    for (const [key, child] of Object.entries(node)) {
      if (['loc', 'start', 'end'].includes(key)) continue;
      if (Array.isArray(child)) {
        for (const value of child) if (value?.type) visit(value, node, following);
      } else if (child?.type) {
        visit(child, node, following);
      }
    }
  }
  visit(ast);
  return { resource, source_sha256: sha(source), utf8_bytes: Buffer.byteLength(source), utf16_code_units: source.length, source_details: sourceDetails, functions: definitions, ast };
}
const sources = {};
for (const resource of [HOME, TEXT]) {
  const source = fs.readFileSync(path.join(config.source_root, resource), 'utf8');
  sources[resource] = parse(source, resource, { kind: 'complete_original_external_script' });
}
const html = fs.readFileSync(path.join(config.source_root, HTML), 'utf8');
const dom = new JSDOM(Buffer.from(html));
for (const [index, element] of [...dom.window.document.scripts].entries()) {
  if (element.src) continue;
  const source = element.textContent, offset = html.indexOf(source);
  if (offset < 0 || html.indexOf(source, offset + 1) !== -1) throw new Error('Inline source does not map uniquely to HTML');
  const resource = HTML + '#inline-' + index;
  sources[resource] = parse(source, resource, { kind: 'complete_original_inline_script', html_sha256: sha(html), html_start_utf16: offset, html_end_utf16: offset + source.length, html_start_byte: Buffer.byteLength(html.slice(0, offset)), html_end_byte: Buffer.byteLength(html.slice(0, offset + source.length)) });
  if (index === 19) for (const definition of sources[resource].functions) definition.role = 'inherited_keyboard_dependency';
}
dom.window.close();

const baseHome = fs.readFileSync(path.join(config.upstream_root, HOME), 'utf8');
const baseAST = acorn.parse(baseHome, { ecmaVersion: 2024, sourceType: 'script' });
const forkAST = sources[HOME].ast;
const baseFunctions = new Map(baseAST.body.filter(n => n.type === 'FunctionDeclaration').map(n => [n.id.name, n]));
const forkFunctions = new Map(forkAST.body.filter(n => n.type === 'FunctionDeclaration').map(n => [n.id.name, n]));
const delta = [];
for (const [name, node] of forkFunctions) delta.push({ name, classification: !baseFunctions.has(name) ? 'added' : JSON.stringify(strip(node)) === JSON.stringify(strip(baseFunctions.get(name))) ? 'structurally_identical' : 'changed' });
for (const name of baseFunctions.keys()) if (!forkFunctions.has(name)) delta.push({ name, classification: 'deleted' });
for (const row of delta) {
  if ((row.classification === 'changed') !== changedHome.has(row.name)) throw new Error('Changed-function inventory differs from independent expected list: ' + row.name);
  if ((row.classification === 'added') !== addedHome.has(row.name)) throw new Error('Added-function inventory differs from independent expected list: ' + row.name);
}
for (const item of Object.values(sources)) delete item.ast;
const targets = Object.values(sources).flatMap(item => item.functions.filter(f => !f.role.startsWith('inherited_')).map(f => ({ resource: item.resource, ...f })));
const output = {
  schema_version: 1,
  parser: { name: 'Acorn', version: acorn.version, source_sha256: sha(parserSource), source: 'parser-source.cjs', exposure: "process.binding('natives')['internal/deps/acorn/acorn/dist/acorn']", undocumented_runtime_exposure: true },
  offset_unit: 'UTF-16 code units', sources, targets, target_function_bodies: targets.length,
  home_delta: { comparison: 'exact parsed AST excluding positions and literal raw spelling', fork_sha256: sha(fs.readFileSync(path.join(config.source_root, HOME))), upstream_sha256: sha(baseHome), functions: delta },
  exclusions: ['deleted SetLoginPanelVisibility integration obligation', 'top-level translation value semantics and locale completeness', 'Vue-generated template functions', 'inherited keyboard/mousewheel functions', 'full browser layout and native integration'],
  function_inventory_is_coverage: false,
};
if (targets.length !== 34) throw new Error('Expected 34 explicit custom function bodies, found ' + targets.length);
fs.writeFileSync(process.argv[3], JSON.stringify(output, null, 2) + '\n');
process.stdout.write(JSON.stringify({ target_function_bodies: targets.length, parser: acorn.version, home_delta: Object.fromEntries(['changed', 'added', 'structurally_identical', 'deleted'].map(c => [c, delta.filter(d => d.classification === c).length])) }) + '\n');
