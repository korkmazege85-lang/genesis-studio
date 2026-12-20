import sys,bpy
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build as b

b.make()
sc=b.scene
sc.cycles.samples=40
sc.cycles.use_denoising=True
sc.render.resolution_x=1420
sc.render.resolution_y=2080
b.frame(-11,3,206,87,-4)
sc.camera.data.passepartout_alpha=1
sc.render.filepath='//Ayra.png'
sc.render.use_persistent_data=False
bpy.ops.object.select_all(action='DESELECT')
if bpy.context.screen:
    for a in bpy.context.screen.areas:
        if a.type!='VIEW_3D': continue
        v=a.spaces.active
        v.clip_start=.02;v.clip_end=2400
        v.region_3d.view_location=(-3,0,88)
        v.region_3d.view_distance=278
        v.region_3d.view_rotation=Vector((.16,1,-.05)).to_track_quat('-Z','Y')
        v.region_3d.view_perspective='CAMERA'
        v.region_3d.view_camera_zoom=3
        v.overlay.show_overlays=False
        v.shading.type='MATERIAL'
        v.shading.use_scene_lights=True
        v.shading.use_scene_world=True
for o in sc.objects:
    if o.type in ['CURVE','MESH']:o['genesis_part']=o.users_collection[0].name
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(b.out/'Ayra.blend'),compress=True)
