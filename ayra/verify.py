"""Reopen the saved project without rebuilding; render camera checks and audit resources."""
import sys,bpy,math,json
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build as b
def check():
    sc=bpy.context.scene
    b.scene=sc;b.gpu()
    sc.render.use_persistent_data=True
    records=[]
    for c in sc.collection.children:
        meshes=[x for x in c.objects if x.type=='MESH']
        curves=[x for x in c.objects if x.type=='CURVE']
        verts=sum(len(x.data.vertices) for x in meshes)
        tris=sum(sum(len(p.vertices)-2 for p in x.data.polygons) for x in meshes)
        missing=[x.name for x in (*meshes,*curves) if not x.data.materials]
        bad=[x.name for x in meshes if not all(math.isfinite(v) for p in x.data.vertices for v in p.co)]
        if meshes or curves:records.append(dict(group=c.name,meshes=len(meshes),curves=len(curves),vertices=verts,baseTriangles=tris,missingMaterials=missing,nonFinite=bad))
    missing_textures=[img.name for img in bpy.data.images if img.source=='FILE' and img.filepath and not img.packed_file]
    result=dict(scene=sc.name,blender=bpy.app.version_string,camera=sc.camera.name,
       groups=records,unpackedImages=missing_textures,externalLibraries=len(bpy.data.libraries))
    print('REPORT',json.dumps(result,ensure_ascii=False))
    (b.work/'report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    assert len(records)>=6 and not missing_textures and not any(r['nonFinite'] or r['missingMaterials'] for r in records)
if __name__=='__main__':
    check()
    if 'audit' not in sys.argv and 'beauty' not in sys.argv:
        (b.out/'Views').mkdir(exist_ok=True)
        for a in range(0,360,45):
            b.shot('A%03d'%a,a,1.2,205,87,0,w=560,h=840,n=7,where=b.out/'Views')
        b.shot('A_top',0,89.99,121,86,-3,w=780,h=780,n=7,where=b.out/'Views')
    if 'audit' not in sys.argv and 'views' not in sys.argv:
        b.shot('Ayra',-11,3,206,87,-4,w=1540,h=2320,n=36,where=b.out)
        b.shot('Portrait',-15,1,76,146,-5,w=1500,h=1600,n=36,where=b.out)
