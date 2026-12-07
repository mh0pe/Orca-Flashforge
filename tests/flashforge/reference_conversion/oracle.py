"""Independent data oracles for retained public files, with explicit baseline limitations.

This reads OBJ/MTL text and GLB accessor bytes directly. It does not use an Orca
parser, tinygltf, or observed output to manufacture expected geometry.
"""
from __future__ import annotations
import math
from pathlib import Path
import re
import struct


def f32(x):
    return struct.unpack('<f', struct.pack('<f', float(x)))[0]


class Checks:
    def __init__(self):
        self.count = 0

    def equal(self, actual, expected, label):
        self.count += 1
        if actual != expected:
            raise AssertionError(f'{label}: actual {str(actual)[:240]} != expected {str(expected)[:240]}')

    def near(self, actual, expected, label):
        self.equal(len(actual), len(expected), label + ' length')
        for i, (a, b) in enumerate(zip(actual, expected)):
            self.count += 1
            if not math.isfinite(a) or not math.isclose(a, b, rel_tol=3e-5, abs_tol=2e-6):
                raise AssertionError(f'{label}[{i}]: {a} != {b}')


def physical_records(path):
    # Characterization: original file and stream entry points ignore an unterminated tail.
    raw = Path(path).read_bytes()
    return re.split(r'[\r\n]', raw.decode('latin-1'))[:-1]


