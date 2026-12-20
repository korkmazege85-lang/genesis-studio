"""Create an independent preview or working copy with a disposable Blender process."""
from pathlib import Path
import json
import os
import struct
import subprocess
import tempfile

from core import blender_path, ensure

_HELPER = Path(__file__).with_name("character_adapter.py").resolve()


def _embedded(path):
    """Only allow GLB 2 files that cannot instruct the importer to fetch a URI."""
    with path.open("rb") as f:
        header = f.read(20)
        ensure(len(header) == 20, "Eksik GLB başlığı.")
        magic, version, size, length, tag = struct.unpack("<4sIII4s", header)
        ensure(magic == b"glTF" and version == 2 and size == path.stat().st_size and
               tag == b"JSON" and 0 < length <= min(64*1024*1024, size-20), "Geçersiz GLB 2 dosyası.")
        try:
            doc = json.loads(f.read(length))
            ensure(doc.get("meshes"), "GLB dosyasında mesh yok.")
            for group in ("buffers", "images"):
                for item in doc.get(group, ()):
                    ensure("uri" not in item, "Harici kaynaklar desteklenmiyor. Görselleri GLB içine paketleyin.")
        except (json.JSONDecodeError, AttributeError, TypeError, UnicodeError) as exc:
            raise ValueError("Geçersiz GLB veri yapısı.") from exc
    return doc


def _bridge(mode, src, dst):
    src = Path(src).resolve(strict=True)
    dst = Path(dst).absolute()
    suffix = (".blend", ".glb") if mode == "preview" else (".glb", ".blend")
    ensure(src.is_file() and (src.suffix.lower(), dst.suffix.lower()) == suffix,
           "Beklenen kaynak ve hedef uzantıları " + " → ".join(suffix))
    ensure(not os.path.lexists(dst), "Hedef zaten var. Yeni bir dosya adı kullanın.")
    if mode == "copy":
        _embedded(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".character-", dir=dst.parent) as temp:
        root = Path(temp)
        output = root / ("result" + suffix[1])
        report = root / "report.json"
        args = [blender_path(), "--background", "--factory-startup", "--disable-autoexec",
                "--offline-mode", "--python-exit-code", "1", "--python", str(_HELPER),
                "--", mode, str(src), str(output), str(report)]
        with (root/"blender.log").open("wb") as log:
            try:
                result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT,
                                        cwd=root, timeout=240,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except subprocess.TimeoutExpired as exc:
                raise ValueError("Karakter aktarımı 240 saniyede tamamlanamadı.") from exc
        if result.returncode or not output.is_file() or not report.is_file():
            tail = (root / "blender.log").read_text("utf8", errors="replace")[-520:]
            raise ValueError("Blender karakter aktarımı tamamlanamadı. " + tail)
        data = json.loads(report.read_text("utf8"))
        if mode == "preview":
            gltf = _embedded(output)
            data.update(meshes=len(gltf["meshes"]), materials=len(gltf.get("materials", [])),
                        primitives=sum(len(m["primitives"]) for m in gltf["meshes"]))
        data.update(mode=mode, bytes=output.stat().st_size)
        # Publish only the verified, closed result. Neither concurrent jobs nor a symlink
        # appearing between preflight and completion can cause a clobber.
        try:
            if os.name == "nt":
                os.rename(output, dst)
            else:
                os.link(output, dst)
        except FileExistsError as exc:
            raise ValueError("Aynı hedef başka bir işlem tarafından oluşturuldu.") from exc
    return data


def convert(src: Path, dst: Path) -> dict:
    """Visible current-frame geometry in metres, +Y up. The source blend remains intact."""
    return _bridge("preview", src, dst)


def make_copy(src: Path, dst: Path) -> dict:
    """Create a distinct packed Blender file from a self-contained GLB."""
    return _bridge("copy", src, dst)
