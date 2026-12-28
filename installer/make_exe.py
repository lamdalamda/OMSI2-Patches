"""Build dist/OMSI2-Patches-Setup.exe.   pip install pyinstaller ; python installer/make_exe.py

Every folder with a patch.json goes in, together with whatever its scripts import.
"""
import ast, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'


def tracked(folder):
    """Only files git knows (or would add): never stray game files or caches."""
    r = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z', '-co', '--exclude-standard', '--', folder.name],
                       capture_output=True, check=True)
    return [ROOT / n for n in r.stdout.decode('utf8').split('\0') if n and (ROOT / n).is_file()]


def imports(py):
    for n in ast.walk(ast.parse(py.read_text(encoding='utf8'))):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            yield n.module


def main():
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
           '--name', 'OMSI2-Patches-Setup', '--distpath', str(DIST)]
    need, names = set(), []
    for f in sorted(ROOT.glob('*/patch.json')):
        d = f.parent
        json.loads(f.read_text(encoding='utf8'))
        names.append(d.name)
        files = tracked(d)
        own = {p.stem for p in d.glob('*.py')} | {p.name for p in d.iterdir() if p.is_dir()}
        for p in files:
            cmd += ['--add-data', f"{p};{Path('patches') / p.parent.relative_to(ROOT)}"]
            if p.suffix == '.py':
                need |= {m for m in imports(p) if m.split('.')[0] not in own}
    if not names:
        sys.exit('no patch.json found')
    for m in sorted(need):
        cmd += ['--hidden-import', m]
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(cmd + ['--workpath', t, '--specpath', t, str(ROOT / 'installer/app.py')], check=True)
    exe = DIST / 'OMSI2-Patches-Setup.exe'
    print(f'{exe}  {exe.stat().st_size / 1e6:.1f} MB  patches: {", ".join(names)}')


if __name__ == '__main__':
    main()