def obj_expected(path):
    result = {'coordinates': [], 'textureCoordinates': [], 'normals': [], 'parameters': [],
              'vertices': [], 'mtllibs': [], 'usemtl_names': [], 'has_vertex_color': False}
    face_sizes = []
    for line in physical_records(path):
        words = line.split()
        if not words or words[0].startswith('#'):
            continue
        kind, args = words[0], words[1:]
        if kind in ('v', 'vt', 'vn', 'vp'):
            try:
                values = [f32(x) for x in args]
            except ValueError:
                # number_formats has six deliberately malformed exponents; parser ignores them.
                continue
            if kind == 'v':
                assert len(values) in (3, 6, 7), (path, line)
                rgba = values[3:] + ([1.0] if len(values) == 6 else []) if len(values) > 3 else [0.0]*4
                result['coordinates'] += values[:3] + rgba
                result['has_vertex_color'] |= len(values) > 3
            elif kind == 'vt':
                # Baseline accepts only two components; all four three-component rows in
                # multiple_spaces are rejected by the line parser and then ignored by file I/O.
                if len(values) == 2:
                    result['textureCoordinates'] += values
            elif kind == 'vn':
                assert len(values) == 3
                result['normals'] += values
            else:
                result['parameters'] += values + [0.0]*(3-len(values))
        elif kind == 'f':
            sizes = (len(result['coordinates'])//7, len(result['textureCoordinates'])//2, len(result['normals'])//3)
            for word in args:
                parts = word.split('/')
                ids = [int(v) if v else 0 for v in parts] + [0]*(3-len(parts))
                # These references contain no negative UV indices, whose baseline stride is defective.
                assert ids[1] >= 0, 'unreviewed negative UV reference'
                result['vertices'].append([x-1 if x>=0 else sizes[k]+x for k,x in enumerate(ids)])
            result['vertices'].append([-1,-1,-1]);face_sizes.append(len(args))
        elif kind in ('mtllib', 'usemtl'):
            value = line.lstrip()[len(kind):].lstrip(' \t')
            result['mtllibs' if kind == 'mtllib' else 'usemtl_names'].append(value)
    result['face_sizes'] = face_sizes
    return result


def mtl_expected(path):
    data = {}; current = None
    for line in physical_records(path):
        words = line.split()
        if not words or words[0].startswith('#'):
            continue
        kind = words[0]
        value = line.lstrip()[len(kind):].lstrip(' \t')
        if kind == 'newmtl':
            current = value
            data[current] = dict(Ns=0.0,Ni=0.0,d=0.0,illum=0.0,Tr=1.0,
                                 Tf=[0.0]*3,Ka=[0.0]*3,Kd=[0.0]*3,Ks=[0.0]*3,Ke=[0.0]*3,map_Kd='')
        elif current is not None and kind == 'map_Kd':
            data[current][kind] = value
        elif current is not None and kind in ('Ns','Ni','d','illum','Tr'):
            data[current][kind] = f32(words[1])
        elif current is not None and kind in ('Tf','Ka','Kd','Ks','Ke'):
            # The baseline ignores scalar color records such as empty_mat's Ks 0.
            # It requires three values, so that material keeps its zero default.
            if len(words) >= 4:
                data[current][kind] = [f32(v) for v in words[1:4]]
    return data


def image_dimensions(data):
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack_from('>II', data, 16)
    assert data[:2] == b'\xff\xd8', 'reference image must be PNG/JPEG'
    i=2
    while i < len(data):
        if data[i] != 255:
            i+=1;continue
        while data[i] == 255: i+=1
        marker=data[i];i+=1
        if marker in (0xd8,0xd9,0x01) or 0xd0 <= marker <= 0xd7: continue
        size=struct.unpack_from('>H',data,i)[0]
        if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
            height,width=struct.unpack_from('>HH',data,i+3);return width,height
        i+=size
    raise AssertionError('missing JPEG dimensions')


def verify_obj(path, actual, checks, *, portable=False):
    expected=obj_expected(path)
    checks.equal(actual['file_ok'],True,'OBJ file parser')
    checks.equal(actual['stream_ok'],True,'OBJ stream parser')
    for view in ('file','stream','loader_parsed'):
        for key in ('coordinates','textureCoordinates','normals','parameters'):
            checks.near(actual[view][key],expected[key],view+'.'+key)
        for key in ('vertices','mtllibs','has_vertex_color'):
            checks.equal(actual[view][key],expected[key],view+'.'+key)
        checks.equal([m['name'] for m in actual[view]['usemtls']],expected['usemtl_names'],view+'.material names')
    accepted = Path(path).name == 'spider.obj' and portable
    checks.equal(actual['loader_ok'],accepted,'OBJ loader compatibility')
    if not accepted:
        reason='missing accepted two-component texture coordinates'
        if Path(path).name=='spider.obj':
            reason='unterminated final MTL texture record' if 'derived' in Path(path).parts else 'backslash texture paths on Linux'
        return {'accepted':False,'limitation':reason}
    checks.equal(set(expected['face_sizes']),{3},'source consists of triangles')
    n=len(expected['face_sizes'])
    checks.equal(actual['layout'],dict(vertexCnt=len(expected['coordinates'])//7,
        texCoordCnt=len(expected['textureCoordinates'])//2,triangleCnt=n,materialCnt=len(expected['usemtl_names']),
        vertexStride=28,texCoordStride=8,vertexIndexStride=12,texCoordIndexStride=12,faceIndexStride=48),'OBJ view layout')
    face_vertices=[v for v in expected['vertices'] if v!=[-1,-1,-1]]
    checks.equal(actual['vertexIndices'],[v[0] for v in face_vertices],'OBJ triangle position references')
    checks.equal(actual['texCoordIndices'],[v[1] for v in face_vertices],'OBJ triangle UV references')
    mtls={}
    for filename in expected['mtllibs']:mtls.update(mtl_expected(Path(path).parent/filename))
    texture_names=[]
    for name in expected['usemtl_names']:
        image=mtls[name]['map_Kd']
        if image not in texture_names:texture_names.append(image)
    checks.equal(len(actual['textures']),len(texture_names),'OBJ shared texture count')
    for texture,name in zip(actual['textures'],texture_names):
        width,height=image_dimensions((Path(path).parent/name).read_bytes())
        for key,value in dict(width=width,height=height,channels=3,bytePerLine=width*3,wraps=[1,1],flipY=True).items():
            checks.equal(texture[key],value,'OBJ texture '+key)
    checks.equal(actual['materials'][-1][0],n,'OBJ final material range')
    checks.equal([m[1] for m in actual['materials']],[texture_names.index(mtls[name]['map_Kd']) for name in expected['usemtl_names']],'OBJ shared texture mapping')
    return {'accepted':True,'triangles':n,'vertices':len(expected['coordinates'])//7}


def glb_contents(path):
    import json
    raw=Path(path).read_bytes()
    magic,version,size=struct.unpack_from('<III',raw)
    assert (magic,version,size)==(0x46546c67,2,len(raw))
    offset=12;document=None;binary=None
    while offset<len(raw):
        length,kind=struct.unpack_from('<II',raw,offset);offset+=8
        chunk=raw[offset:offset+length];offset+=length
        if kind==0x4e4f534a:document=json.loads(chunk)
        elif kind==0x004e4942:binary=chunk
    assert document is not None and binary is not None
    return document,binary


def identity():return [[float(i==j) for j in range(4)] for i in range(4)]
def multiply(a,b):return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def node_matrix(node):
    if 'matrix' in node:return [[node['matrix'][j*4+i] for j in range(4)] for i in range(4)]
    t=identity()
    for i,v in enumerate(node.get('translation',[0,0,0])):t[i][3]=v
    x,y,z,w=node.get('rotation',[0,0,0,1]);norm=math.sqrt(x*x+y*y+z*z+w*w)
    x,y,z,w=(v/norm for v in (x,y,z,w))
    r=[[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),0],
       [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),0],
       [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),0],[0,0,0,1]]
    s=identity()
    for i,v in enumerate(node.get('scale',[1,1,1])):s[i][i]=v
    return multiply(multiply(t,r),s)


