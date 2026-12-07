'use strict';
const fs = require('node:fs'), vm = require('node:vm'), crypto = require('node:crypto');
const [forkPath, canonicalPath, outputPath, parserPath] = process.argv.slice(2);
if (!parserPath) throw new Error('Supply both sources, inventory output and parser snapshot');
const parserSource = process.binding('natives')['internal/deps/acorn/acorn/dist/acorn'];
if (typeof parserSource !== 'string') throw new Error('Pinned bundled Acorn source unavailable');
const loaded = { exports: {} };
vm.runInNewContext(parserSource, { module: loaded, exports: loaded.exports }, { timeout: 3000 });
const parser = loaded.exports;
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const fnTypes = new Set(['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression']);
const result = { schema_version: 1, offset_unit: 'UTF-16 code units', offsets_end_exclusive: true,
  parser: { name: 'Acorn', version: parser.version, node: process.version,
    source_sha256: digest(parserSource), bundled_module: 'internal/deps/acorn/acorn/dist/acorn',
    uses_undocumented_node_exposure: true, ecma_version: 2024 }, sources: {} };
for (const [label, filename] of [['fork', forkPath], ['canonical', canonicalPath]]) {
  const bytes = fs.readFileSync(filename), source = bytes.toString('utf8');
  const ast = parser.parse(source, { ecmaVersion: 2024, sourceType: 'script', locations: true });
  const functions = [];
  function walk(node, ancestors) {
    if (!node || typeof node !== 'object' || !node.type) return;
    if (fnTypes.has(node.type)) {
      functions.push({ node, ancestors });
      ancestors = [...ancestors, node];
    }
    for (const [key, value] of Object.entries(node)) {
      if (key === 'loc') continue;
      if (Array.isArray(value)) for (const child of value) walk(child, ancestors);
      else if (value && typeof value === 'object' && value.type) walk(value, ancestors);
    }
  }
  walk(ast, []);
  const targets = [];
  for (const [name, binding] of [['os', 'n'], ['ps', 'e']]) {
    const matches = functions.filter(item => item.node.type === 'FunctionDeclaration' && item.node.id?.name === name);
    if (matches.length !== 1) throw new Error('Ambiguous affected function ' + name);
    const { node, ancestors } = matches[0];
    const declarations = [];
    function declarationsIn(node) {
      if (!node || typeof node !== 'object' || !node.type || fnTypes.has(node.type)) return;
      if (node.type === 'VariableDeclaration') {
        for (const d of node.declarations) if (d.id.type === 'Identifier' && d.id.name === binding)
          declarations.push({ kind: node.kind, start: d.start, end: d.end });
      }
      for (const [key, value] of Object.entries(node)) {
        if (key === 'loc') continue;
        if (Array.isArray(value)) for (const child of value) declarationsIn(child);
        else if (value && typeof value === 'object' && value.type) declarationsIn(value);
      }
    }
    declarationsIn(node.body);
    if (node.params.some(p => p.type === 'Identifier' && p.name === binding)) throw new Error('Target is a parameter');
    if (declarations.length !== (label === 'canonical' ? 1 : 0)) throw new Error('Unexpected declaration inventory');
    const factory = ancestors[ancestors.length - 1], outer = ancestors[ancestors.length - 2];
    if (!factory || !outer) throw new Error('Unexpected factory ancestry');
    let enclosing;
    if (name === 'os') {
      const matches = factory.body.body.filter(item => item.type === 'FunctionDeclaration' && item.id?.name === binding);
      if (matches.length !== 1) throw new Error('Shared property-key helper binding is ambiguous');
      enclosing = { kind: 'factory_function_declaration', name: binding,
        start: matches[0].start, end: matches[0].end,
        source_sha256: digest(source.slice(matches[0].start, matches[0].end)) };
    } else {
      if (!outer.params.some(p => p.type === 'Identifier' && p.name === binding)) throw new Error('Worker flag parameter missing');
      enclosing = { kind: 'outer_iife_parameter', name: binding, function_name: outer.id?.name,
        start: outer.start, end: outer.end };
    }
    targets.push({ name, binding, start_offset: node.start, end_offset: node.end,
      body_start_offset: node.body.start, body_end_offset: node.body.end, location: node.loc,
      source_slice_sha256: digest(source.slice(node.start, node.end)),
      local_declarations: declarations, enclosing_binding: enclosing,
      resolved_binding: label === 'canonical' ? 'local_hoisted_var' : enclosing.kind });
  }
  result.sources[label] = { source_sha256: digest(bytes), bytes: bytes.length,
    utf16_code_units: source.length, explicit_function_bodies_in_vendor_bundle: functions.length,
    affected_function_bodies: targets };
}
fs.writeFileSync(parserPath, parserSource);
fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify({ status: 'passed', affected_functions: 2,
  fork_explicit_functions: result.sources.fork.explicit_function_bodies_in_vendor_bundle, parser: parser.version }));
