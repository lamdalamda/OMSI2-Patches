"""Windows installer for the patches in this repository.

Every folder with a patch.json is one entry in the list. Its script is called as
main([game folder, '--check' | '--update' | nothing]) and must build
Vehicles/<output> with a .omsi2-patches marker file in it.

Without arguments a window opens. For scripts and tests:
    --list | --check ID | --install ID | --uninstall ID   [--game FOLDER] [--log FILE]
"""
import argparse, contextlib, importlib.util, io, json, os, re, shutil, sys, threading, traceback
from pathlib import Path

MARK = '.omsi2-patches'
TITLE = 'OMSI 2 车辆补丁安装程序'
REPO = Path(getattr(sys, '_MEIPASS', '')) / 'patches' if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- patches

def patches():
    found = []
    for f in sorted(REPO.glob('*/patch.json')):
        p = json.loads(f.read_text(encoding='utf8'))
        if not re.fullmatch(r'\w[\w .-]*', p['output']) or p['output'].endswith('.'):
            raise ValueError(f"{f}: output must be a plain folder name")
        found.append(dict(p, id=f.parent.name, dir=f.parent))
    return found


class Tee(io.TextIOBase):
    def __init__(self, sink):
        self.sink = sink

    def write(self, s):
        self.sink(s)
        return len(s)


def call(p, game, *flags, log=lambda s: None):
    """Run a patch script. Returns (ok, last message)."""
    said = []
    def sink(s):
        said.append(s)
        log(s)
    before = set(sys.modules)
    sys.path.insert(0, str(p['dir']))
    try:
        with contextlib.redirect_stdout(Tee(sink)), contextlib.redirect_stderr(Tee(sink)):
            spec = importlib.util.spec_from_file_location('patch_' + re.sub(r'\W', '_', p['id']), p['dir'] / p['script'])
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.main([str(game), *flags])
        ok = True
    except SystemExit as e:
        ok = e.code in (None, 0)
        if not ok:
            sink(f'{e.code}\n')
    except PermissionError as e:
        ok = False
        sink(f'没有写入权限：{e.filename}\n请关闭游戏后重试；仍不行就右键“以管理员身份运行”。\n')
    except Exception:
        ok = False
        sink(traceback.format_exc())
    finally:
        sys.path.remove(str(p['dir']))
        for name in set(sys.modules) - before:       # two patches may use the same module name
            if str(getattr(sys.modules[name], '__file__', '') or '').startswith(str(p['dir'])):
                del sys.modules[name]
    return ok, (''.join(said).strip().splitlines() or [''])[-1]


def installed(p, game):
    return (Path(game) / 'Vehicles' / p['output'] / MARK).is_file()


def install(p, game, log):
    flags = ['--update'] if installed(p, game) else []
    return call(p, game, *flags, log=log)


def uninstall(p, game, log):
    out = Path(game) / 'Vehicles' / p['output']
    if not installed(p, game) or out.is_symlink() or out.is_junction():
        log(f'{out} 不是由本程序安装的，没有删除。\n')
        return False, ''
    try:
        shutil.rmtree(out)
    except OSError as e:
        # Keep the marker so that a second try is still recognised as ours
        if out.is_dir():
            with contextlib.suppress(OSError):
                (out / MARK).write_text('partly removed\n')
        log(f'没能全部删除：{e}\n请关闭游戏后重试。\n')
        return False, ''
    log(f'已删除 {out}\n')
    return True, ''


# ---------------------------------------------------------------- finding the game

def problem(folder):
    """Why this is not an OMSI 2 folder, or ''."""
    f = Path(folder)
    if not str(folder).strip() or not f.is_dir():
        return '文件夹不存在'
    # openOMSI may also be unpacked into the OMSI 2 folder itself, which is fine
    if (f / '.openomsi-content').is_file() and not (f / 'Omsi.exe').is_file():
        return '这是 openOMSI 自己的文件夹。请选它所使用的 OMSI 2 文件夹（里面有 Omsi.exe）'
    if not (f / 'Vehicles').is_dir() or not (f / 'maps').is_dir():
        return '这里不是 OMSI 2 文件夹（应当有 Vehicles 和 maps）'
    return ''


def reg(root, key, value):
    import winreg
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(getattr(winreg, root), key, 0, winreg.KEY_READ | view) as k:
                return str(winreg.QueryValueEx(k, value)[0])
        except OSError:
            pass
    return ''


UNINST = r'Software\Microsoft\Windows\CurrentVersion\Uninstall' + '\\'


def openomsi():
    """Folder of the openOMSI program, or ''."""
    for d in (reg('HKEY_CURRENT_USER', UNINST + 'openOMSI', 'InstallLocation'),
              reg('HKEY_LOCAL_MACHINE', UNINST + 'openOMSI', 'InstallLocation'),
              os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'openOMSI')):
        if d and (Path(d) / 'openomsi.exe').is_file():
            return d
    return ''


