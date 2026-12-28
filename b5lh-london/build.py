"""Build the modified London B5LH from the add-on installed on this computer.

    python build.py "C:/Program Files (x86)/Steam/steamapps/common/OMSI 2"

Creates Vehicles/claude_b5lh with two buses. The add-on's own
folders are only read. --check verifies the add-on and writes nothing.
"""
from pathlib import Path
import argparse, os, re, shutil, sys

HERE = Path(__file__).resolve().parent
SRC, BASE, OUT = 'MS_G3Pack_LDN', 'MS_G3Pack', 'claude_b5lh'
BUS = 'G3-B5LH_DD.bus'
SCREEN = 'Script/Volvo/DashScreen/screen_e6.osc'
MODEL = 'Model/model_LH_G3.cfg'
MARK = '.omsi2-patches'
ENC = 'latin-1'          # byte for byte, whatever the add-on's own encoding is
REAR = '-4.75'           # y position of the add-on's rear engine recordings

VARIANTS = {
    'ishift': dict(file='claude_b5lh_opti.bus', name='claude_b5lh_opti',
                   osc='ldn_ishift.osc', var='ldn_ishift_varlist.txt', const='ldn_ishift_constfile.txt',
                   sound='sound_claude_b5lh_opti.cfg', soc='ldn_soc', screen='screen_opti.osc'),
    'manual': dict(file='claude_b5lh_MT.bus', name='claude_b5lh_MT',
                   osc='man6.osc', var='man6_varlist.txt', const='man6_constfile.txt',
                   sound='sound_claude_b5lh_MT.cfg', soc='man_soc', screen='screen_MT.osc'),
}


def read(p):
    return p.read_bytes().decode(ENC).replace('\r\n', '\n')


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.replace('\n', '\r\n').encode(ENC))


def once(text, old, new, what):
    if text.count(old) != 1:
        sys.exit(f'{what}: expected once, found {text.count(old)}. The add-on version may differ; nothing changed.')
    return text.replace(old, new)


def add_to_list(text, section, entry):
    m = re.search(rf'^\[{section}\]\n(\d+)\n', text, re.M)
    if not m:
        sys.exit(f'[{section}] not found in {BUS}')
    n = int(m[1])
    lines = text[m.end():].split('\n')
    lines.insert(n, entry)
    return text[:m.start()] + f'[{section}]\n{n + 1}\n' + '\n'.join(lines)


def make_bus(text, v):
    text = once(text, '[friendlyname]\n[MS] Masterbus (London)\nGen 3 Stealth (B5LH)\n',
                f"[friendlyname]\n[MS] Masterbus (London)\n{v['name']}\n", 'friendlyname')
    text = once(text, 'sound\\sound_D5K_LH.cfg', 'sound\\' + v['sound'], 'sound entry')
    text = once(text, '..\\MS_G3Pack\\script\\Gearbox\\Volvo_iShift_12R.osc', 'script\\patch\\' + v['osc'], 'gearbox entry')
    text = once(text, '..\\MS_G3Pack\\script\\Volvo\\DashScreen\\screen_e6.osc', 'script\\patch\\' + v['screen'], 'screen entry')
    text = add_to_list(text, 'varnamelist', 'script\\patch\\' + v['var'])
    text = add_to_list(text, 'varnamelist', 'script\\patch\\battery_varlist.txt')
    text = add_to_list(text, 'stringvarnamelist', 'script\\patch\\battery_stringvarlist.txt')
    text = add_to_list(text, 'script', 'script\\patch\\kneel.osc')
    return add_to_list(text, 'constfile', 'script\\patch\\' + v['const'])


def make_model(text):
    """The kneel switches fire the one-click events from kneel.osc."""
    for way in ('down', 'up'):
        text = once(text, f'[mouseevent]\ncp_kneel_{way}\n', f'[mouseevent]\ncp_kneel_{way}_toggle\n', f'kneel {way} switch')
    return text


def make_screen(text, soc):
    """Battery charge on the dash screen, right-hand end of the speed row."""
    text = once(text, '\t(M.L.v_CommonFuncs)\n\n\t"VolvoDashScreen\\v_E6_col_" (L.$.v_modeSuffixBG)',
                f'''\t(M.L.v_CommonFuncs)

'	Battery charge. Follows with a little slack so it cannot flicker between two values
	(L.L.{soc}) 100 * (L.L.v_BattShown) - abs 0.75 > (L.$.v_BattText) "" $= ||
	{{if}}
		(L.L.{soc}) 100 * 0.5 + trunc (S.L.v_BattShown) $IntToStr (S.$.v_BattText)
	{{endif}}

\t"VolvoDashScreen\\v_E6_col_" (L.$.v_modeSuffixBG)''', 'screen frame')
    # Redraw when the figure changes, on the start-up and on the main screen
    text, n = re.subn(r'(?m)^(\t\(L\.\$\.v_GearLetter\) +\(L\.\$\.v_GearLetterLast\) +\$= !)$',
                      r'\1\n\t(L.$.v_BattText) (L.$.v_BattText_Last) $= ! ||', text)
    if n < 2:
        sys.exit(f'screen redraw: found {n}. The add-on version may differ; nothing changed.')
    start = text.index('{macro:v_MainScreenTextRender}')
    end = text.index('{end}', start)
    body = once(text[start:end], '\t(M.L.v_BottomLineRender)\n',
                '''\t(L.L.v_errorNumber) 0 = (L.L.v_DashScreenIsInitialised) && (L.L.v_errorMasterWarn) ! &&
	{if}
'		This font has no percent sign: build one from two degree signs and a slash
		(C.L.v_ScreenSTIndex) 430 l3 (L.$.v_BattText) (M.V.TextLength) - 157 l3 0 0 (L.$.v_BattText) (M.V.STTextOut)
		(C.L.v_ScreenSTIndex) 433 159 l3 0 0 "*" (M.V.STTextOut)
		(C.L.v_ScreenSTIndex) 443 157 l3 0 0 "/" (M.V.STTextOut)
		(C.L.v_ScreenSTIndex) 454 173 l3 0 0 "*" (M.V.STTextOut)
	{endif}
	(L.$.v_BattText) (S.$.v_BattText_Last)

	(M.L.v_BottomLineRender)
''', 'screen text')
    return text[:start] + body + text[end:]


