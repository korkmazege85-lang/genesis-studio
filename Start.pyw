from pathlib import Path
import traceback, sys, os
os.chdir(Path(__file__).resolve().parent)
sys.dont_write_bytecode=True
try:
    from studio import main
    main()
except Exception as e:
    Path('startup.log').write_text(traceback.format_exc(),encoding='utf8')
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,str(e)+'\n\nDetaylar için startup.log dosyasına bakın.', 'GENESIS', 16)
