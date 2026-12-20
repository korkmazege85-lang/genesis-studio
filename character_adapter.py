"""Blender-only adapter. Run with factory settings, autoexec disabled and offline."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix


def preview(source, target):
    bpy.ops.wm.open_mainfile(filepath=source, load_ui=False, use_scripts=False)
    context = bpy.context
    context.view_layer.update()
    scene = context.scene
    scale = scene.unit_settings.scale_length if scene.unit_settings.system != "NONE" else 1.
    deps = context.evaluated_depsgraph_get()
    groups = defaultdict(list)
    objects = curves = triangles = 0
    # Bake evaluated geometry in a snapshot. Use original collection and material
    # boundaries, including Blender's per-object material overrides.
    for inst in deps.object_instances:
        item = inst.object
        if not inst.show_self or item.type not in ("MESH", "CURVE", "FONT", "SURFACE", "META"):
            continue
        if not inst.is_instance and not item.original.visible_get():
            continue
        # Blender 5 also reports each bevelled curve's evaluated mesh as a
        # synthetic instance of that curve. new_from_object already included it.
        if (inst.is_instance and item.type == "MESH" and
                item.original.type in ("CURVE", "FONT", "SURFACE") and
                inst.parent and inst.parent.original == item.original):
            continue
        mesh = bpy.data.meshes.new_from_object(item, depsgraph=deps, preserve_all_data_layers=True)
        if not mesh or not len(mesh.polygons):
            continue
        xform = Matrix.Scale(scale, 4) @ inst.matrix_world
        mesh.transform(xform)
        if xform.to_3x3().determinant() < 0:
            mesh.flip_normals()
        for i, slot in enumerate(item.material_slots):
            if i < len(mesh.materials) and slot.link == 'OBJECT':
                mesh.materials[i] = slot.material.original if slot.material else None
        home = item.original.users_collection
        group = home[0].name if home else scene.name
        # Keep vertex paint on its own meshes when other surfaces share materials.
        paint = tuple((a.name, a.domain, a.data_type) for a in mesh.color_attributes)
        groups[group, paint].append((item.name, mesh))
        objects += 1
        curves += int(item.type == "CURVE")
        triangles += len(mesh.loops) - 2 * len(mesh.polygons)
    if not triangles:
        raise ValueError("Görünür yüzey bulunamadı.")
    snapshot = bpy.data.scenes.new("GENESIS Snapshot")
    context.window.scene = snapshot
    for (group, paint), entries in groups.items():
        join = len(entries) > 24
        made = []
        for name, mesh in entries:
            label = group if join else name
            obj = bpy.data.objects.new(label, mesh)
            if not join:
                mesh.name = obj.name
            snapshot.collection.objects.link(obj)
            made.append(obj)
        if join:
            context.view_layer.update()
            active = made[0]
            with context.temp_override(object=active, active_object=active,
                                       selected_objects=made, selected_editable_objects=made):
                if 'FINISHED' not in bpy.ops.object.join():
                    raise ValueError("Yüzeyler birleştirilemedi.")
            active.data.name = active.name
    for mat in bpy.data.materials:
        if not mat.library:
            mat.use_backface_culling = False
            # glTF vertex colors modulate the base color but not emissiveFactor.
            # Avoid the exporter substituting constant white for painted emission.
            if mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.type != "BSDF_PRINCIPLED":
                        continue
                    emission = node.inputs.get("Emission Color")
                    if emission and any(link.from_node.type in ("ATTRIBUTE", "VERTEX_COLOR")
                                        for link in emission.links):
                        node.inputs["Emission Strength"].default_value = 0
    context.view_layer.update()
    result = bpy.ops.export_scene.gltf(
        filepath=target, export_format='GLB', use_active_scene=True, export_yup=True,
        export_animations=False, export_skins=False, export_morph=False,
        export_cameras=False, export_lights=False, export_materials='EXPORT',
        export_vertex_color='MATERIAL', export_normals=True, export_texcoords=True)
    if 'FINISHED' not in result:
        raise ValueError("GLB önizlemesi oluşturulamadı.")
    return dict(objects=objects, curves=curves, frame=scene.frame_current, triangles=triangles,
                groups=len(groups), scale=scale, static=True)


def copy_to_blend(source, target):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    ctx.scene.unit_settings.system = 'METRIC'
    ctx.scene.unit_settings.scale_length = 1
    result = bpy.ops.import_scene.gltf(filepath=source, import_pack_images=True,
                                       import_shading='NORMALS', merge_vertices=False)
    if 'FINISHED' not in result or not bpy.data.meshes:
        raise ValueError("GLB içe aktarılamadı.")
    ctx.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    if ctx.screen:
        for area in ctx.screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.shading.type = 'MATERIAL'
                area.spaces.active.overlay.show_overlays = False
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                if region:
                    with ctx.temp_override(area=area, region=region):
                        bpy.ops.view3d.view_all(center=False)
    ctx.preferences.filepaths.save_version = 0
    if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=target, compress=True):
        raise ValueError("Blender kopyası kaydedilemedi.")
    return dict(objects=len(bpy.data.objects), meshes=len(bpy.data.meshes),
                armatures=len(bpy.data.armatures), actions=len(bpy.data.actions),
                materials=len(bpy.data.materials))


if __name__ == "__main__":
    mode, source, target, report = sys.argv[sys.argv.index('--') + 1:]
    data = {"preview": preview, "copy": copy_to_blend}[mode](source, target)
    data["blender"] = bpy.app.version_string
    Path(report).write_text(json.dumps(data), encoding="utf8")
