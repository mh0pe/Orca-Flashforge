'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const [configPath, outputPath, parserPath] = process.argv.slice(2);
if (!parserPath) throw new Error('Supply inventory configuration, output and parser snapshot paths');
const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));
const parserSource = process.binding('natives')['internal/deps/acorn/acorn/dist/acorn'];
if (typeof parserSource !== 'string') throw new Error('Pinned bundled Acorn unavailable');
const loaded = { exports: {} };
vm.runInNewContext(parserSource, { module: loaded, exports: loaded.exports }, { timeout: 3000 });
const parser = loaded.exports;
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const fnTypes = new Set(['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression']);

function walk(node, visit, parentFunction = null) {
  if (!node || typeof node !== 'object' || !node.type) return;
  visit(node, parentFunction);
  const nextParent = fnTypes.has(node.type) ? node : parentFunction;
  for (const [key, value] of Object.entries(node)) {
    if (key === 'loc') continue;
    if (Array.isArray(value)) for (const child of value) walk(child, visit, nextParent);
    else if (value && typeof value === 'object' && value.type) walk(value, visit, nextParent);
  }
}

function parseFile(filename, page) {
  const bytes = fs.readFileSync(filename), source = bytes.toString('utf8');
  const ast = parser.parse(source, { ecmaVersion: 2024, sourceType: 'script', locations: true });
  const functions = [];
  walk(ast, (node, parent) => {
    if (!fnTypes.has(node.type)) return;
    functions.push({ name: node.id?.name || '<anonymous@' + node.start + '>',
      kind: node.type, top_level: parent === null,
      start_offset: node.start, end_offset: node.end,
      body_start_offset: node.body.start, body_end_offset: node.body.end,
      location: node.loc, source_slice_sha256: digest(source.slice(node.start, node.end)) });
  });
  const result = { filename, bytes: bytes.length, source_sha256: digest(bytes), utf16_code_units: source.length,
    explicit_function_bodies: functions.length, functions };
  if (page) {
    const entry = page === '21' ? 'GotoFilamentPage' : 'ConfirmSelect';
    const entryNode = ast.body.find(n => n.type === 'FunctionDeclaration' && n.id.name === entry);
    if (!entryNode) throw new Error('Missing original entrypoint');
    const calls = [], guards = [];
    walk(entryNode.body, node => {
      if (node.type === 'CallExpression' && node.callee.type === 'Identifier' && ['OnExit', 'OnExitFilter'].includes(node.callee.name))
        calls.push({ name: node.callee.name, start_offset: node.start, end_offset: node.end });
      if (node.type === 'BinaryExpression' && node.left.type === 'Identifier' && node.left.name === 'nChoose')
        guards.push({ operator: node.operator, right_value: node.right.value, start_offset: node.start, end_offset: node.end });
    });
    if (calls.length !== 1 || guards.length !== 1) throw new Error('Ambiguous call or entrypoint guard');
    if (!ast.body.some(n => n.type === 'FunctionDeclaration' && n.id.name === calls[0].name)) throw new Error('Callee is not declared in the original program scope');
    result.custom_entrypoint = entry;
    result.entrypoint_selection_call = calls[0];
    result.entrypoint_guard = guards[0];
    result.original_program_scope_callee = true;
  }
  return result;
}

const result = { schema_version: 1, offset_unit: 'UTF-16 code units', offsets_end_exclusive: true,
  parser: { name: 'Acorn', version: parser.version, source_sha256: digest(parserSource),
    node: process.version, bundled_module: 'internal/deps/acorn/acorn/dist/acorn',
    uses_undocumented_node_exposure: true, ecma_version: 2024 }, variants: {}, helpers: {} };
for (const [label, entry] of Object.entries(config.variants)) {
  result.variants[label] = { pages: {} };
  for (const [page, filename] of Object.entries(entry.pages)) result.variants[label].pages[page] = parseFile(filename, page);
}
for (const [resource, filename] of Object.entries(config.helpers)) result.helpers[resource] = parseFile(filename, null);
fs.writeFileSync(parserPath, parserSource);
fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + '\n');
process.stdout.write(JSON.stringify({ status: 'passed', parser: parser.version, variants: Object.keys(result.variants), pages_per_variant: 2 }) + '\n');
