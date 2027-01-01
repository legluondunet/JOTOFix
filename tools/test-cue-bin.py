#!/usr/bin/env python3
"""Exercise the packaged installer with a generated ISO9660 tree, without CD assets."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

BLOCK = 2048
SECTORS = 320342
ROOT = Path(__file__).resolve().parents[1]
CUE = ('CATALOG 0000000000000\r\nFILE "JEWELSCD.bin" BINARY\r\n'
       '  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n')


def both(n):
    return struct.pack("<I", n) + struct.pack(">I", n)


def record(name, lba, size, directory):
    r = bytearray(33 + len(name) + (len(name) % 2 == 0))
    r[0] = len(r)
    r[2:10] = both(lba)
    r[10:18] = both(size)
    r[25] = 2 if directory else 0
    r[28:32] = b'\1\0\0\1'
    r[32] = len(name)
    r[33:33 + len(name)] = name
    return r


def metadata(edition):
    # Reserve eight sectors per directory, laying files out after metadata.
    inventory = (ROOT / f'data/{edition}-inventory.tsv').read_text(encoding='utf-8')
    dirs = {(): 20}
    files = []
    for line in inventory.splitlines():
        name, size = line.split('\t')
        path = tuple(name.upper().split('/'))
        for i in range(1, len(path)):
            dirs.setdefault(path[:i], 20 + 8 * len(dirs))
        files.append((path, int(size)))
    if edition == "de-windows":
        # Macintosh resource forks have the same names as the Windows data.
        files.extend([
            (("CIPHER", "NAVLOAD.DXR"), 531),
            (("CIPHER", "STAGE", "MOVIEIDX.XOBJ"), 17787),
            (("VERSION.TXT",), 332),
        ])
    if edition == "en-v300":
        # Reproduce the alternate extents and extra launcher on the hybrid CD.
        # Insert them first so picking the first matching name fails the test.
        files[:0] = [
            (("JOTO", "INTRO.MOV"), 10318),
            (("PUZZLEMAP.BMP",), 2670),
            (("VERSION.TXT",), 332),
            (("XTRAS", "FILEXTRA"), 17683),
            (("LAUNCHJEWELS.EXE",), 2028892),
        ]
    first = 20 + 8 * len(dirs)
    image = bytearray(first * BLOCK)
    directory = lambda name, path: record(name, dirs[path], 8 * BLOCK, True)
    pvd = memoryview(image)[16 * BLOCK:17 * BLOCK]
    pvd[:7] = b'\1CD001\1'
    pvd[80:88] = both(SECTORS)
    pvd[128:132] = b'\0\10\10\0'
    pvd[156:190] = directory(b'\0', ())
    image[17 * BLOCK:17 * BLOCK + 7] = b'\xffCD001\1'
    records = {p: [directory(b'\0', p), directory(b'\1', p[:-1])] for p in dirs}
    for path in dirs:
        if path:
            records[path[:-1]].append(directory(path[-1].encode(), path))
    sector = first
    for path, size in files:
        records[path[:-1]].append(record((path[-1] + ';1').encode(), sector, size, False))
        sector += (size + BLOCK - 1) // BLOCK
    assert sector <= SECTORS
    for path, entries in records.items():
        start = pos = dirs[path] * BLOCK
        for r in entries:
            if pos % BLOCK + len(r) > BLOCK:
                pos += BLOCK - pos % BLOCK
            image[pos:pos + len(r)] = r
            pos += len(r)
        assert pos <= start + 8 * BLOCK
    return image


def check(executable, temp, edition, count, sample_path, sample_size):
    exe = temp / executable.name
    shutil.copy2(executable, exe)
    cue = temp / 'JEWELSCD.cue'
    cue.write_bytes(CUE.encode())
    image = metadata(edition)
    with (temp / 'JEWELSCD.bin').open('wb') as f:
        header = b'\0' + b'\xff' * 10 + b'\0\0\0\0\1'
        for pos in range(0, len(image), BLOCK):
            f.write(header + image[pos:pos + BLOCK] + bytes(288))
        # Unpopulated file sectors are deliberately invalid. A real extraction
        # must fail and clean its staging directory before starting the game.
        f.truncate(SECTORS * 2352)

    installer = temp / 'JOTOFix_installer.log'
    runtime = temp / 'JOTOFix.log'

    def run(*args, success=True, installing=False):
        flags = [] if installing else ['--log']
        result = subprocess.run([str(exe), *flags, *args], cwd=temp, capture_output=True, timeout=120)
        log = (installer if installing else runtime).read_text(encoding='utf-8')
        if (result.returncode == 0) != success:
            raise RuntimeError(log[-1500:])
        return log

    for source in (cue.name, 'JEWELSCD.bin'):
        log = run('--plan-install', source)
        for marker in (f'edition={edition}', f'selected_files={count}', 'logical_bytes=656060416', 'result=plan_ok'):
            assert marker in log, log[:500]
    assert f'Edition: {edition}' in run('--inspect-iso', cue.name)
    diagnostic = runtime.read_bytes()
    assert not installer.exists()
    assert 'invalid CD sync pattern' in run(success=False, installing=True)
    assert runtime.read_bytes() == diagnostic
    assert not (temp / 'game').exists() and not (temp / 'game.installing').exists()
    assert not list(temp.glob('*.iso'))
    iso = temp / 'control.iso'
    with iso.open('wb') as f:
        f.write(image)
        f.truncate(SECTORS * BLOCK)
    assert 'Multiple ISO/CUE' in run(success=False, installing=True)
    assert f'edition={edition}' in run('--plan-install', iso.name)
    iso.unlink()

    # Replace the invalid sectors with a uniform test pattern. Headers and
    # trailers are different, so a misplaced read also fails the content check.
    block = header + b'Z' * BLOCK + bytes(288)
    remaining = SECTORS - len(image) // BLOCK
    with (temp / 'JEWELSCD.bin').open('r+b') as f:
        f.seek(len(image) // BLOCK * 2352)
        chunk = block * 512
        for _ in range(remaining // 512):
            f.write(chunk)
        f.write(block * (remaining % 512))
    runtime.unlink()
    install_log = run('--install-only', cue.name, installing=True)
    assert 'result=install_ok' in install_log and 'action=install-only' in install_log
    assert 'log_setting=0' in install_log and '[environment]' in install_log
    assert 'verified_files=' not in install_log and install_log.endswith('exit_code=0\n')
    assert not runtime.exists()
    subprocess.run([str(exe), '--verify'], cwd=temp, capture_output=True, check=True, timeout=60)
    assert not runtime.exists()
    assert not list(temp.glob('*.iso'))
    log = run('--verify')
    assert f'verified_files={count}' in log and f'edition={edition}' in log
    if edition == 'de-windows':
        assert 'cd_version_text=' + 'Z' * 35 in log
        assert 'cd_version_text=' + 'Z' * 35 in install_log
        assert (temp / 'game/cipher/stage/movieidx.xobj').stat().st_size == 0
    if edition == 'en-v300':
        game = temp / 'game'
        for report in (log, install_log):
            assert 'cd_version_text=' + 'Z' * 26 + '\n' in report
        assert (game / 'jewels.exe').stat().st_size == 2023828
        assert (game / 'joto/intro.mov').stat().st_size == 21708725
        assert (game / 'joto/shared.cxt').stat().st_size == 2003461
        assert (game / 'joto/puz13_vid/houses etc/p13_h01.mov').stat().st_size == 548895
        assert (game / 'puzzlemap.bmp').stat().st_size == 607238
        assert (game / 'xtras/filextra').stat().st_size == 21083
        assert not (game / 'launchjewels.exe').exists()
        assert not (game / 'cipher').exists()
    with (temp / 'game' / sample_path).open('rb') as f:
        assert f.read() == b'Z' * sample_size
    assert 'Refusing to overwrite' in run('--install-only', cue.name, success=False)
    assert installer.read_text(encoding='utf-8') == install_log
    print(f'{edition} ISO, CUE/BIN, automatic selection, cleanup, extraction and verification passed.')


if __name__ == '__main__':
    for profile in [('en-v201', 182, 'cipher/navload.dxr', 405042),
                    ('de-windows', 189, 'cipher/navload.dxr', 405236),
                    ('en-v300', 373, 'joto/intro.dxr', 21136)]:
        with tempfile.TemporaryDirectory(prefix='JOTO CD ') as tmp:
            check(Path(sys.argv[1]).resolve(), Path(tmp), *profile)
