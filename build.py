"""Build a Windows GUI executable with a self-contained CPython + Tk payload."""
from pathlib import Path
import os
import subprocess
import sys
import zipfile

root=Path(__file__).resolve().parent
os.chdir(root)
python=Path(sys.base_prefix)
csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
with zipfile.ZipFile('.payload.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
    for file in ('app.py','organize.py','explorer.py','lab.py','connect.py','EchemLab.ico','logo48.png'):
        z.write(file)
    for pattern in ('pythonw.exe','python*.dll','vcruntime*.dll','LICENSE.txt',
                    'DLLs/*','Lib/**/*.py','tcl/tcl8*/**/*','tcl/tk8*/**/*'):
        for file in python.glob(pattern):
            relative=file.relative_to(python)
            if not file.is_file() or set(relative.parts)&{'site-packages','test','tests','idlelib','__pycache__'}:
                continue
            if file.name.startswith('_test') or file.suffix in ('.pdb','.lib'):
                continue
            z.write(file,relative)
subprocess.run([str(csc),'/nologo','/target:winexe','/platform:x64','/win32icon:EchemLab.ico',
                '/resource:.payload.zip,payload','/reference:System.Windows.Forms.dll',
                '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll',
                '/out:EchemLab.exe','Launcher.cs'],check=True)
Path('.payload.zip').unlink()
print('EXE bytes:',Path('EchemLab.exe').stat().st_size)