def blocks(text):
    """Split a sound.cfg into its [sound]/[loopsound] blocks, keeping every byte."""
    parts = re.split(r'(?m)^(?=\[(?:loop)?sound\]\s*$)', text)
    return parts[0], parts[1:]


def make_sound(text, radius, volume):
    head, items = blocks(text)
    out, count = [head], dict(rear=0, front=0)
    for b in items:
        lines = b.split('\n')
        wav = lines[1].strip().replace('\\', '/').rsplit('/', 1)[-1].lower()
        loop = lines[0].strip() == '[loopsound]'
        # [sound]: file, volume.  [loopsound]: file, rate, variable, reference value, volume
        vol = 5 if loop else 2
        float(lines[vol])
        inside = re.search(r'(?m)^\[viewpoint\]\n2\s*$', b) is not None
        if inside and re.fullmatch(r'b5lh_\w+_f\.wav', wav):
            # Front recordings: quieter, duller. The rear set replaces them.
            lines[vol] = '0'
            count['front'] += 1
        elif inside and re.fullmatch(r'b5lh_(\d+|idle|start|start_hyb|shutdown)\.wav', wav):
            i = lines.index('[3d]')
            if lines[i + 2].strip() != REAR:
                sys.exit(f'{wav}: unexpected position {lines[i + 2]}')
            lines[i + 4] = f'{radius:g}'
            lines[vol] = f'{float(lines[vol]) * volume:g}'
            count['rear'] += 1
        out.append('\n'.join(lines))
    if count['rear'] < 15 or count['front'] < 15:
        sys.exit(f'sound file not recognised: {count}')
    return ''.join(out), count


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('omsi', type=Path, help='OMSI 2 folder (the one with Vehicles in it)')
    p.add_argument('--check', action='store_true', help='verify the add-on only, write nothing')
    p.add_argument('--radius', type=float, default=10, help='metres around the engine at full volume (add-on: 3, driver sits 8.7 away)')
    p.add_argument('--volume', type=float, default=1, help='multiplies the rear engine recordings')
    p.add_argument('--update', action='store_true', help='rewrite only the patched files in an existing build')
    a = p.parse_args(argv)
    veh = a.omsi / 'Vehicles'
    src, out = veh / SRC, veh / OUT
    need = [src / BUS, src / 'Sound/sound_D5K_LH.cfg', veh / BASE / 'Script/Gearbox/Volvo_iShift_12R_constfile.txt',
            veh / BASE / 'Script/Volvo/engine_hybrid.osc', veh / BASE / SCREEN, src / MODEL, veh / BASE / 'Sound/Volvo/Volvo B5LH/B5LH_1200.wav']
    for f in need:
        if not f.is_file() or not any(f.read_bytes()[:4096]):
            sys.exit(f'missing or not finished downloading: {f}')
    bus, snd, screen = read(src / BUS), read(src / 'Sound/sound_D5K_LH.cfg'), read(veh / BASE / SCREEN)
    made = {MODEL: make_model(read(src / MODEL))}
    for k, v in VARIANTS.items():
        s, n = make_sound(snd, a.radius, a.volume)
        made[v['file']] = make_bus(bus, v)
        made['Sound/' + v['sound']] = s
        made['script/patch/' + v['screen']] = make_screen(screen, v['soc'])
        print(f"{k}: rear engine sounds moved {n['rear']}, front ones muted {n['front']}")
    if a.check:
        return print('Add-on recognised. Nothing written.')
    if out.exists():
        if not (out / MARK).is_file():
            sys.exit(f'{out} exists and was not made by this script; left alone.')
        if not a.update:
            sys.exit(f'{out} exists. Use --update to refresh the patched files.')
    else:
        print('Copying the London folder (about 3 GB) ...')
        tmp = veh / (OUT + '.partial')
        if tmp.exists():
            if not (tmp / MARK).is_file():
                sys.exit(f'{tmp} exists and was not made by this script; left alone.')
            shutil.rmtree(tmp)      # our own copy, interrupted last time
        size = sum(f.stat().st_size for f in src.rglob('*') if f.is_file())
        if shutil.disk_usage(veh).free < size * 1.1:
            sys.exit(f'not enough disk space: {size * 1.1 / 1e9:.1f} GB needed')
        tmp.mkdir()
        (tmp / MARK).write_text('made by OMSI2-Patches/b5lh-london/build.py\n')
        shutil.copytree(src, tmp, dirs_exist_ok=True,
                        ignore=lambda d, names: [n for n in names if Path(d) == src and n.lower().endswith('.bus')])
        os.replace(tmp, out)
    for rel, text in made.items():
        write(out / rel, text)
    for f in (HERE / 'script').iterdir():
        write(out / 'script/patch' / f.name, read(f))
    # openOMSI multiplayer sends a bus to other players unless this file is there;
    # this folder holds copies of paid add-on files
    (out / 'noshare.txt').write_text('Contains files of a paid add-on. Do not share.\n')
    print('Ready:', out)


if __name__ == '__main__':
    main()
