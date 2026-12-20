"""Run inside isolated Blender only. All coordinates crossing this boundary use world mm."""
import bpy
from mathutils.bvhtree import BVHTree
import numpy as np
import sys, json, hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import compare
job = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text('utf8'))
out = Path(job["out"])

def check(ok, why):
    if not ok:
        raise ValueError(why)

def read_scene():
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    check(scene.unit_settings.system == 'METRIC', "Metrik sahne gerekli.")
    factor = scene.unit_settings.scale_length * 1000
    deps = bpy.context.evaluated_depsgraph_get()
    parts = {}
    for ob in scene.objects:
        if ob.type != 'MESH':
            continue
        gid = ob.get('gid','')
        check(gid and gid not in parts, "Her mesh benzersiz bir GENESIS kimliği taşımalı.")
        check(not (ob.parent or ob.constraints or ob.modifiers or ob.data.shape_keys or ob.animation_data),
              "Bu sürüm yalnız bağımsız, sabit ve yalın mesh destekler.")
        ev = ob.evaluated_get(deps)
        m = ev.data
        world = np.asarray(ev.matrix_world, dtype=np.float64)
        check(np.allclose(world[:3,:3],np.eye(3),atol=1e-6),
              'Dönüş ve ölçek uygulanmış olmalı.')
        n=len(m.vertices)
        check(n>0 and len(m.polygons)>0, "Boş parça.")
        coords=np.empty(3*n,dtype=np.float32)
        m.vertices.foreach_get("co",coords)
        pts=(coords.reshape(n,3).astype(np.float64) @ world[:3,:3].T + world[:3,3]) * factor
        check(np.isfinite(pts).all(),"Geçersiz koordinat.")
        m.calc_loop_triangles()
        face=np.empty(len(m.loop_triangles)*3,dtype=np.int32)
        m.loop_triangles.foreach_get('vertices',face)
        topo=hashlib.sha256(face.tobytes()).hexdigest()
        meta=dict(id=gid,label=ob.get('label',ob.name),n=n,tris=len(face)//3,
                  min=pts.min(axis=0).tolist(),max=pts.max(axis=0).tolist(),
                  origin=(world[:3,3]*factor).tolist(),topology=topo,
                  positions=hashlib.sha256(pts.tobytes()).hexdigest())
        parts[gid]=(meta,pts,face.reshape(-1,3))
    check('lens' in parts and 'ring' in parts, 'Lens veya yatak kayıp.')
    return parts,factor

def export(parts,factor):
    # Local viewport payload, never included in agent messages.
    deps=bpy.context.evaluated_depsgraph_get()
    with (out/'mesh.bin').open('wb') as f:
        for ob in bpy.context.scene.objects:
            if ob.type!='MESH': continue
            meta,pts,face=parts[ob['gid']]
            meta['start']=f.tell()//24
            m=ob.evaluated_get(deps).data
            m.calc_loop_triangles()
            loops=np.empty(face.size,dtype=np.int32)
            m.loop_triangles.foreach_get('loops',loops)
            normals=np.empty(3*len(m.loops),dtype=np.float32)
            m.corner_normals.foreach_get("vector",normals)
            normals=normals.reshape(-1,3)[loops].reshape(-1,3,3)
            idx=np.empty(len(face),dtype=np.int32)
            m.loop_triangles.foreach_get("material_index",idx)
            meta["groups"]=[]
            for i in np.unique(idx):
                mat=m.materials[int(i)] if len(m.materials)>int(i) else None
                mask=idx==i
                buf=np.concatenate((pts[face[mask]],normals[mask]),axis=2).astype('<f4')
                f.write(buf.tobytes())
                meta['groups'].append(dict(count=len(buf)*3,
                    color=list(mat.diffuse_color[:3]) if mat else [.4]*3,
                    metal=mat.metallic if mat else .5, rough=mat.roughness if mat else .4,
                    glow=mat.get('glow',0) if mat else 0))
    def tree(g):
        _,p,t=parts[g]
        return BVHTree.FromPolygons(p.tolist(),t.tolist(),all_triangles=True)
    pairs=len(tree('lens').overlap(tree('ring')))
    height=parts['lens'][0]['max'][2]-parts['ring'][0]['max'][2]
    return dict(parts=sorted([p[0] for p in parts.values()],key=lambda p:-p['max'][2]),
        unit="mm",mm_per_bu=factor,up="Z",blender=bpy.app.version_string,
        neighbor=dict(a="lens",b="ring",height_mm=height,intersect_pairs=pairs))

def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)

def main():
    target=out/'scene.blend'
    mode=job['mode']
    if mode=='create':
        from scene import build
        build()
        bpy.context.scene.unit_settings.system='METRIC'
        bpy.context.scene.unit_settings.scale_length=1.0
        bpy.context.scene.unit_settings.length_unit='MILLIMETERS'
    elif mode=='move':
        load(job['source'])
        before,unit=read_scene()
        g=job['gid']
        obj=next(o for o in bpy.context.scene.objects if o.get('gid')==g)
        obj.location.z=(before[g][0]['origin'][2]+job['delta'])/unit
    if mode in ('create','move'):
        bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
    load(target)
    after,factor=read_scene()
    report=export(after,factor)
    if mode=='move':
        check(set(before)==set(after) and unit==factor,"Birim veya parça kimliği değişti.")
        errors={}
        for k in before:
            check(before[k][0]['topology']==after[k][0]['topology'], "Topoloji değişti.")
            # Report residuals per vertex against the requested rigid translation.
            r=compare(before[k][1],after[k][1],job['delta'] if k==g else 0.,0.001)
            check(r['passed'],f'Geri okuma toleransı aşıldı: {k}')
            errors[k]=r
        observed=np.mean(after[g][1]-before[g][1],axis=0)
        report['verification']=dict(gid=g,expected_mm=job['delta'],actual_mm=observed[2],
            tolerance_mm=.001,unchanged=len(errors)-1,
            other_max_mm=max(v['max_mm'] for k,v in errors.items() if k!=g),target=errors[g])
    (out/'scene.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf8')

try:
    main()
except Exception as exc:
    (out/'error.txt').write_text(str(exc),encoding='utf8')
    raise
