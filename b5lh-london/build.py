"""Build the modified London B5LH from the add-on installed on this computer.

    python build.py "C:/Program Files (x86)/Steam/steamapps/common/OMSI 2"

Creates Vehicles/claude_b5lh with five buses. The add-on's own
folders are only read. --check verifies the add-on and writes nothing.
"""
from pathlib import Path
import argparse, math, os, re, shutil, struct, sys

HERE = Path(__file__).resolve().parent
SRC, BASE, OUT = 'MS_G3Pack_LDN', 'MS_G3Pack', 'claude_b5lh'
SCREEN = 'Script/Volvo/DashScreen/screen_e6.osc'
DOORS = 'Script/door.osc'
MARK = '.omsi2-patches'
ENC = 'latin-1'          # byte for byte, whatever the add-on's own encoding is
REAR = '-4.75'           # y position of the add-on's rear engine recordings

# The engine's ticking under load (Volvo_ticking.wav, only above 40 % throttle). The add-on ends it at
# 1600 rpm and 30 km/h; here it fades from 1800 to 2200 rpm, in the first four gears used.
TICK_RPM = [(0, 0), (800, .5), (1000, .6), (1800, .6), (2200, 0)]

# The add-on's buses these start from
B5LH = dict(bus='G3-B5LH_DD.bus', title='Gen 3 Stealth (B5LH)', model='Model/model_LH_G3.cfg',
            sound='sound_D5K_LH.cfg', gearbox='Volvo_iShift_12R')
B5TL = dict(bus='G2-B5TL_DD.bus', title='Gen 3 (B5TL)', model='Model/model_TL_G2.cfg',
            sound='sound_D5K.cfg', gearbox='ZF-Eco')
# The B8TL is the Stealth body of the B5LH with the B5TL's diesel scripts and a bigger engine
B8TL = dict(bus='G3-B5LH_DD.bus', title='Gen 3 Stealth (B5LH)', model='Model/model_LH_G3.cfg',
            sound='sound_D5K.cfg', gearbox='ZF-Eco', d8k=True)
ENGINE, GEARS = 'Script/Volvo/engine_constfile_D5K240.txt', 'Script/Gearbox/ZF-6AP-1200B.txt'
D8K_SOUND = 'YC_Veiling/Sound/sound_D8K.cfg'      # D8K recordings, if the Yorkshire Counties add-on is installed

