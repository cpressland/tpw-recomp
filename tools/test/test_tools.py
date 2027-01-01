"""Tests of the tools that need no game files: made-up inputs (fixtures.py),
laid out as the real ones are.

    PCRECOMP=../pcrecomp .venv/bin/python -I tools/test/test_tools.py
"""
import argparse
import json
import os
import random
import struct
import sys
import tempfile
import unittest

import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _d in ('disc', 'gen', 'install', 'safedisc'):
    sys.path.insert(0, os.path.join(REPO, 'tools', _d))
sys.path.insert(0, HERE)

import cab  # noqa: E402
import cdrom  # noqa: E402
import data_code_ptrs  # noqa: E402
import fixtures  # noqa: E402
import install  # noqa: E402
import iso  # noqa: E402
import weak  # noqa: E402
import won_stubs  # noqa: E402

# ---- what every recomp's repository has -------------------------------------

class Lock(unittest.TestCase):
    """app/pcrecomp.lock, read as the release and CI scripts read it."""

    def test_lock(self):
        with open(os.path.join(REPO, 'app', 'pcrecomp.lock')) as f:
            rows = [line.rstrip('\n') for line in f if not line.startswith('#') and line.strip()]
        self.assertEqual([r.split('=')[0] for r in rows], ['repository', 'ref'])
        self.assertRegex(rows[0], r'^repository=[\w.-]+/[\w.-]+$')
        self.assertRegex(rows[1], r'^ref=[0-9a-f]{40}$')        # a commit, never a branch: builds repeat


