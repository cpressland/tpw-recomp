"""The whole game, headless: the intros, the lobby, and Lost Kingdom open.

Scripted input steers it (at seconds from the start, 1024x768): Escape past
the two intros, a click on Lost Kingdom in the lobby, two on the button that
opens the park. Passes if the host ran until its watchdog with no fault and
no import missing, all the input reached it, the park's own fonts loaded,
and the park's pictures are pictures, and change (the visitors walk).

The game runs on a copy of GAME (an APFS clone, or a reflink, where it can
be), as it writes to its folder: its saves, and --resolution's file. Takes
four and a half minutes, and needs the lifted game, so it runs here, not
in CI.

    python3 -I tools/test/smoke.py BUILD/tpw GAME [--keep DIR] [--renderer NAME]
"""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

INPUT = ['--key', '0x1B@8', '--key', '0x1B@14', '--click', '660,57@70', '--click', '73,589@105', '--click', '73,589@112']
WATCHDOG, FIRST, EVERY = 270, 130, 25          # seconds: the run, the first picture, and the next ones


def copy(src, dst):
    how = ['-Rc'] if sys.platform == 'darwin' else ['-R', '--reflink=auto']
    if subprocess.run(['cp', *how, src, dst], stderr=subprocess.DEVNULL).returncode:
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst)


def picture(path):
    """A 24-bit BMP, thinned: every 4th pixel of every 4th row."""
    with open(path, 'rb') as f:
        b = f.read()
    at, w, h = struct.unpack_from('<I', b, 10)[0], *struct.unpack_from('<ii', b, 18)
    row = (w * 3 + 3) & ~3
    return [b[at + y * row + x:at + y * row + x + 3] for y in range(0, h, 4) for x in range(0, w * 3, 12)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('host')
    ap.add_argument('game')
    ap.add_argument('--keep', help='leave the log and the pictures here')
    ap.add_argument('--renderer', help="the host's --renderer")
    ap.add_argument('--no-input', action='store_true', help='press nothing: the test must then fail')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as t:
        out = os.path.abspath(a.keep or t)
        os.makedirs(out, exist_ok=True)
        for n in os.listdir(out):
            if re.fullmatch(r'shot_\d+\.bmp|run\.log', n):
                os.remove(os.path.join(out, n))
        game = os.path.join(t, 'game')
        copy(os.path.abspath(a.game), game)
        cmd = [os.path.abspath(a.host), '--game', game, '--run', '--headless', '--mute', '--resolution', '1024x768',
               '--watchdog', str(WATCHDOG), '--shot', os.path.join(out, 'shot.bmp'),
               '--shot-after', str(FIRST), '--shot-every', str(EVERY)]
        cmd += [] if a.no_input else INPUT
        cmd += ['--renderer', a.renderer] if a.renderer else []
        with open(os.path.join(out, 'run.log'), 'w') as log:
            code = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=WATCHDOG + 120).returncode
        with open(os.path.join(out, 'run.log'), errors='replace') as f:
            log = f.read()
        shots = sorted((n for n in os.listdir(out) if re.fullmatch(r'shot_\d+\.bmp', n)), key=lambda n: int(n[5:-4]))
        pics = [picture(os.path.join(out, n)) for n in shots]
    moved = [sum(p != q for p, q in zip(x, y)) / len(x) for x, y in zip(pics, pics[1:])]
    colours = [len(set(p)) for p in pics]
    checks = [
        (f'ran until the watchdog (exit {code})', code == 4),
        ('no fault', '=== fault' not in log),
        ('no import missing', ' 0 unresolved' in log and ' 0 imports not implemented' in log),
        ('no indirect call to code not lifted', 'unresolved' not in log.replace(' 0 unresolved', '')),
        ('all the input reached the game', log.count('[input]') == len(INPUT) // 2),
        ("the park's own fonts loaded", 'EGGITAOE' in log),
        (f'the park is drawn ({min(colours, default=0)} colours or more)', len(pics) >= 5 and min(colours) > 1000),
        (f'the park moves ({", ".join(f"{100 * m:.0f}%" for m in moved)} changed)', len(moved) >= 4 and min(moved) > 0.02),
    ]
    for name, ok in checks:
        print(('ok    ' if ok else 'FAIL  ') + name)
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == '__main__':
    sys.exit(main())