def glb_expected(path):
    doc,binary=glb_contents(path)
    def accessor(index):
        a=doc['accessors'][index];view=doc['bufferViews'][a['bufferView']]
        n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
        fmt={5121:'B',5123:'H',5125:'I',5126:'f'}[a['componentType']]
        size=struct.calcsize('<'+fmt*n);stride=view.get('byteStride',size)
        start=view.get('byteOffset',0)+a.get('byteOffset',0)
        return [struct.unpack_from('<'+fmt*n,binary,start+i*stride) for i in range(a['count'])]
    primitives=[]
    def visit(index,parent):
        node=doc['nodes'][index];matrix=multiply(parent,node_matrix(node))
        if 'mesh' in node:
            primitives.extend((primitive,matrix) for primitive in doc['meshes'][node['mesh']]['primitives'])
        for child in node.get('children',[]):visit(child,matrix)
    for index in doc['scenes'][doc.get('scene',0)]['nodes']:visit(index,identity())
    result=dict(accepted=True,positions=[],uvs=[],triangle_positions=[],triangle_uvs=[],textures=[],materials=[],triangle_count=0)
    image_ids=[]
    for primitive,matrix in primitives:
        material=doc.get('materials',[])[primitive['material']] if 'material' in primitive else {}
        texture=material.get('pbrMetallicRoughness',{}).get('baseColorTexture',{}).get('index')
        if texture is None:
            result['accepted']=False;result['limitation']='primitive has no base-color texture';break
        image_id=doc['textures'][texture]['source']
        if image_id not in image_ids:
            image_ids.append(image_id);image=doc['images'][image_id];view=doc['bufferViews'][image['bufferView']]
            start=view.get('byteOffset',0);width,height=image_dimensions(binary[start:start+view['byteLength']])
            result['textures'].append(dict(width=width,height=height,channels=4,bytePerLine=width*4,wraps=[0,0],flipY=False))
        attributes=primitive['attributes'];positions=accessor(attributes['POSITION']);uv=accessor(attributes['TEXCOORD_0'])
        assert primitive.get('mode',4)==4,'unreviewed primitive mode'
        indices=[v[0] for v in accessor(primitive['indices'])]
        assert len(indices)%3==0 and len(positions)==len(uv)
        transformed=[tuple(sum(matrix[i][j]*(*p,1.0)[j] for j in range(4)) for i in range(3)) for p in positions]
        result['positions'].extend(transformed);result['uvs'].extend(uv)
        result['triangle_positions'].extend(transformed[i] for i in indices)
        result['triangle_uvs'].extend(uv[i] for i in indices)
        result['triangle_count']+=len(indices)//3
        image_index=image_ids.index(image_id)
        if result['materials'] and result['materials'][-1][1]==image_index:
            result['materials'][-1][0]=result['triangle_count']
        else:result['materials'].append([result['triangle_count'],image_index])
    return result


