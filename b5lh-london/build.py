"""Build the modified London B5LH from the add-on installed on this computer.

    python build.py "C:/Program Files (x86)/Steam/steamapps/common/OMSI 2"

Creates Vehicles/claude_b5lh with three buses. The add-on's own
folders are only read. --check verifies the add-on and writes nothing.
"""
from pathlib import Path
import argparse, os, re, shutil, struct, sys

HERE = Path(__file__).resolve().parent
SRC, BASE, OUT = 'MS_G3Pack_LDN', 'MS_G3Pack', 'claude_b5lh'
SCREEN = 'Script/Volvo/DashScreen/screen_e6.osc'
MARK = '.omsi2-patches'
ENC = 'latin-1'          # byte for byte, whatever the add-on's own encoding is
REAR = '-4.75'           # y position of the add-on's rear engine recordings

# The add-on's buses these start from
B5LH = dict(bus='G3-B5LH_DD.bus', title='Gen 3 Stealth (B5LH)', model='Model/model_LH_G3.cfg',
            sound='sound_D5K_LH.cfg', gearbox='Volvo_iShift_12R')
B5TL = dict(bus='G2-B5TL_DD.bus', title='Gen 3 (B5TL)', model='Model/model_TL_G2.cfg',
            sound='sound_D5K.cfg', gearbox='ZF-Eco')

