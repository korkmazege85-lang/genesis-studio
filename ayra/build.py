import sys,bpy,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from atelier import *
from mathutils import Vector
import face
out=HERE.parents[1]/'AYRA'
work=HERE.parents[2]/'work'/'ayra'
work.mkdir(parents=True,exist_ok=True)
out.mkdir(exist_ok=True)
mode=sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'preview'
def group(name):
    c=bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    bpy.context.view_layer.active_layer_collection=bpy.context.view_layer.layer_collection.children[c.name]
    return c
def aim(o,pt):
    o.rotation_euler=(Vector(pt)-o.location).to_track_quat('-Z','Y').to_euler()
def setup():
    global scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name='AYRA  /  Meridian'
    scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=.01
    scene.unit_settings.length_unit='CENTIMETERS'
    scene.render.engine='CYCLES'
    scene.cycles.max_bounces=3
    scene.cycles.diffuse_bounces=1
    scene.cycles.use_denoising=True
    scene.render.film_transparent=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.resolution_percentage=100
    scene.view_settings.view_transform='Khronos PBR Neutral'
    scene.render.use_persistent_data=True
    scene.render.image_settings.color_depth='8'
    world=scene.world=bpy.data.worlds.new('Dusk')
    world.use_nodes=True
    nodes=world.node_tree.nodes
    bg=nodes.get('Background');bg.inputs[0].default_value=(.54,.59,.87,1);bg.inputs[1].default_value=.36
    cam=nodes.new('ShaderNodeBackground');cam.inputs[0].default_value=(*rgb('263659'),1)
    lp=nodes.new('ShaderNodeLightPath')
    mix=nodes.new('ShaderNodeMixShader')
    for frm,to in [(lp.outputs[0],mix.inputs[0]),(bg.outputs[0],mix.inputs[1]),(cam.outputs[0],mix.inputs[2]),(mix.outputs[0],nodes.get('World Output').inputs[0])]:
        world.node_tree.links.new(frm,to)
    group('90    |    Studio')
    for j,(p,pow,size,col) in enumerate([((-98,-136,237),410000,100,(1,.81,.69)),((88,-87,154),135000,83,(.56,.67,1)),((54,63,217),580000,65,(.46,.72,1)),((-66,77,110),226000,66,(1,.42,.29)),((0,-105,58),76000,66,(.65,.87,1))]):
        bpy.ops.object.light_add(type='AREA',location=p)
        t=bpy.context.object
        t.data.energy=pow;t.data.shape='DISK';t.data.size=size;t.data.color=col
        aim(t,(0,0,132))
    bpy.ops.object.camera_add(location=(0,-380,156))
    scene.camera=bpy.context.object
    scene.camera.data.type='ORTHO'
    scene.camera.data.clip_end=2500
    scene.camera.name='Meridian • Portrait'
    palette()
def gpu():
    try:
        pref=bpy.context.preferences.addons['cycles'].preferences
        pref.compute_device_type='OPTIX';pref.refresh_devices()
        for dev in pref.devices:dev.use=dev.type=='OPTIX'
        if any(d.use for d in pref.devices):scene.cycles.device='GPU'
    except Exception:pass
def frame(ang,pitch,scale,z,x=0):
    a=ang*pi/180;p=pitch*pi/180
    c=scene.camera
    c.location=(x+sin(a)*cos(p)*380,-cos(a)*cos(p)*380,z+380*sin(p))
    aim(c,(x,0,z))
    c.data.ortho_scale=scale
def shot(name,ang=0,pitch=0,scale=32,z=157.5,x=0,w=620,h=620,n=5,where=work):
    frame(ang,pitch,scale,z,x)
    scene.render.filepath=str(where/(name+'.png'))
    scene.render.resolution_x=w;scene.render.resolution_y=h
    scene.cycles.samples=n
    bpy.ops.render.render(write_still=True)
def make():
    setup()
    group('01    |    Portrait')
    face.base()
    if mode=='gray':
        m=mat('Clay','ACADB6',0,0,.65)
        for ob in list(bpy.context.collection.objects):
            ob.data.materials.clear();ob.data.materials.append(m)
        return
    group('02    |    Eyes & expression')
    face.expression()
    if mode=='face':return
    import hair
    group('03    |    Indigo & sea glass')
    hair.build()
    if mode=='hair':
        import detail
        detail.headpiece()
        return
    import tunic,boots,plinth
    group('04    |    Meridian • tailoring')
    tunic.build(M)
    group('05    |    Boots')
    boots.build(M)
    group('06    |    Astrolabe')
    plinth.build(M)
    if (HERE/'detail.py').exists():
        import detail
        group('07    |    Insignia')
        detail.build()
    from mathutils import Matrix
    pivot=Vector((0,0,147))
    rot=Matrix.Rotation(.088,4,'Z')@Matrix.Rotation(-.057,4,'Y')
    bpy.context.view_layer.update()
    for c in scene.collection.children:
        if c.name[:2] in ('01','02','03','07'):
            for obj in c.objects:
                if obj.name.startswith(('Neck','Stock','Gorget','Necktie')):continue
                obj.matrix_world=Matrix.Translation(pivot)@rot@Matrix.Translation(-pivot)@obj.matrix_world
def main():
    make()
    gpu()
    if mode in ('gray','face'):
        for a in (0,40,90):shot(mode+str(a),a,w=484,h=484)
    elif mode=='hair':
        for a in (0,35,-70,175):shot('hair'+str(a),a,2,46,155,w=640,h=640)
    else:
        shot('body',0,1,203,87,w=675,h=1100)
        shot('angle',31,4,206,87,w=680,h=1050)
        shot('back',170,2,208,87,w=610,h=950)
        shot('bust',-16,1,60,146,w=740,h=800)
if __name__=='__main__':main()