def games():
    """[(folder, how it was found)], the one openOMSI plays from first."""
    c = []
    with contextlib.suppress(OSError):
        c.append(((Path.home() / '.openomsi-root').read_text(encoding='utf8', errors='replace').strip('\ufeff\r\n \0'), 'openOMSI 正在使用'))
    c.append((os.environ.get('OMSI_ROOT', ''), 'OMSI_ROOT'))
    if openomsi():
        c.append((str(Path(openomsi()).parent), 'openOMSI 旁边'))
    c.append((reg('HKEY_LOCAL_MACHINE', UNINST + 'Steam App 252530', 'InstallLocation'), 'Steam'))
    steam = {reg('HKEY_CURRENT_USER', r'Software\Valve\Steam', 'SteamPath'), reg('HKEY_LOCAL_MACHINE', r'Software\Valve\Steam', 'InstallPath')}
    for s in filter(None, steam):
        libs = [s]
        with contextlib.suppress(OSError):
            vdf = (Path(s) / 'steamapps/libraryfolders.vdf').read_text(encoding='utf8', errors='replace')
            libs += [x.replace('\\\\', '\\') for x in re.findall(r'"path"\s+"([^"]+)"', vdf)]
        c += [(os.path.join(x, 'steamapps', 'common', 'OMSI 2'), 'Steam') for x in libs]
    out, seen = [], set()
    for folder, how in c:
        if not folder or problem(folder) or not (Path(folder) / 'Omsi.exe').is_file():
            continue
        folder = os.path.normpath(folder)
        if os.path.normcase(folder) not in seen:
            seen.add(os.path.normcase(folder))
            out.append((folder, how))
    return out


# ---------------------------------------------------------------- window