# parts: names of the .osc / _varlist.txt / _constfile.txt in script/. The first replaces the
# add-on's gearbox. soc: variable with the battery charge, for the dash screen.
VARIANTS = {
    'claude_b5lh_opti': dict(base=B5LH, parts=['ldn_ishift', 'gear_display', 'kneel'], soc='ldn_soc'),
    'claude_b5lh_MT': dict(base=B5LH, parts=['man6', 'man_lever', 'gear_display', 'kneel'], soc='man_soc'),
    'claude_b5tl_MT': dict(base=B5TL, parts=['man6d', 'man_lever', 'gear_display', 'kneel'], soc=None),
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
        sys.exit(f'[{section}] not found in the .bus file')
    n = int(m[1])
    lines = text[m.end():].split('\n')
    lines.insert(n, entry)
    return text[:m.start()] + f'[{section}]\n{n + 1}\n' + '\n'.join(lines)


def make_bus(text, name, v):
    base = v['base']
    text = once(text, f"[friendlyname]\n[MS] Masterbus (London)\n{base['title']}\n",
                f"[friendlyname]\n[MS] Masterbus (London)\n{name}\n", 'friendlyname')
    text = once(text, 'sound\\' + base['sound'], f'sound\\sound_{name}.cfg', 'sound entry')
    text = once(text, f"..\\MS_G3Pack\\script\\Gearbox\\{base['gearbox']}.osc", f"script\\patch\\{v['parts'][0]}.osc", 'gearbox entry')
    for part in v['parts']:
        if part != v['parts'][0]:
            text = add_to_list(text, 'script', f'script\\patch\\{part}.osc')
        for kind, section in (('varlist', 'varnamelist'), ('constfile', 'constfile')):
            if (HERE / f'script/{part}_{kind}.txt').is_file():
                text = add_to_list(text, section, f'script\\patch\\{part}_{kind}.txt')
    if v['soc']:
        text = once(text, '..\\MS_G3Pack\\script\\Volvo\\DashScreen\\screen_e6.osc', f'script\\patch\\screen_{name}.osc', 'screen entry')
        text = add_to_list(text, 'varnamelist', 'script\\patch\\battery_varlist.txt')
        text = add_to_list(text, 'stringvarnamelist', 'script\\patch\\battery_stringvarlist.txt')
    return text


def make_model(text):
    """One-click kneel switches, and the gear figure between the dials."""
    for way in ('down', 'up'):
        text = once(text, f'[mouseevent]\ncp_kneel_{way}\n', f'[mouseevent]\ncp_kneel_{way}_toggle\n', f'kneel {way} switch')
    meshes = '######  Gear figure\n\n'
    for part in GEAR_PARTS:
        lit = part.startswith('seg_')
        meshes += f'[mesh]\npatch\\{part}.o3d\n\n[viewpoint]\n2\n\n[animparent]\nDashboardParent\n\n'
        if lit:
            meshes += (f'[visible]\n{part}\n1\n\n[matl]\n{GEAR_PARTS[part][0]}\n0\n\n'
                       '[matl_lightmap]\nwhite.png\nelec_busbar_main\n\n')
    head = '###################################\n#\n#   DASHBOARD SCREEN\n'
    return once(text, head, meshes + head, 'dashboard screen')


# The gear figure: outlines in millimetres, x to the right, y up from the top edge of
# the dash screen. Each lit part is a mesh of its own, shown by the variable of its name.
def gear_outlines(w=8.6, h=14.6, t=2.0, low=-2.2, gap=.25, lean=.12):
    a, m, b = h, h / 2, 0
    bar = lambda y: [(t / 2 + gap, y), (t + gap, y + t / 2), (w - t - gap, y + t / 2),
                     (w - t / 2 - gap, y), (w - t - gap, y - t / 2), (t + gap, y - t / 2)]
    post = lambda x, y0, y1: [(x, y0 + gap), (x + t / 2, y0 + t / 2 + gap), (x + t / 2, y1 - t / 2 - gap),
                              (x, y1 - gap), (x - t / 2, y1 - t / 2 - gap), (x - t / 2, y0 + t / 2 + gap)][::-1]
    a, b = a - t / 2, b + t / 2
    segs = dict(a=[bar(a)], b=[post(w - t / 2, m, a)], c=[post(w - t / 2, b, m)], d=[bar(b)],
                e=[post(t / 2, b, m)], f=[post(t / 2, m, a)], g=[bar(m)])
    place = lambda shapes, dx: [[(x - w / 2 + dx + lean * (y - h / 2), y + low) for x, y in s] for s in shapes]
    out = {'seg_' + k: place(v, 0) for k, v in segs.items()}
    out['seg_ten'] = place(segs['b'] + segs['c'], -10.4)
    out['gear_off'] = [s for k in segs for s in out['seg_' + k]]
    x0, x1, y0, y1 = -13.5, 7, low - 1.2, low + h + .8
    out['gear_panel'] = [[(x0, y1), (x1, y1), (x1, y0), (x0, y0)]]
    return out


GEAR_PARTS = {'gear_panel': ('gear_panel.bmp', 2.6), 'gear_off': ('gear_off.bmp', 2.8),
              **{'seg_' + k: ('gear_on.bmp', 3.0) for k in ('a', 'b', 'c', 'd', 'e', 'f', 'g', 'ten')}}
GEAR_COLOURS = {'gear_panel.bmp': (6, 6, 6), 'gear_off.bmp': (44, 6, 6), 'gear_on.bmp': (255, 30, 20)}


def gear_files():
    """The meshes and their one-colour textures. The dash face leans back by about 32 degrees."""
    ny, nz = -.85081, .52547
    files = {}
    for part, shapes in gear_outlines().items():
        tex, lift = GEAR_PARTS[part]
        vs, fs = b'', []
        for s in shapes:
            k = len(vs) // 32
            for x, y in s:
                p = (.6659 + x / 1000, 4.7391 + (y * nz + lift * ny) / 1000, 1.5844 + (lift * nz - y * ny) / 1000)
                vs += struct.pack('<8f', p[0], p[2], p[1], 0, nz, ny, .5, .5)
            fs += [(k, k + i, k + i + 1, 0) for i in range(1, len(s) - 1)]       # clockwise, as in the add-on
        d = b'\x84\x19\x01' + struct.pack('<BH', 0x17, len(vs) // 32) + vs + struct.pack('<BH', 0x49, len(fs))
        d += b''.join(struct.pack('<4H', *f) for f in fs)
        d += struct.pack('<BH11fB', 0x26, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 20, len(tex)) + tex.encode()
        d += struct.pack('<B16f', 0x79, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
        files[f'Model/patch/{part}.o3d'] = d
    for tex, (r, g, b) in GEAR_COLOURS.items():
        files['Texture/' + tex] = struct.pack('<2sIHHIIiiHHIIiiII', b'BM', 54 + 192, 0, 0, 54, 40, 8, 8, 1, 24, 0, 192, 2835, 2835, 0, 0) + bytes((b, g, r)) * 64
    return files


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


def gear_clunks(text):
    """The B5LH's sounds for a gear going in and coming out. The B5TL has none."""
    found = [b.split('####')[0].rstrip() for b in blocks(text)[1] if re.search(r'(?m)^ev_Gearshift_Bang[ND]\s*$', b)]
    if len(found) != 2:
        sys.exit(f'gear sounds: expected 2, found {len(found)}')
    return '\n\n'.join(found) + '\n'


def make_sound(text, radius, volume, clunks=''):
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
        elif inside and re.fullmatch(r'b5(lh|tl)_(\d+|idle|start|start_hyb|shutdown)\.wav', wav):
            i = lines.index('[3d]')
            if lines[i + 2].strip() != REAR:
                sys.exit(f'{wav}: unexpected position {lines[i + 2]}')
            lines[i + 4] = f'{radius:g}'
            lines[vol] = f'{float(lines[vol]) * volume:g}'
            count['rear'] += 1
        out.append('\n'.join(lines))
    if count['rear'] < 15 or (count['front'] < 15 and not clunks):
        sys.exit(f'sound file not recognised: {count}')
    return ''.join(out).rstrip('\n') + '\n\n' + clunks, count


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
    need = [veh / BASE / SCREEN, veh / BASE / 'Script/Volvo/engine_hybrid.osc', veh / BASE / 'Script/Volvo/engine.osc',
            veh / BASE / 'Sound/Volvo/Volvo B5LH/B5LH_1200.wav', veh / BASE / 'Sound/Volvo/Volvo B5TL/B5TL_1200.wav']
    for b in (B5LH, B5TL):
        need += [src / b['bus'], src / b['model'], src / 'Sound' / b['sound'], veh / BASE / f"Script/Gearbox/{b['gearbox']}.osc"]
    for f in need:
        if not f.is_file() or not any(f.read_bytes()[:4096]):
            sys.exit(f'missing or not finished downloading: {f}')
    screen = read(veh / BASE / SCREEN)
    clunks = gear_clunks(read(src / 'Sound' / B5LH['sound']))
    made = {b['model']: make_model(read(src / b['model'])) for b in (B5LH, B5TL)}
    for name, v in VARIANTS.items():
        b = v['base']
        s, n = make_sound(read(src / 'Sound' / b['sound']), a.radius, a.volume, clunks if b is B5TL else '')
        made[name + '.bus'] = make_bus(read(src / b['bus']), name, v)
        made[f'Sound/sound_{name}.cfg'] = s
        if v['soc']:
            made[f'script/patch/screen_{name}.osc'] = make_screen(screen, v['soc'])
        print(f"{name}: rear engine sounds moved {n['rear']}, front ones muted {n['front']}")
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
    for old in ('screen_opti.osc', 'screen_MT.osc'):     # names used up to v1.0
        (out / 'script/patch' / old).unlink(missing_ok=True)
    for rel, text in made.items():
        write(out / rel, text)
    for rel, data in gear_files().items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
    for f in (HERE / 'script').iterdir():
        write(out / 'script/patch' / f.name, read(f))
    # openOMSI multiplayer sends a bus to other players unless this file is there;
    # this folder holds copies of paid add-on files
    (out / 'noshare.txt').write_text('Contains files of a paid add-on. Do not share.\n')
    print('Ready:', out)


if __name__ == '__main__':
    main()
