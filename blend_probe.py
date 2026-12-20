"""Count authoring data in an original Blender scene, before static conversion."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

_FIELDS = ("armatures", "bones", "boundMeshes", "shapes", "actions", "frame")


def scan(path: Path) -> dict:
    """Return scene object counts, file-wide action count and saved frame without saving the file."""
    from core import blender_path, ensure

    src = Path(path).resolve()
    ensure(src.is_file() and src.suffix.lower() == ".blend", "Bir Blender dosyası seçin.")
    args = [blender_path(), "--background", "--factory-startup", "--disable-autoexec",
            "--offline-mode", "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
            "--", str(src)]
    with tempfile.TemporaryDirectory(prefix="genesis-scan-") as tmp:
        report = Path(tmp) / "probe.json"
        try:
            proc = subprocess.run(args, cwd=tmp, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                  timeout=120)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Blender sahne taraması süre sınırına ulaştı.") from exc
        ensure(proc.returncode == 0 and report.is_file(), "Blender kaynak sahnesi okunamadı.")
        result = json.loads(report.read_text(encoding="utf8"))
        ensure(all(type(result.get(k)) is int and (k == "frame" or result[k] >= 0) for k in _FIELDS),
               "Blender kaynak raporu geçersiz.")
        return result


def _original_scene(source):
    import bpy

    loaded = bpy.ops.wm.open_mainfile(filepath=source, load_ui=False, use_scripts=False)
    if "FINISHED" not in loaded:
        raise ValueError("Sahne açılamadı.")
    scene = bpy.context.scene
    rigs = bones = meshes = bound = shapes = 0
    # Count objects in the saved active scene, including hidden ones. An assigned
    # modifier documents the binding but does not prove usable weight painting.
    for obj in scene.objects:
        if obj.type == "ARMATURE":
            rigs += 1
            bones += len(obj.data.bones)
        elif obj.type == "MESH":
            meshes += 1
            if any(m.type == "ARMATURE" and m.object is not None for m in obj.modifiers):
                bound += 1
            if obj.data.shape_keys:
                shapes += max(0, len(obj.data.shape_keys.key_blocks) - 1)
    return dict(armatures=rigs, bones=bones, boundMeshes=bound, shapes=shapes,
                actions=len(bpy.data.actions), frame=scene.frame_current,
                meshes=meshes, scene=scene.name, blender=bpy.app.version_string)


if __name__ == "__main__":
    target = Path.cwd() / "probe.json"
    source, = sys.argv[sys.argv.index("--") + 1:]
    result = _original_scene(source)
    with target.open("x", encoding="utf8") as out:
        json.dump(result, out, ensure_ascii=False, allow_nan=False)
