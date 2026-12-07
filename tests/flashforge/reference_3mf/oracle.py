#!/usr/bin/env python3
"""Independent XML/ZIP observations for unchanged public 3MF reference inputs.

This code does not call, translate, or reproduce the native importer. It counts
declared triangles through the standard object/component/build graph and records
source settings for comparisons with native output.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import posixpath
import xml.etree.ElementTree as ET
import zipfile

IDENTITY = [[1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]

def local(tag):
    return tag.rsplit('}', 1)[-1]

def transform(text):
    if not text:
        return IDENTITY
    values = [float(v) for v in text.split()]
    if len(values) != 12 or not all(math.isfinite(v) for v in values):
        raise ValueError('Invalid source affine transform')
    return [[values[0], values[3], values[6], values[9]],
            [values[1], values[4], values[7], values[10]],
            [values[2], values[5], values[8], values[11]],
            [0., 0., 0., 1.]]

def multiply(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

def apply(matrix, point):
    p = [*point, 1.]
    return [sum(matrix[i][k] * p[k] for k in range(4)) for i in range(3)]

def source_reference(path):
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        relationships = ET.fromstring(archive.read('_rels/.rels'))
        root_targets = [r.get('Target') for r in relationships if r.get('Type', '').endswith('/3dmodel')]
        if len(root_targets) != 1:
            raise ValueError('Expected one model relationship')
        start = root_targets[0].lstrip('/')
        if start not in names:
            return {'package_root_exists':False, 'missing_root_target':root_targets[0],
                    'native_bbs_expected_return':False}
        models = {n:ET.fromstring(archive.read(n)) for n in sorted(names) if n.lower().endswith('.model')}
        objects = {}
        for name, root in models.items():
            resources = next(e for e in root if local(e.tag) == 'resources')
            for obj in resources:
                if local(obj.tag) == 'object':
                    objects[(name, obj.get('id'))] = obj
        minimum, maximum = [math.inf]*3, [-math.inf]*3
        facets, leaves = 0, 0
        def walk(part, object_id, matrix, stack):
            nonlocal facets, leaves
            key = (part, object_id)
            if key in stack:
                raise ValueError('Component cycle')
            obj = objects[key]
            mesh = next((x for x in obj if local(x.tag) == 'mesh'), None)
            if mesh is not None:
                vertices = next(x for x in mesh if local(x.tag) == 'vertices')
                triangles = next(x for x in mesh if local(x.tag) == 'triangles')
                facets += len(triangles)
                leaves += 1
                for v in vertices:
                    p = apply(matrix, [float(v.get(k)) for k in ('x','y','z')])
                    for axis in range(3):
                        minimum[axis] = min(minimum[axis], p[axis])
                        maximum[axis] = max(maximum[axis], p[axis])
            components = next((x for x in obj if local(x.tag) == 'components'), None)
            if components is not None:
                for component in components:
                    target = next((v for k,v in component.attrib.items() if local(k)=='path'), part)
                    target = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(posixpath.dirname(part), target)) if target != part else part
                    walk(target, component.get('objectid'), multiply(matrix, transform(component.get('transform'))), stack|{key})
        root = models[start]
        unit = root.get('unit', 'millimeter')
        if unit != 'millimeter':
            raise ValueError('This bounded corpus oracle expects explicit millimeter inputs')
        build = next(e for e in root if local(e.tag) == 'build')
        for item in build:
            walk(start, item.get('objectid'), transform(item.get('transform')), set())
        settings = {}
        if 'Metadata/project_settings.config' in names:
            settings = json.loads(archive.read('Metadata/project_settings.config'))
        plates = None
        if 'Metadata/model_settings.config' in names:
            setting_root = ET.fromstring(archive.read('Metadata/model_settings.config'))
            plates = sum(1 for e in setting_root.iter() if local(e.tag)=='plate')
        return {'package_root_exists':True, 'native_bbs_expected_return':True,
                'model_parts':len(models),'build_items':len(build),'instance_triangles':facets,
                'leaf_mesh_instances':leaves,'bbox_min':minimum,'bbox_max':maximum,
                'plate_count':plates,
                'selected_project_settings':{k:settings[k] for k in ['filament_colour','filament_type','printer_model','printer_variant'] if k in settings}}

def build(corpus):
    manifest_bytes = (corpus/'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    hashed = {r['path']:r for r in manifest['files']}
    results = []
    for case in manifest['cases']:
        if not case['category'].startswith('3mf'):
            continue
        path = corpus/case['input']
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != hashed[case['input']]['sha256']:
            raise ValueError('Source changed: '+case['input'])
        results.append({'id':case['id'].replace('/','__'),'input':case['input'],
                        'category':case['category'],'sha256':actual,
                        'expected':source_reference(path)})
    return {'schema_version':1,'corpus_manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest(),
            'method':'Independent ZIP/XML build-graph geometry and literal settings observations',
            'cases':results}

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--corpus',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();report=build(a.corpus);a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'cases':len(report['cases']),'output':str(a.output)}))