def verify_glb(path,actual,checks):
    expected=glb_expected(path)
    checks.equal(actual['loader_ok'],expected['accepted'],'GLB material compatibility')
    if not expected['accepted']:
        checks.equal(actual['vertices'],[],'rejected GLB has no finalized vertices')
        checks.equal(actual['vertexIndices'],[],'rejected GLB has no finalized triangle references')
        return {'accepted':False,'limitation':expected['limitation']}
    n=expected['triangle_count'];vertex_count=len(actual['vertices'])//3
    unique={tuple(round(v,6) for v in p) for p in expected['positions']}
    checks.equal(vertex_count,len(unique),'GLB unique transformed positions')
    checks.equal(actual['layout'],dict(vertexCnt=vertex_count,texCoordCnt=len(expected['uvs']),triangleCnt=n,
        materialCnt=len(expected['materials']),vertexStride=12,texCoordStride=8,vertexIndexStride=4,
        texCoordIndexStride=4,faceIndexStride=12),'GLB view layout')
    checks.equal(len(actual['vertexIndices']),n*3,'GLB triangle reference count')
    checks.equal(len(actual['texCoordIndices']),n*3,'GLB UV reference count')
    checks.near(actual['texCoords'],[v for p in expected['uvs'] for v in p],'GLB accessor UV values')
    for corner,index in enumerate(actual['vertexIndices']):
        checks.equal(0<=index<vertex_count,True,'GLB position index bounds')
        checks.near(actual['vertices'][index*3:index*3+3],expected['triangle_positions'][corner],'GLB transformed triangle corner')
    for corner,index in enumerate(actual['texCoordIndices']):
        checks.equal(0<=index<len(expected['uvs']),True,'GLB UV index bounds')
        checks.near(actual['texCoords'][index*2:index*2+2],expected['triangle_uvs'][corner],'GLB triangle UV corner')
    checks.equal(actual['materials'],expected['materials'],'GLB material spans and image sharing')
    checks.equal(len(actual['textures']),len(expected['textures']),'GLB texture count')
    for actual_image,expected_image in zip(actual['textures'],expected['textures']):
        for key,value in expected_image.items():checks.equal(actual_image[key],value,'GLB image '+key)
    return {'accepted':True,'triangles':n,'vertices':vertex_count,'limitation':'baseline leaves valid-sampler wraps at zero; uses TEXCOORD_0'}


def verify(kind,path,actual,*,portable=False):
    checks=Checks()
    if kind=='obj':observation=verify_obj(path,actual,checks,portable=portable)
    elif kind=='glb':observation=verify_glb(path,actual,checks)
    elif kind=='mtl':
        checks.equal(actual['ok'],True,'MTL parser result')
        checks.equal(actual['materials'],mtl_expected(path),'MTL fields from original text')
        observation={'material_count':len(actual['materials'])}
    elif kind=='boundaries':
        reference=obj_expected(path)
        checks.equal(actual['valid'],True,'trailing triangle validator')
        checks.equal(actual['triangle_count'],1,'trailing triangle count')
        checks.equal(actual['max_polygon'],3,'trailing triangle polygon size')
        checks.equal(actual['vertexIndices'],[v[0] for v in reference['vertices'][:3]],'trailing triangle positions')
        checks.equal(actual['texCoordIndices'],[v[1] for v in reference['vertices'][:3]],'trailing triangle UVs')
        for fault in actual['allocation_faults']:
            for key in ('injected','caught'):checks.equal(fault[key],True,'reservation fault '+key)
            for key in ('vertex_size','uv_size'):checks.equal(fault[key],0,'reservation failure atomic size '+key)
        for key in ('mtl_ok','material_range_valid','reconstructed'):checks.equal(actual[key],True,'open material range '+key)
        checks.equal(actual['materials'][-1][0],len(reference['face_sizes']),'open final material range end')
        observation={'derived_boundaries':2,'allocation_failures':2}
    elif kind=='glb_faults':
        checks.equal(glb_expected(path)['accepted'],True,'allocation sweep source has supported geometry')
        count=actual['allocation_count']
        checks.equal(count>0,True,'allocation census is nonempty')
        checks.equal(count<=256,True,'allocation census is within reviewed bound')
        checks.equal(actual['scope'],'original post-parse addNode and postProcess','allocation scope')
        checks.equal(actual['public_import_restored'],True,'public import restored after sweep')
        expected=list(range(count))
        checks.equal([f['ordinal'] for f in actual['faults']],expected,'complete registered allocation sweep')
        for fault in actual['faults']:
            checks.equal(fault['injected'],True,'allocation failure was injected')
            checks.equal(fault['returned_true'],False,'failed import does not claim success')
            checks.equal(fault['restored_exactly'],True,'fresh import restores complete reference output')
        observation={'allocation_count':count,'allocation_failures':len(expected),
            'propagated_bad_alloc':sum(f['bad_alloc'] for f in actual['faults']),
            'false_returns':sum(not f['bad_alloc'] for f in actual['faults'])}
    else:raise ValueError(kind)
    return {'assertions':checks.count,**observation}
