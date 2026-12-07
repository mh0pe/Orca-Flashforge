#!/usr/bin/env python3
"""Verify acquired bytes and inspect reference structure, without running a slicer."""
import argparse
import collections
import hashlib
import io
import json
import posixpath
import struct
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

def digest(data):
    return hashlib.sha256(data).hexdigest()

def safe_path(root, name):
    pure = PurePosixPath(name)
    if pure.is_absolute() or '..' in pure.parts or '\\' in name:
        raise ValueError('Unsafe relative path')
    path = root.joinpath(*pure.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Path escapes corpus')
    return path

def inspect_glb(path):
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError('Short GLB')
    magic, version, length = struct.unpack_from('<4sII', data)
    if (magic, version, length) != (b'glTF', 2, len(data)):
        raise ValueError('Invalid GLB header')
    offset, chunks = 12, []
    while offset < length:
        if offset + 8 > length:
            raise ValueError('Short chunk header')
        size, kind = struct.unpack_from('<II', data, offset)
        offset += 8
        if size % 4 or offset + size > length:
            raise ValueError('Invalid GLB chunk size')
        chunks.append((kind, data[offset:offset+size]))
        offset += size
    if not chunks or chunks[0][0] != 0x4E4F534A:
        raise ValueError('Missing JSON first chunk')
    document = json.loads(chunks[0][1].decode('utf-8'))
    if document.get('asset', {}).get('version') != '2.0':
        raise ValueError('Unexpected glTF asset version')
    binaries = [body for kind,body in chunks if kind == 0x004E4942]
    buffers = document.get('buffers', [])
    for i, buffer in enumerate(buffers):
        uri = buffer.get('uri')
        if uri and not uri.startswith('data:'):
            raise ValueError('External buffer dependency: ' + uri)
        if not uri and (i != 0 or not binaries or not 0 <= len(binaries[0])-buffer['byteLength'] <= 3):
            raise ValueError('Binary buffer length mismatch')
    for view in document.get('bufferViews', []):
        start, length = view.get('byteOffset', 0), view['byteLength']
        if start < 0 or length < 0 or start+length > buffers[view['buffer']]['byteLength']:
            raise ValueError('Buffer view exceeds its buffer')
    for image in document.get('images', []):
        if image.get('uri') and not image['uri'].startswith('data:'):
            raise ValueError('External image dependency: ' + image['uri'])
    attributes = collections.Counter()
    primitives = []
    for mesh in document.get('meshes', []):
        for primitive in mesh.get('primitives', []):
            attributes.update(primitive.get('attributes', {}).keys())
            primitives.append(primitive)
    return {'format':'GLB 2.0', 'structural_checks':'passed',
            'chunks':len(chunks), 'meshes':len(document.get('meshes', [])),
            'primitives':len(primitives), 'nodes':len(document.get('nodes', [])),
            'images':len(document.get('images', [])), 'materials':len(document.get('materials', [])),
            'attribute_usage':dict(attributes), 'samplers':document.get('samplers', []),
            'extensions_required':document.get('extensionsRequired', []),
            'external_asset_dependencies':[]}

def xml_summary(stream):
    counts, metadata, root_attrs = collections.Counter(), [], None
    for event, element in ET.iterparse(stream, events=('start','end')):
        tag = element.tag.rsplit('}',1)[-1]
        if event == 'start' and root_attrs is None:
            root_attrs = dict(element.attrib)
        if event == 'end':
            counts[tag] += 1
            if tag == 'metadata':
                metadata.append({'name':element.get('name'), 'value':element.text})
            element.clear()
    return {'counts':dict(counts), 'root_attributes':root_attrs, 'metadata':metadata}

def inspect_3mf(path):
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            raise ValueError('Duplicate ZIP names')
        total = sum(i.file_size for i in infos)
        if total > 500_000_000 or any(i.file_size > 250_000_000 for i in infos):
            raise ValueError('Archive exceeds inspection limit')
        for i in infos:
            p = PurePosixPath(i.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in i.filename or i.flag_bits & 1:
                raise ValueError('Unsafe or encrypted ZIP member')
        failed = archive.testzip()
        if failed:
            raise ValueError('ZIP CRC failure: ' + failed)
        models = {}
        for name in names:
            if name.lower().endswith('.model'):
                with archive.open(name) as stream:
                    models[name] = xml_summary(stream)
        if not models:
            raise ValueError('No model XML part')
        relationships = []
        for name in names:
            if not name.lower().endswith('.rels'):
                continue
            document = ET.fromstring(archive.read(name))
            base = '' if name == '_rels/.rels' else posixpath.dirname(posixpath.dirname(name))
            for rel in document:
                target = rel.get('Target', '')
                external = rel.get('TargetMode') == 'External'
                decoded = urllib.parse.unquote(target)
                resolved = decoded.lstrip('/') if decoded.startswith('/') else posixpath.normpath(posixpath.join(base, decoded))
                relationships.append({'part':name,'target':target,'resolved_target':resolved,
                                      'external':external,'exists':None if external else resolved in names})
        configs = [n for n in names if n.lower().endswith(('.config','.json'))]
        return {'format':'3MF ZIP/OPC', 'zip_crc':'passed', 'model_xml':'parsed',
                'members':len(names), 'uncompressed_bytes':total, 'models':models,
                'config_parts':configs, 'relationships':relationships,
                'missing_relationship_targets':[r for r in relationships if r['exists'] is False],
                'note':'Structural inspection only; negative fixtures can intentionally fail package relationships.'}

def lexical_text(path):
    data = path.read_bytes()
    try:
        return data.decode('utf-8-sig'), 'utf-8-sig'
    except UnicodeDecodeError:
        return data.decode('latin-1'), 'latin-1 byte view; original encoding not inferred'

def obj_dependencies(path, root, tracked):
    text, decoding = lexical_text(path)
    counts = collections.Counter()
    materials, used_materials, defined_materials = [], set(), set()
    for line in text.splitlines():
        words = line.strip().split(None, 1)
        if not words or words[0].startswith('#'):
            continue
        counts[words[0]] += 1
        if words[0] == 'mtllib' and len(words) == 2:
            materials.append(words[1].strip())
        if words[0] == 'usemtl' and len(words) == 2:
            used_materials.add(words[1].strip())
    dependencies, missing, material_decodings = [], [], {}
    bound_dependencies = []
    def bound(candidate):
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError('OBJ dependency escapes corpus')
        relative = resolved.relative_to(root).as_posix()
        if resolved.is_file():
            if relative not in tracked:
                raise ValueError('Untracked OBJ companion: ' + relative)
            bound_dependencies.append(relative)
        return resolved
    for name in materials:
        candidate = bound(path.parent / name.replace('\\','/'))
        dependencies.append(name)
        if not candidate.is_file():
            missing.append(name)
            continue
        material_text, material_decoding = lexical_text(candidate)
        material_decodings[name] = material_decoding
        for line in material_text.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and parts[0] == 'newmtl':
                defined_materials.add(parts[1].strip())
            if len(parts) == 2 and (parts[0].lower().startswith('map_') or parts[0].lower() in ('bump','disp','decal')):
                # These selected companion files use plain map filenames. Any
                # options remain visible as an unresolved reference for review.
                texture = parts[1].strip().replace('\\','/')
                dependencies.append(str(Path(name).parent / texture))
                if not bound(candidate.parent / texture).is_file():
                    missing.append(str(Path(name).parent / texture))
    return {'format':'OBJ', 'lexical_counts':dict(counts), 'dependencies':dependencies,
            'text_view':decoding, 'material_text_views':material_decodings,
            'hash_bound_companions':sorted(set(bound_dependencies)),
            'undeclared_material_names':sorted(used_materials-defined_materials),
            'unresolved_dependencies':missing, 'note':'Lexical inventory and dependency check, not full OBJ conformance.'}

def inspect_packet(path):
    data = path.read_bytes()
    return {'format':'external UDP discovery fixture', 'bytes':len(data),
            'length_class':'legacy' if len(data)==140 else 'modern' if len(data)>=276 else 'other',
            'capture_provenance':'not independently established',
            'note':'No printer communication or proprietary SDK execution performed.'}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    manifest_bytes = (root/'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    tracked = {f['path'] for f in manifest['files']}
    if len(tracked) != len(manifest['files']):
        raise ValueError('Duplicate manifest file paths')
    checked = []
    for record in manifest['files']:
        path = safe_path(root, record['path'])
        data = path.read_bytes()
        actual_blob = hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if len(data)!=record['bytes'] or digest(data)!=record['sha256'] or actual_blob!=record['git_blob_sha1']:
            raise ValueError('Identity failure: '+record['path'])
        checked.append(record['path'])
    cases = []
    for case in manifest['cases']:
        if case['input'] not in tracked:
            raise ValueError('Case input is not hash-bound: ' + case['input'])
        path = safe_path(root, case['input'])
        category = case['category']
        if category == 'glb': observation=inspect_glb(path)
        elif category.startswith('3mf'): observation=inspect_3mf(path)
        elif category == 'obj': observation=obj_dependencies(path, root, tracked)
        elif category == 'discovery-packet': observation=inspect_packet(path)
        else: raise ValueError('Unknown category')
        cases.append({'id':case['id'],'category':category,'input':case['input'],
                      'classification':case['classification'],'observation':observation,
                      'orca_executed':False,'coverage_credit':False})
    report = {'schema_version':1,'status':'acquisition_verified',
              'manifest_sha256':digest(manifest_bytes),
              'downloaded_files_verified':len(checked),
              'downloaded_bytes':sum(f['bytes'] for f in manifest['files']),
              'reference_cases':len(cases),'categories':dict(collections.Counter(c['category'] for c in cases)),
              'all_source_bytes_match_pinned_git_blobs':True,
              'full_format_conformance_claimed':False,'orca_execution_coverage_added':False,
              'cases':cases}
    output = args.output or root/'validation.json'
    output.write_text(json.dumps(report,indent=2)+'\n')
    summary = {k:v for k,v in report.items() if k!='cases'}
    print(json.dumps(summary,indent=2))

if __name__ == '__main__':
    main()