# parts: names of the .osc / _varlist.txt / _constfile.txt in script/. The first replaces the
# add-on's gearbox. soc: variable with the battery charge, for the dash screen.
# tick: the last gear with the engine's ticking. const: other values for a script.
VARIANTS = {
    'claude_b5lh_opti': dict(base=B5LH, parts=['ldn_ishift', 'gear_display', 'kneel'], soc='ldn_soc', tick=10),
    'claude_b5lh_MT': dict(base=B5LH, parts=['man6', 'man_lever', 'gear_display', 'kneel'], soc='man_soc', tick=4, model='Model/model_LH_G3_MT.cfg'),
    'claude_b5tl_MT': dict(base=B5TL, parts=['man6d', 'man_lever', 'gear_display', 'kneel'], soc=None, tick=4, model='Model/model_TL_G2.cfg'),
    'claude_b8tl_AT': dict(base=B8TL, parts=['zf_d8k', 'gear_display', 'kneel'], soc=None, tick=4),
    'claude_b8tl_MT': dict(base=B8TL, parts=['man6d', 'man_lever', 'gear_display', 'kneel'], soc=None, tick=4, model='Model/model_LH_G3_MT.cfg',
                           const={'man6d': 'man6d_d8k'}),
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
    if base.get('d8k'):
        text = diesel_bus(text)
    text = once(text, f"[friendlyname]\n[MS] Masterbus (London)\n{base['title']}\n",
                f"[friendlyname]\n[MS] Masterbus (London)\n{name}\n", 'friendlyname')
    text = once(text, 'sound\\' + base['sound'], f'sound\\sound_{name}.cfg', 'sound entry')
    text = once(text, f"..\\MS_G3Pack\\script\\Gearbox\\{base['gearbox']}.osc", f"script\\patch\\{v['parts'][0]}.osc", 'gearbox entry')
    if 'model' in v:
        text = once(text, 'model\\' + base['model'][6:], 'model\\' + v['model'][6:], 'model entry')
    for part in v['parts']:
        if part != v['parts'][0]:
            text = add_to_list(text, 'script', f'script\\patch\\{part}.osc')
        for kind, section in (('varlist', 'varnamelist'), ('constfile', 'constfile')):
            file = v.get('const', {}).get(part, part) if kind == 'constfile' else part
            if (HERE / f'script/{file}_{kind}.txt').is_file():
                text = add_to_list(text, section, f'script\\patch\\{file}_{kind}.txt')
    if 'man_lever' in v['parts']:
        text = once(text, '..\\MS_G3Pack\\script\\door.osc', 'script\\patch\\door_free.osc', 'door entry')
    if v['soc']:
        text = once(text, '..\\MS_G3Pack\\script\\Volvo\\DashScreen\\screen_e6.osc', f'script\\patch\\screen_{name}.osc', 'screen entry')
        text = add_to_list(text, 'varnamelist', 'script\\patch\\battery_varlist.txt')
        text = add_to_list(text, 'stringvarnamelist', 'script\\patch\\battery_stringvarlist.txt')
    return text


def free_doors(text):
    """Open doors no longer put the stop brake on in the manuals. Kneeling, the ramp and computer driven buses still do."""
    what = 'door script'
    text = once(text, '\t(L.L.door_4) 0.1 > (L.L.door_5) 0.1 > || ||\n\t(L.L.bremse_halte_ancillary_1) ||\n',
                "\t(L.L.door_4) 0.1 > (L.L.door_5) 0.1 > || ||\n'\tOpen doors alone do not count (OMSI2-Patches)\n\t0 &&\n\t(L.L.bremse_halte_ancillary_1) ||\n", what)
    text = once(text, '\t(L.L.door_4) ! (L.L.door_5) ! && &&\n\t(L.L.bremse_halte_ancillary_1) ! &&\n',
                '\t(L.L.door_4) ! (L.L.door_5) ! && &&\n\t(L.L.AI) ! ||\n\t(L.L.bremse_halte_ancillary_1) ! &&\n', what)
    return once(text, '\t(L.L.door_4) 0 = (L.L.door_5) 0 = && &&\n\t(L.L.elec_busbar_main) (C.L.elec_busbar_minV) <= ||\n',
                '\t(L.L.door_4) 0 = (L.L.door_5) 0 = && &&\n\t(L.L.AI) ! (L.L.bremse_halte_sw) ! && (L.L.door_hstbremse_knickschutz) ! && ||\n'
                '\t(L.L.elec_busbar_main) (C.L.elec_busbar_minV) <= ||\n', what)


def diesel_bus(text):
    """The B5LH's bus file with the B5TL's scripts, for the D8K engine."""
    dlc = '..\\MS_G3Pack\\script\\'
    for old, new in (('sound\\sound_D5K_LH.cfg', 'sound\\sound_D5K.cfg'),
                     ('script\\Volvo\\Volvo-Hybrid_Main.osc', 'script\\Volvo\\Volvo_Main.osc'),
                     (dlc + 'Gearbox\\Volvo_iShift_12R.osc', dlc + 'Gearbox\\ZF-Eco.osc'),
                     (dlc + 'Volvo\\engine_hybrid.osc', dlc + 'Volvo\\engine.osc'),
                     (dlc + 'Volvo\\engine_constfile_D5K240-H.txt', 'script\\patch\\engine_d8k_constfile.txt'),
                     (dlc + 'Gearbox\\Volvo_iShift_12R_constfile.txt', 'script\\patch\\zf_d8k_constfile.txt'),
                     ('[mass]\n11.255\n', '[mass]\n11.4\n')):     # B5TL 11.109 t; about 0.3 t more engine and gearbox
        text = once(text, old, new, old)
    text, n = re.subn(r'(?s)(\[description\]\n).*?(\[end\]\n)', r'\1Volvo B8TL, a two-axle double decker with the 7.7 litre D8K350 engine '
                      r'(350 hp, 1400 Nm).\nStealth body and London equipment of the B5LH. Made by OMSI2-Patches.\n\2', text, count=1)
    if n != 1:
        sys.exit('description not found in the .bus file')
    return text


def set_const(text, name, value):
    text, n = re.subn(rf'(?m)^(\[const\]\n{re.escape(name)}\n)\S+$', rf'\g<1>{value:g}', text)
    if n != 1:
        sys.exit(f'constant {name}: expected once, found {n}. The add-on version may differ; nothing changed.')
    return text


def set_curve(text, name, points):
    new = f'[newcurve]\n{name}\n' + ''.join(f'[pnt]\n{x:g}\n{y:g}\n' for x, y in points)
    text, n = re.subn(rf'\[newcurve\]\n{re.escape(name)}\n\s*(?:\[pnt\]\n\s*\S+\n\s*\S+\s*?\n\s*)+', lambda m: new + '\n', text)
    if n != 1:
        sys.exit(f'curve {name}: expected once, found {n}. The add-on version may differ; nothing changed.')
    return text


# Volvo's D8K350 data sheet: 1400 Nm at 1200-1600 rpm, 258 kW at 2200, 2650 at most, exhaust brake
# 137 kW at 2650 (494 Nm). The points between are ASSUMED, shaped like the add-on's D5K.
D8K_FULL = [(50, 0), (600, 850), (800, 1050), (900, 1150), (1000, 1250), (1100, 1340), (1200, 1400), (1600, 1400), (1700, 1360),
            (1900, 1255), (2000, 1210), (2100, 1165), (2200, 1120), (2300, 1000), (2400, 800), (2650, 0)]
# The add-on's D5K values times 7.7 / 5.1, the size of the engines. So is the inertia: it revs up and
# runs down as the D5K does
D8K_DRAG = [(50, 0), (300, 530), (599, 455), (600, 0), (700, -150), (750, -380), (1000, -500), (2650, -550)]


def d8k_constants(engine, gears):
    for name, value in (('engine_M_MaxTorque', 1400), ('torque_apex_at_RPM', 1400), ('engine_governed_max_RPM', 2650),
                        ('engine_J', 7.7), ('engine_starterM', 1500)):
        engine = set_const(engine, name, value)
    engine = set_curve(engine, 'engine_M_maxThrottle', D8K_FULL)
    for name in ('engine_M_minThrottle', 'engine_M_minThrottle_HighRPM'):
        engine = set_curve(engine, name, D8K_DRAG)
    engine = set_curve(engine, 'rpmgov', [(0, 1), (2400, 1), (2450, 0)])
    for v in (60, 70, 80, 90):          # no speed limiter; speedgov_DEFLimit stays
        engine = set_curve(engine, f'speedgov_{v}', [(-300, 1), (300, 1)])
    return engine, set_const(gears, 'kickdown_enable', 1)


def d8k_gearbox(text):
    """The add-on's ZF EcoLife, with kickdown from 90 % and the drag of the engine kept for the brake pedal."""
    what = 'ZF-Eco.osc'
    text = once(text, '\t\t(L.L.throttle) 1 =\n', '\t\t(L.L.throttle) 0.9 >\n', what)
    text = once(text, '\t\t\tl1 (S.L.antrieb_getr_M_an)\n', '''\t\t\t(L.L.Brake) 0.05 - 0.3 / 0 max 1 min 0.8 * 0.1 + s7
			1 l1 0 < 1 l7 - * - l1 * (S.L.antrieb_getr_M_an)
''', what)
    start = text.index('{macro:antrieb_frame}')
    end = text.index('{end}', start)
    return text[:end] + '''
'	Gear for the figure in the dash and the engine sounds: -1, 0, 1 to 6
	(L.L.antrieb_getr_gangwahl) 1 >
	{if}
		(L.L.antrieb_getr_aktugang) 1 max (S.L.antrieb_getr_gang)
	{else}
		(L.L.antrieb_getr_gangwahl) 1 - (S.L.antrieb_getr_gang)
	{endif}
	(M.L.gear_display)
''' + text[end:]


def make_model(text, lever=False):
    """One-click kneel switches, the gear figure between the dials, the manuals' gear lever."""
    for way in ('down', 'up'):
        text = once(text, f'[mouseevent]\ncp_kneel_{way}\n', f'[mouseevent]\ncp_kneel_{way}_toggle\n', f'kneel {way} switch')
    meshes = '######  Gear figure\n\n'
    for part in GEAR_PARTS:
        lit = part.startswith('seg_')
        meshes += f'[mesh]\npatch\\{part}.o3d\n\n[viewpoint]\n2\n\n[animparent]\nDashboardParent\n\n'
        if lit:
            meshes += (f'[visible]\n{part}\n1\n\n[matl]\n{GEAR_PARTS[part][0]}\n0\n\n'
                       '[matl_lightmap]\nwhite.png\nelec_busbar_main\n\n')
    if lever:
        meshes += lever_meshes(text)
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


# The gear lever: a long cranked rod out of the cab floor, left of the driver, with a ball
# knob. Metres; x right, y forward, z up. It tilts about LEVER_FOOT.
LEVER_FOOT = (.355, 4.40, .905)
LEVER_ROD = [(0, 0, .05), (0, 0, .17), (0, -.015, .26), (0, -.055, .38), (0, -.078, .48), (0, -.082, .57), (0, -.082, .66)]
KNOB_R = .029
#            texture              rgb              specular, power
LEVER_TEX = {'lever_rubber.bmp': ((30, 30, 32), .05, 8), 'lever_steel.bmp': ((150, 152, 156), .8, 40),
             'lever_plate.bmp': ((62, 64, 68), .3, 20), 'lever_knob.bmp': (None, .5, 60)}


def lever_meshes(text):
    """The entries in the model file. Seen and lit like the add-on's handbrake lever."""
    m = re.search(r'\\Cab\\Handbrake\.o3d\n\n((?:\[(?:viewpoint|illumination_interior)\]\n(?:-?\d+\n)+\n)+)\[matl\]\n', text)
    if not m:
        sys.exit('handbrake lever not found in the model file. The add-on version may differ; nothing changed.')
    foot = 'origin_trans\n' + ''.join(f'{v:g}\n' for v in LEVER_FOOT)
    anim = lambda turn, how, var, factor: f'[newanim]\n{foot}{turn}{how}\n{var}\n{factor}\ndelay\n22\n\n'
    return ('######  Gear lever\n\n[mesh]\npatch\\lever_base.o3d\n\n' + m[1] +
            '[mesh]\npatch\\lever.o3d\n\n' + m[1] + '[matl]\nlever_steel.bmp\n0\n\n[matl_envmap]\nenvmap2.bmp\n0.9\n\n'
            + anim('origin_rot_y\n-90\n', 'anim_trans', 'lev_z', .015)
            + anim('', 'anim_rot', 'lev_y', 6.5) + anim('origin_rot_z\n90\n', 'anim_rot', 'lev_x', 4))


def lever_files():
    """The lever's two meshes and its textures."""
    def grid(rings, uv=lambda p, n: (.5, .5)):
        """Closed rings of points -> vertices and faces, normals from the neighbours."""
        n, vs, fs = len(rings[0]), [], []
        sub = lambda a, b: [i - j for i, j in zip(a, b)]
        for i, ring in enumerate(rings):
            for j, p in enumerate(ring):
                a = sub(ring[(j + 1) % n], ring[j - 1])
                b = sub(rings[min(i + 1, len(rings) - 1)][j], rings[max(i - 1, 0)][j])
                c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
                d = math.sqrt(sum(q * q for q in c))
                c = [q / d for q in c] if d > 1e-12 else (0, 0, 1 if i else -1)
                vs.append((p, c, uv(p, c)))
        for i in range(len(rings) - 1):
            for j in range(n):
                a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j
                fs += [(a, c, b), (a, d, c)]          # clockwise from outside, as in the add-on
        return vs, fs

    def turned(profile, n=24, at=(0, 0, 0), start=0, uv=lambda p, c: (.5, .5)):
        return grid([[(at[0] + r * math.cos(w), at[1] + r * math.sin(w), at[2] + z)
                      for w in (start + 2 * math.pi * k / n for k in range(n))] for r, z in profile], uv)

    def rod(points, radius, steps=5, n=14):
        """A round bar along a smooth curve through the points, all in the plane x = 0."""
        pts = [points[0]] + points + [points[-1]]
        line = []
        for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:]):
            for k in range(steps + (c is points[-1])):
                t = k / steps
                line.append([.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t ** 3)
                             for p, q, r, s in zip(a, b, c, d)])
        rings = []
        for i, p in enumerate(line):
            a, b = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
            dy, dz = b[1] - a[1], b[2] - a[2]
            d = math.hypot(dy, dz)
            rings.append([(p[0] + radius * math.cos(w), p[1] + radius * math.sin(w) * dz / d, p[2] - radius * math.sin(w) * dy / d)
                          for w in (2 * math.pi * k / n for k in range(n))])
        return grid(rings)

    def o3d(parts):
        vs, fs, mats = b'', [], b''
        used = list(dict.fromkeys(tex for tex, _ in parts))
        for tex, (v, f) in parts:
            k, slot = len(vs) // 32, used.index(tex)
            for p, n, t in v:
                q = [a + b for a, b in zip(p, LEVER_FOOT)]
                vs += struct.pack('<8f', q[0], q[2], q[1], n[0], n[2], n[1], *t)
            fs += [(a + k, b + k, c + k, slot) for a, b, c in f]
        for tex in used:
            s, power = LEVER_TEX[tex][1:]
            mats += struct.pack('<11fB', 1, 1, 1, 1, s, s, s, 0, 0, 0, power, len(tex)) + tex.encode()
        return (b'\x84\x19\x01' + struct.pack('<BH', 0x17, len(vs) // 32) + vs + struct.pack('<BH', 0x49, len(fs))
                + b''.join(struct.pack('<4H', *f) for f in fs) + struct.pack('<BH', 0x26, len(used)) + mats
                + struct.pack('<B16f', 0x79, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))

    top = LEVER_ROD[-1]
    folds = [(.071, -.012), (.071, .012), (.055, .024), (.060, .036), (.046, .048), (.050, .060), (.037, .072),
             (.041, .084), (.028, .096), (.032, .108), (.019, .120), (.021, .132), (.010, .140), (.0085, .141)]
    ball = [(KNOB_R * math.sin(a), KNOB_R * -math.cos(a)) for a in (math.pi * k / 24 for k in range(25))]
    middle = (top[0], top[1], top[2] + KNOB_R * .8)
    # The figures face the driver: laid on from above and behind. None on the far side
    flat = lambda p, n: ((.5 + n[0] * .56, .5 - (n[1] * .77 + n[2] * .64) * .56) if n[2] * .77 - n[1] * .64 > 0 else (.01, .01))
    collar = [(.0095, -.02), (.013, -.018), (.013, .004), (.0095, .008)]
    bolts = [('lever_steel.bmp', turned([(.008, .008), (.008, .016), (.0, .0165)], 6, (.081 * math.cos(w), .081 * math.sin(w), 0)))
             for w in (math.pi * (.25 + .5 * k) for k in range(4))]
    files = {'Model/patch/lever.o3d': o3d([('lever_rubber.bmp', turned(folds)), ('lever_steel.bmp', rod(LEVER_ROD, .009)),
                                           ('lever_steel.bmp', turned(collar, at=top)), ('lever_knob.bmp', turned(ball, 36, middle, uv=flat))]),
             'Model/patch/lever_base.o3d': o3d([('lever_plate.bmp', turned([(.095, -.004), (.095, .007), (.091, .010), (.076, .010), (.073, .008), (.073, -.004)], 32))] + bolts)}
    for tex, (rgb, *_) in LEVER_TEX.items():
        files['Texture/' + tex] = bmp(8, lambda x, y: rgb) if rgb else bmp(128, gate_plan())
    return files


def bmp(size, colour):
    """A square 24-bit bitmap; colour(x, y) with y down from the top."""
    rows = b''.join(bytes(v for x in range(size) for v in colour(x, y)[::-1]) for y in reversed(range(size)))
    return struct.pack('<2sIHHIIiiHHIIiiII', b'BM', 54 + len(rows), 0, 0, 54, 40, size, size, 1, 24, 0, len(rows), 2835, 2835, 0, 0) + rows


def gate_plan():
    """The gates and their figures in white on the black knob, seen from above."""
    figures = {'1': [(.25, .8), (.55, 1), (.55, 0)], '2': [(0, .8), (.2, 1), (.8, 1), (1, .8), (1, .6), (0, 0), (1, 0)],
               '3': [(0, 1), (1, 1), (.45, .6), (.8, .55), (1, .3), (.8, 0), (.2, 0), (0, .2)], '4': [(.75, 0), (.75, 1), (0, .3), (1, .3)],
               '5': [(1, 1), (.1, 1), (0, .55), (.7, .6), (1, .35), (.8, 0), (0, .05)],
               '6': [(.9, 1), (.3, .8), (0, .3), (.2, 0), (.8, 0), (1, .3), (.8, .55), (.1, .45)],
               'R': [(0, 0), (0, 1), (.8, 1), (1, .75), (.8, .5), (0, .5), (1, 0)]}
    lines = [((-.27, 0), (.27, 0))] + [((x, -.24), (x, .24)) for x in (-.27, 0, .27)]
    for f, x, y in (('1', -.27, .4), ('2', -.27, -.4), ('3', 0, .4), ('4', 0, -.4), ('5', .27, .4), ('6', .27, -.4), ('R', .5, -.4)):
        p = [(x + (a - .5) * .15, y + (b - .5) * .2) for a, b in figures[f]]
        lines += list(zip(p, p[1:]))

    def colour(px, py):
        x, y = (px - 63.5) / 64, (63.5 - py) / 64
        near = 9
        for (ax, ay), (bx, by) in lines:
            dx, dy = bx - ax, by - ay
            t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            near = min(near, math.hypot(x - ax - t * dx, y - ay - t * dy))
        w = max(0, min(1, (.03 - near) * 64 + .5))
        return tuple(round(12 + w * 215) for _ in range(3))
    return colour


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


def longer_ticking(block, gear):
    curves = block.split('[volcurve]\n')
    if len(curves) != 3 or not curves[1].startswith('velocity\n') or not curves[2].startswith('v_ticking\n'):
        sys.exit('Volvo_ticking.wav: entry not recognised')
    curve = lambda var, pts: f'[volcurve]\n{var}\n\n' + ''.join(f'[pnt]\n{x}\n{y:g}\n\n' for x, y in pts)
    speed = once(curves[1], '[pnt]\n30\n0\n', '', 'Volvo_ticking.wav')
    return curves[0] + '[volcurve]\n' + speed.rstrip() + '\n\n' + curve('v_ticking', TICK_RPM) + curve('antrieb_getr_gang', [(gear, 1), (gear + 1, 0)])


def d8k_engine(text, d8k):
    """The B5TL's sound file with the D8K recordings in place of its own."""
    level = lambda wav: .6 if 'start' in wav or 'shutdown' in wav else .65 if '_ext' in wav else 1.1 if 'idle' in wav else 1.8
    new = []
    for b in blocks(d8k)[1]:
        lines = b.split('\n')
        m = re.fullmatch(r'Volvo\\Volvo B8RLE\\(B8RLE_(?:\d+|idle|start|shutdown)(?:_ext)?\.wav)', lines[1].strip())
        if m:
            lines[1] = '..\\..\\YC_Veiling\\Sound\\' + lines[1].strip()
            vol = 5 if lines[0].strip() == '[loopsound]' else 2
            lines[vol] = f'{float(lines[vol]) * level(m[1]):.3g}'
            if '_ext' not in m[1]:
                lines[lines.index('[3d]') + 2] = REAR
            new.append('\n'.join(lines))
    head, items = blocks(text)
    ours = [bool(re.search(r'(?i)\\B5TL_(\d+|idle|start|shutdown)(_ext)?\.wav$', b.split('\n')[1].strip())) for b in items]
    if len(new) != 42 or sum(ours) < 30:
        sys.exit(f'D8K sounds not recognised: {len(new)} new, {sum(ours)} old')
    first = ours.index(True)
    return head + ''.join(items[:first] + new + [b for b, o in zip(items[first:], ours[first:]) if not o])


def make_sound(text, radius, volume, tick, clunks='', front=False):
    head, items = blocks(text)
    out, count = [head], dict(rear=0, front=0, tick=0)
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
        elif inside and re.fullmatch(r'(b5lh|b5tl|b8rle)_(\d+|idle|start|start_hyb|shutdown)\.wav', wav):
            i = lines.index('[3d]')
            if lines[i + 2].strip() != REAR:
                sys.exit(f'{wav}: unexpected position {lines[i + 2]}')
            lines[i + 4] = f'{radius:g}'
            lines[vol] = f'{float(lines[vol]) * volume:g}'
            count['rear'] += 1
        elif wav == 'volvo_ticking.wav':
            lines = longer_ticking(b, tick).split('\n')
            count['tick'] += 1
        out.append('\n'.join(lines))
    if count['tick'] != 1 or count['rear'] < 15 or (front and count['front'] < 15):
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
    need = [veh / BASE / SCREEN, veh / BASE / DOORS, veh / BASE / ENGINE, veh / BASE / GEARS, veh / BASE / 'Script/Volvo/engine_hybrid.osc', veh / BASE / 'Script/Volvo/engine.osc',
            veh / BASE / 'Sound/Volvo/Volvo B5LH/B5LH_1200.wav', veh / BASE / 'Sound/Volvo/Volvo B5TL/B5TL_1200.wav']
    for b in (B5LH, B5TL, B8TL):
        need += [src / b['bus'], src / b['model'], src / 'Sound' / b['sound'], veh / BASE / f"Script/Gearbox/{b['gearbox']}.osc"]
    for f in need:
        if not f.is_file() or not any(f.read_bytes()[:4096]):
            sys.exit(f'missing or not finished downloading: {f}')
    screen = read(veh / BASE / SCREEN)
    clunks = gear_clunks(read(src / 'Sound' / B5LH['sound']))
    d8k = veh / D8K_SOUND
    d8k = d8k if d8k.is_file() and (d8k.parent / 'Volvo/Volvo B8RLE/B8RLE_1200.wav').is_file() else None
    print('B8TL engine sound:', 'D8K recordings from YC_Veiling' if d8k else 'YC_Veiling not found, using the B5TL recordings')
    made = {}
    engine, gears = d8k_constants(read(veh / BASE / ENGINE), read(veh / BASE / GEARS))
    made['script/patch/engine_d8k_constfile.txt'] = engine
    made['script/patch/zf_d8k_constfile.txt'] = gears
    made['script/patch/zf_d8k.osc'] = d8k_gearbox(read(veh / BASE / 'Script/Gearbox/ZF-Eco.osc'))
    made['script/patch/door_free.osc'] = free_doors(read(veh / BASE / DOORS))
    for v in VARIANTS.values():
        made[v.get('model', v['base']['model'])] = make_model(read(src / v['base']['model']), 'man_lever' in v['parts'])
    for name, v in VARIANTS.items():
        b = v['base']
        s = read(src / 'Sound' / b['sound'])
        if b is B8TL and d8k:
            s = d8k_engine(s, read(d8k))
        manual_diesel = b is not B5LH and 'man_lever' in v['parts']
        s, n = make_sound(s, a.radius, a.volume, v['tick'], clunks if manual_diesel else '', b is B5LH)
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
    for rel, data in {**gear_files(), **lever_files()}.items():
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
