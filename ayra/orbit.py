"""Emit an orbit of the saved static character using a moving orthographic camera."""
import sys,bpy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify
from verify import b

if __name__=='__main__':
    verify.check()
    folder=b.work/'turn'
    folder.mkdir(exist_ok=True)
    count=120
    b.scene.render.image_settings.compression=8
    for i in range(count):
        b.shot(f'f{i:03d}', -11+360*i/count, 3, 207, 87, -2, w=720, h=1080, n=6, where=folder)