class Iso(unittest.TestCase):
    FILES = {'Autorun/english.tre': b'tree' * 700, 'Data/Long name, mixed Case.txt': b'x' * 5000,
             'Data/deep/er/file.bin': bytes(range(256)) * 9, 'readme.txt': b'', 'Empty/': b''}

    def test_joliet(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.iso')
            fixtures.make_iso(p, self.FILES)
            out, seen = os.path.join(t, 'out'), []
            self.assertEqual(iso.extract(p, out, lambda done, total: seen.append((done, total))), 4)
            for name, data in self.FILES.items():
                if name.endswith('/'):
                    self.assertTrue(os.path.isdir(os.path.join(out, name)))
                    continue
                with open(os.path.join(out, name), 'rb') as f:
                    self.assertEqual(f.read(), data, name)
            total = sum(map(len, self.FILES.values()))
            self.assertEqual(seen[-1], (total, total))
            self.assertEqual(os.path.getmtime(os.path.join(out, 'readme.txt')), 953897400)   # 24 March 2000, 12:30 at GMT+1

    def test_plain_names(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.iso')
            fixtures.make_iso(p, {'Data/file.txt': b'1'}, joliet=False)
            self.assertEqual([e[0] for e in iso.files(p)], ['DATA/', 'DATA/FILE.TXT'])

    def test_folder_of_many_sectors(self):
        files = {f'many/a file with quite a long name {i:03}.dat': bytes([i]) for i in range(100)}
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.iso')
            fixtures.make_iso(p, files)
            self.assertEqual({e[0] for e in iso.files(p)}, set(files) | {'many/'})

    def test_truncated_and_not_an_iso(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.iso')
            fixtures.make_iso(p, {'a.bin': b'1' * 9000}, joliet=False)
            lba = iso.files(p)[0][1]
            os.truncate(p, (lba + 1) * 2048)
            with self.assertRaises((SystemExit, ValueError)):
                iso.extract(p, os.path.join(t, 'out'))
            with open(p, 'wb') as f:
                f.write(b'\0' * 2048 * 40)
            with self.assertRaises((SystemExit, ValueError)):
                iso.files(p)


class Cab(unittest.TestCase):
    FILES = {'a.txt': b'hello', 'Data\\big.bin': random.Random(1).randbytes(50000) + b'again' * 9000,
             'far.bin': random.Random(4).randbytes(20000) * 4, 'empty': b''}

    def test_stored_and_mszip_after_a_program(self):
        for kind in (0, 1):
            blob = b'MZ' + b'a self-extractor, saying MSCF\0\0\0\0 itself' * 20 + fixtures.make_cab(self.FILES, kind)
            self.assertEqual(dict(cab.files(blob)), {n.replace('\\', '/'): d for n, d in self.FILES.items()})

    def test_bad_cabinets(self):
        good = fixtures.make_cab({'a.txt': b'hello' * 1000})
        for blob in (b'MZ' + good[2:], good[:-20], good.replace(b'CK', b'XX')):
            with self.assertRaises(SystemExit):
                list(cab.files(blob))
        with self.assertRaises(SystemExit):                          # one of a set
            list(cab.files(fixtures.make_cab_pair(('a', b'1' * 9), ('b', b'2' * 9), ('c', b'3' * 9))[0]))


class WonStubs(unittest.TestCase):
    """What a stubbed method pops: wrong, and the game's stack is."""

    def test_from_the_name(self):
        for name, n in (('?Close@Chat@@QAEXXZ', 0), ('?Send@Chat@@QAEHPBDH@Z', 8),
                        ('?Move@Chat@@QAEXN_N@Z', 12), ('?Get@Chat@@QAEPADH@Z', 4),
                        ('?Hook@Chat@@QAEXP6AXH@ZPAX@Z', 8)):
            self.assertEqual(won_stubs.mangled_arg_bytes(name), n, name)

    def test_from_the_code(self):
        class Pe:
            """push ebp; ret 8 at 0; a jmp to it at 0x10; ret at 0x20; jmp eax at 0x30."""
            class OPTIONAL_HEADER:
                ImageBase = 0x10000000

            @staticmethod
            def get_memory_mapped_image():
                code = bytearray(b'\xcc' * 0x40)
                code[0:4] = b'\x55\xc2\x08\x00'
                code[0x10:0x15] = b'\xe9' + struct.pack('<i', -0x15)
                code[0x20] = 0xC3
                code[0x30:0x32] = b'\xff\xe0'
                return bytes(code)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.assertEqual([won_stubs.ret_bytes(md, Pe, rva) for rva in (0, 0x10, 0x20, 0x30)], [8, 8, 0, None])


class CdRom(unittest.TestCase):
    """The drive tools/safedisc answers for."""

    class Emu:
        class os:
            weak, ms = {'weak': {3}}, 0

        def __init__(self):
            self.written = {}

        def write(self, at, data):
            self.written[at] = data

    def read10(self, lba, count):
        cdb = struct.pack('>BBIBHB', 0x28, 0, lba, 0, count, 0)
        inb = struct.pack('<HBBBBBBB3xIIII', 0x2C, 0, 0, 0, 0, 10, 18, 1, count * 2048, 10, 0x5000, 0x2C)
        emu = self.Emu()
        out, ok = self.drive.pass_through(emu, cdrom.IOCTL_SCSI_PASS_THROUGH_DIRECT, inb + cdb.ljust(16, b'\0'), 0x40)
        self.assertEqual(ok, 1)
        return out, emu

    def test_drive(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.iso')
            with open(p, 'wb') as f:
                f.write(b''.join(bytes([i]) * 2048 for i in range(8)))
            self.drive = cdrom.CdDrive(p, log=lambda *a: None)
            try:
                out, emu = self.read10(2, 2)
                self.assertEqual((out[2], emu.written), (0, {0x5000: b'\2' * 2048 + b'\3' * 2048}))
                self.assertEqual(emu.os.ms, weak.WEAK_READ_MS)       # sector 3 is a weak one
                out, emu = self.read10(7, 2)                         # past the end: check condition, no data
                self.assertEqual((out[2], out[0x2C + 2], out[0x2C + 12], emu.written), (2, 5, 0x21, {}))
                self.assertEqual(cdrom.CdDrive.msf(0), (0, 2, 0))
                toc = self.drive.toc()
                self.assertEqual(struct.unpack('>H', toc[:2])[0], len(toc) - 2)
            finally:
                self.drive.f.close()


@unittest.skipUnless(os.environ.get('PCRECOMP'), 'the lift driver needs pcrecomp: set PCRECOMP')
class Patches(unittest.TestCase):
    """run_lift.py's own C, put after the instruction it names."""
    BODY = 'void f(void) {\n    a = 1; /* 0x00401000: mov */\n    b = 2; /* 0x00401005: mov */\n}\n'

    def test_apply(self):
        sys.path.insert(0, REPO)
        import run_lift
        self.assertEqual(run_lift.apply_patches(self.BODY, {0x401000: 'x();', 0x409999: 'never();'}),
                         self.BODY.replace('1000: mov */\n', '1000: mov */\n    x();\n'))
        self.assertEqual(run_lift.apply_patches(self.BODY, {0x401005: '@replace:y();'}),
                         self.BODY.replace('b = 2; /* 0x00401005: mov */', 'y();'))


class Sync(unittest.TestCase):
    """The installer's copy of the sources: a rebuild hangs on what it touches."""

    @staticmethod
    def write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)

    def test_sync(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = os.path.join(t, 'a'), os.path.join(t, 'b')
            self.write(os.path.join(a, 'src', 'x.c'), b'1')
            self.write(os.path.join(a, 'src', 'sub', 'y.c'), b'2')
            self.write(os.path.join(a, 'src', '__pycache__', 'z.pyc'), b'3')
            self.write(os.path.join(a, 'one.txt'), b'4')
            rels = ['src', 'one.txt', 'not there']
            self.assertEqual(install.sync(a, rels, b), 3)
            self.assertFalse(os.path.exists(os.path.join(b, 'src', '__pycache__')))
            kept = os.path.join(b, 'src', 'x.c')
            os.utime(kept, (1000, 1000))
            os.utime(os.path.join(a, 'src', 'x.c'), (2000, 2000))
            self.assertEqual(install.sync(a, rels, b), 0)           # the same bytes: not written
            self.assertEqual(os.path.getmtime(kept), 1000)
            self.write(os.path.join(a, 'src', 'x.c'), b'changed')
            os.remove(os.path.join(a, 'src', 'sub', 'y.c'))
            self.assertEqual(install.sync(a, rels, b), 2)           # one written, one taken away
            with open(kept, 'rb') as f:
                self.assertEqual(f.read(), b'changed')
            self.assertFalse(os.path.exists(os.path.join(b, 'src', 'sub', 'y.c')))
            self.write(os.path.join(a, 'src', 'x.c'), b'CHANGED')   # the same size and time, other bytes
            for d in (a, b):
                os.utime(os.path.join(d, 'src', 'x.c'), (3000, 3000))
            self.assertEqual(install.sync(a, rels, b), 1)

    def test_tree_hash(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'src', 'x.c')
            self.write(p, b'a\nb\n')
            h = install.tree_hash(os.path.join(t, 'src'))
            self.write(p, b'a\r\nb\r\n')                            # line ends do not count
            self.write(os.path.join(t, 'src', '.DS_Store'), b'x')
            self.assertEqual(install.tree_hash(os.path.join(t, 'src')), h)
            self.write(p, b'a\nc\n')
            self.assertNotEqual(install.tree_hash(os.path.join(t, 'src')), h)
            os.rename(p, os.path.join(t, 'src', 'y.c'))
            self.assertNotEqual(install.tree_hash(os.path.join(t, 'src')), h)

    def test_md5(self):
        with tempfile.TemporaryDirectory() as t:
            p, seen = os.path.join(t, 'x'), []
            self.write(p, b'abc')
            self.assertEqual(install.md5(p, seen.append), '900150983cd24fb0d6963f7d28e17f72')
            self.assertEqual(seen, [1.0])

    def test_game_dir(self):
        """--game-dir: a 2.0 tp.exe only, its saves kept, its own display settings not."""
        with tempfile.TemporaryDirectory() as t:
            src, dest = os.path.join(t, 'src'), os.path.join(t, 'dest')
            exe = lambda stamp: struct.pack('<60xI4s4xI', 64, b'PE', stamp)
            for name, data in (('tp.exe', exe(0x63732172)), ('dialog.tcf', b'1'), ('save/a', b'theirs')):
                self.write(os.path.join(src, name), data)
            os.makedirs(os.path.join(t, 'pc', 'runtime', 'win32hle'))
            a = argparse.Namespace(dest=dest, pcrecomp=os.path.join(t, 'pc'), sdl_frameworks=None, game_dir=src)
            install.Install(a).copy_game()
            self.assertEqual(sorted(os.listdir(os.path.join(dest, 'game'))), ['TP.EXE', 'save'])
            self.write(os.path.join(dest, 'game', 'save', 'a'), b'ours')
            install.Install(a).copy_game()                          # again: the saves made since stay
            with open(os.path.join(dest, 'game', 'save', 'a'), 'rb') as f:
                self.assertEqual(f.read(), b'ours')
            self.write(os.path.join(src, 'tp.exe'), exe(0x38000000))
            with self.assertRaises(install.Failed):
                install.Install(a).copy_game()


BASE = 0x10000000


class DataCodePtrs(unittest.TestCase):
    def seeds(self, code, data, known):
        with tempfile.TemporaryDirectory() as t:
            dll, cat, out = (os.path.join(t, n) for n in ('a.dll', 'f.json', 's.json'))
            fixtures.make_pe(dll, BASE, [('.text', code, fixtures.CODE), ('.data', data, fixtures.DATA)])
            with open(cat, 'w') as f:
                json.dump({'functions': [{'address': a, 'end': b} for a, b in known]}, f)
            data_code_ptrs.main(dll, cat, out)
            with open(out) as f:
                return {s['address'] for s in json.load(f)}

    def test_pointers_in_data(self):
        text = BASE + 0x1000
        code = bytearray(b'\x55' * 0x100)
        code[0x3F] = code[0x4F] = code[0x5F] = 0xC3                # 0x40, 0x50 and 0x60 follow a ret
        rows = [0, text + 0x40, 0, text + 0x48, 0, text + 0x10, 0]  # a function; mid-function; already known
        got = self.seeds(bytes(code), struct.pack(f'<{len(rows)}I', *rows), [(text + 0x10, text + 0x20)])
        self.assertEqual(got, {text + 0x40})

    def test_renderer_tables(self):
        """cseg's own tables name its span fillers, at any address."""
        base = 0x00400000
        with tempfile.TemporaryDirectory() as t:
            exe, cat, out = (os.path.join(t, n) for n in ('a.exe', 'f.json', 's.json'))
            code = b'\x55' * 0x40 + struct.pack('<3I', base + 0x1013, base + 0x1027, 0x12345678)
            fixtures.make_pe(exe, base, [('cseg', code, fixtures.CODE)])
            with open(cat, 'w') as f:
                json.dump({'functions': []}, f)
            data_code_ptrs.main(exe, cat, out)
            with open(out) as f:
                self.assertEqual([s['address'] for s in json.load(f)], [base + 0x1013, base + 0x1027])


if __name__ == '__main__':
    unittest.main()