def window():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import ctypes, queue
    with contextlib.suppress(Exception):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    w = tk.Tk()
    w.title(TITLE)
    px = lambda n: round(n * w.winfo_fpixels('1i') / 96)
    w.geometry(f'{px(700)}x{px(560)}')
    w.minsize(px(560), px(440))
    ttk.Style().configure('.', font=('Microsoft YaHei UI', 9))
    todo, state = queue.Queue(), dict(busy=False)
    box = ttk.Frame(w, padding=px(14))
    box.pack(fill='both', expand=True)

    known = games()
    game = tk.StringVar(value=known[0][0] if known else '')
    ttk.Label(box, text='OMSI 2 文件夹').pack(anchor='w')
    row = ttk.Frame(box)
    row.pack(fill='x', pady=(px(4), 0))
    pick = ttk.Combobox(row, textvariable=game, values=[g for g, _ in known])
    pick.pack(side='left', fill='x', expand=True)
    hint = ttk.Label(box, foreground='#666')
    hint.pack(anchor='w', pady=(px(4), px(12)))

    ttk.Label(box, text='补丁').pack(anchor='w')
    lst = ttk.Frame(box)
    lst.pack(fill='x')
    rows = []
    for p in patches():
        on, st = tk.BooleanVar(), tk.StringVar()
        f = ttk.Frame(lst, padding=(0, px(6)))
        f.pack(fill='x')
        cb = ttk.Checkbutton(f, text=p['name'], variable=on, command=lambda: buttons())
        cb.pack(anchor='w')
        ttk.Label(f, text=p['about'], foreground='#666', wraplength=px(620)).pack(anchor='w', padx=(px(22), 0))
        ttk.Label(f, textvariable=st).pack(anchor='w', padx=(px(22), 0))
        rows.append(dict(p=p, on=on, st=st, cb=cb, ok=False, inst=False))

    bar = ttk.Frame(box)
    bar.pack(fill='x', pady=(px(10), px(8)))
    b_in = ttk.Button(bar, text='安装 / 更新')
    b_in.pack(side='left')
    b_un = ttk.Button(bar, text='卸载')
    b_un.pack(side='left', padx=px(8))
    prog = ttk.Progressbar(bar, mode='indeterminate')
    text = tk.Text(box, height=8, state='disabled', wrap='word', font=('Consolas', 9), relief='solid', borderwidth=1)
    text.pack(fill='both', expand=True)

    def log(s):
        todo.put(lambda: show(s))

    def show(s):
        text['state'] = 'normal'
        text.insert('end', s)
        text.see('end')
        text['state'] = 'disabled'

    def buttons():
        sel = [r for r in rows if r['on'].get()]
        b_in['state'] = 'normal' if sel and all(r['ok'] for r in sel) and not state['busy'] else 'disabled'
        b_un['state'] = 'normal' if any(r['inst'] for r in sel) and not state['busy'] else 'disabled'
        for x in (pick, b_browse):
            x['state'] = 'disabled' if state['busy'] else 'normal'
        for r in rows:
            r['cb']['state'] = 'normal' if (r['ok'] or r['inst']) and not state['busy'] else 'disabled'

    def work(job, done):
        state['busy'] = True
        buttons()
        prog.pack(side='left', fill='x', expand=True, padx=px(8))
        prog.start(12)
        def finish(result):
            state['busy'] = False
            prog.stop()
            prog.pack_forget()
            done(result)
            buttons()
        def run():
            try:
                result = job()
            except Exception:
                log(traceback.format_exc())
                result = None
            todo.put(lambda: finish(result))
        threading.Thread(target=run, daemon=True).start()

    def refresh(first=False):
        g = game.get().strip()
        why = problem(g)
        how = dict((os.path.normcase(a), b) for a, b in known).get(os.path.normcase(os.path.normpath(g or '.')))
        hint['text'] = ('没有自动找到游戏，请点“浏览”选择。' if first and not g else why or (f'已找到（{how}）' if how else '可以使用'))
        for r in rows:
            r['ok'] = r['inst'] = False
            r['st'].set('' if why else '正在检查…')
        if why:
            return buttons()
        def done(res):
            for r, (ok, msg) in zip(rows, res or []):
                r['ok'], r['inst'] = ok, installed(r['p'], g)
                r['st'].set(('✔ 已安装，可以更新或卸载' if r['inst'] else '可以安装') if ok else f"✘ 缺少或无法识别：{r['p']['needs']}")
                if not ok:
                    show(f"{r['p']['name']}：{msg}\n")
                r['on'].set((ok or r['inst']) and (r['on'].get() or first))
        work(lambda: [call(r['p'], g, '--check') for r in rows], done)

    def browse():
        d = filedialog.askdirectory(title='选择 OMSI 2 文件夹（里面有 Omsi.exe）', initialdir=game.get() or None)
        if d:
            game.set(os.path.normpath(d))
            refresh(first=True)

    def act(fn, sel, word):
        g = game.get().strip()
        def job():
            good = []
            for r in sel:
                log(f"── {r['p']['name']}\n")
                good.append(fn(r['p'], g, log)[0])
            return good
        def done(good):
            ok = bool(good) and all(good)
            todo.put(refresh)
            (messagebox.showinfo if ok else messagebox.showerror)(TITLE, f'{word}完成。' + ('游戏正开着的话，请重新载入车辆。' if word == '安装' else '') if ok else f'{word}没有完成，原因见窗口下方。')
        work(job, done)

    def do_install():
        act(install, [r for r in rows if r['on'].get()], '安装')

    def do_uninstall():
        sel = [r for r in rows if r['on'].get() and r['inst']]
        paths = '\n'.join(str(Path(game.get().strip()) / 'Vehicles' / r['p']['output']) for r in sel)
        if messagebox.askyesno(TITLE, f'将删除以下文件夹，包括你自己放进去的文件：\n\n{paths}\n\n继续吗？', icon='warning', default='no'):
            act(uninstall, sel, '卸载')

    def close():
        if not state['busy'] or messagebox.askyesno(TITLE, '还在进行中，确定要退出吗？', icon='warning', default='no'):
            w.destroy()

    def pump():
        while not todo.empty():
            todo.get()()
        w.after(80, pump)

    b_browse = ttk.Button(row, text='浏览…', command=browse)
    b_browse.pack(side='left', padx=(px(8), 0))
    b_in['command'], b_un['command'] = do_install, do_uninstall
    pick.bind('<<ComboboxSelected>>', lambda e: refresh())
    pick.bind('<Return>', lambda e: refresh())
    pick.bind('<FocusOut>', lambda e: None if state['busy'] else refresh())
    w.protocol('WM_DELETE_WINDOW', close)
    refresh(first=True)
    pump()
    w.mainloop()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--game')
    a.add_argument('--log')
    a.add_argument('--list', action='store_true')
    for x in ('check', 'install', 'uninstall'):
        a.add_argument('--' + x, metavar='ID')
    a = a.parse_args()
    if not (a.list or a.check or a.install or a.uninstall):
        return window()
    f = open(a.log, 'w', encoding='utf8') if a.log else sys.stdout
    def log(s):
        if f:
            f.write(s)
            f.flush()
    if a.list:
        log(json.dumps(dict(patches=[p['id'] for p in patches()], openomsi=openomsi(), games=games()), ensure_ascii=False, indent=1) + '\n')
        return 0
    game = a.game or next((g for g, _ in games()), '')
    if problem(game):
        log(f'{game}: {problem(game)}\n')
        return 2
    want = a.check or a.install or a.uninstall
    p = next((p for p in patches() if p['id'] == want), None)
    if not p:
        log(f'没有这个补丁：{want}\n')
        return 2
    ok = call(p, game, '--check', log=log)[0] if a.check else (install if a.install else uninstall)(p, game, log)[0]
    log('OK\n' if ok else 'FAILED\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
