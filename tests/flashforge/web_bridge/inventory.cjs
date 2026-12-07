'use strict';

const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const path = require('node:path');

function digest(value) { return crypto.createHash('sha256').update(value).digest('hex'); }

const [sourcePath, outputPath, parserSnapshot] = process.argv.slice(2);
if (!sourcePath || !outputPath || !parserSnapshot) throw new Error('Supply source, inventory and parser-snapshot paths');
const moduleName = 'internal/deps/acorn/acorn/dist/acorn';
const parserSource = process.binding('natives')[moduleName];
if (typeof parserSource !== 'string') throw new Error('This exact Node runtime does not expose its bundled Acorn parser');
const loaded = { exports: {} };
vm.runInNewContext(parserSource, { module: loaded, exports: loaded.exports }, { filename: 'node-bundled-acorn.cjs', timeout: 3000 });
const parser = loaded.exports;
if (typeof parser.parse !== 'function' || !parser.version) throw new Error('Bundled parser did not expose its actual API');
const bytes = fs.readFileSync(sourcePath);
const source = bytes.toString('utf8');
const outputDirectory = path.dirname(path.resolve(outputPath));
const relative = filename => path.relative(outputDirectory, path.resolve(filename)).split(path.sep).join('/');
const sliceDirectory = path.join(outputDirectory, 'function-slices');
fs.mkdirSync(sliceDirectory, { recursive: true });
const ast = parser.parse(source, { ecmaVersion: 2024, sourceType: 'script', locations: true, ranges: true });
const functions = [];
function visit(node, parent) {
  if (!node || typeof node !== 'object') return;
  if (['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression'].includes(node.type)) {
    let name = node.id?.name || '<anonymous>';
    if (!node.id && parent?.type === 'AssignmentExpression') name = source.slice(parent.left.start, parent.left.end);
    functions.push({
      name, syntax_kind: node.type, start_offset: node.start, end_offset: node.end,
      body_start_offset: node.body.start, body_end_offset: node.body.end,
      definition_location: node.loc, body_location: node.body.loc,
      source_slice_sha256: digest(source.slice(node.start, node.end)),
    });
  }
  for (const [key, value] of Object.entries(node)) {
    if (['loc', 'range'].includes(key)) continue;
    if (Array.isArray(value)) for (const item of value) visit(item, node);
    else if (value && typeof value === 'object' && typeof value.type === 'string') visit(value, node);
  }
}
visit(ast, null);
functions.sort((left, right) => left.start_offset - right.start_offset);
if (!functions.length) throw new Error('No explicit function bodies found');
for (const [index, entry] of functions.entries()) {
  const filename = path.join(sliceDirectory, String(index + 1).padStart(2, '0') + '-' + entry.name.replace(/[^a-zA-Z0-9_-]/g, '_') + '.js');
  fs.writeFileSync(filename, source.slice(entry.start_offset, entry.end_offset));
  entry.source_slice = relative(filename);
}
fs.writeFileSync(parserSnapshot, parserSource);
const result = {
  schema_version: 1, status: 'passed', source: relative(sourcePath), source_sha256: digest(bytes), source_utf16_units: source.length,
  parser: { name: 'Acorn', version: parser.version, bundled_module: moduleName, source: relative(parserSnapshot), source_sha256: digest(parserSource),
    supplied_by_node_version: process.version, mechanism: 'Node bundled source extracted through process.binding(natives); exact source snapshot retained',
    uses_undocumented_node_exposure: true, ecma_version: 2024, source_type: 'script' },
  offset_unit: 'UTF-16 code units', offsets_end_exclusive: true, location_lines_one_based: true, location_columns_zero_based: true,
  complete_explicit_function_inventory_for_this_file: true,
  includes_dynamic_generated_functions: false, whole_custom_source_inventory_complete: false,
  functions,
};
fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify({ status: result.status, parser: parser.version, explicit_function_bodies: functions.length }));
