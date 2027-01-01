#!/usr/bin/env python3
"""Check launcher log routing without running Director or using original data."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(executable, root):
    exe = root / executable.name
    shutil.copy2(executable, exe)
    ini = root / 'JOTOFix.ini'
    installer = root / 'JOTOFix_installer.log'
    runtime = root / 'JOTOFix.log'
    env = dict(os.environ, XDG_CURRENT_DESKTOP='private/path/never-record', XDG_SESSION_TYPE='testsession')

    def run(*args, success=False):
        result = subprocess.run([str(exe), *args], capture_output=True, cwd=root, env=env, timeout=30)
        assert result.returncode == (0 if success else 1), (args, result.stderr[-350:])
        assert b'[environment]' not in result.stdout
        assert b'private/path/never-record' not in result.stdout

    def read_log(path, action, code):
        text = path.read_text(encoding='utf-8')
        for marker in ('JOTOFix ', ' revision=', 'session_id=', f'action={action}\n',
                       '[environment]\n', 'os=', 'arch=', 'process_bits=64',
                       'logical_cpus_available=', 'memory_total_mib=', 'cpu_model=',
                       'session_type=testsession\n', '[events]\n'):
            assert marker in text, (path.name, marker)
        if os.name == 'nt':
            assert 'windows_runtime=' in text and 'os_build=' in text
        else:
            assert 'distribution=' in text and 'kernel=' in text
        assert 'private/path/never-record' not in text
        assert text.endswith(f'exit_code={code}\n')
        return text

    run('--version', success=True)
    run('--help', success=True)
    assert not ini.exists() and not installer.exists() and not runtime.exists()
    # No image: even failure during discovery must leave an installer log.
    run()
    assert ini.read_text() == '[JOTOFix]\nLog=0\n' and not runtime.exists()
    original = read_log(installer, 'automatic-install', 1)
    assert 'Place one ISO' in original and 'log_setting=0' in original
    (root / 'game').mkdir()
    run()
    assert not runtime.exists() and installer.read_text(encoding='utf-8') == original
    run('--log')
    trace = read_log(runtime, 'launch', 1)
    assert 'log_override=1' in trace and 'log_setting=0' in trace
    assert ini.read_text() == '[JOTOFix]\nLog=0\n'
    run('--verify')
    assert runtime.read_text(encoding='utf-8') == trace
    # A truncated Director 7 intro must be reported during verification,
    # without starting the engine or losing the original installation log.
    intro = root / 'game/joto/intro.dxr'
    intro.parent.mkdir()
    intro.write_bytes(bytes(21135))
    run('--log', '--verify')
    diagnostic = read_log(runtime, 'diagnostic', 1)
    assert 'en-v300:' in diagnostic
    assert 'joto/intro.dxr: expected regular file of 21136 bytes, found 21135' in diagnostic
    assert 'Starting native Director runtime' not in diagnostic
    assert installer.read_text(encoding='utf-8') == original
    # Preserve user settings, reset the runtime log only when requested.
    custom = b'[JOTOFix]\r\nFullscreen=0\r\nlog=1\r\n'
    ini.write_bytes(custom)
    run()
    trace = read_log(runtime, 'launch', 1)
    assert 'log_override=0' in trace and 'log_setting=1' in trace
    assert trace.count('session_id=') == 1 and ini.read_bytes() == custom
    ini.write_bytes(custom.replace(b'log=1', b'log=0'))
    run('--launch-only')
    run('--install-only', 'absent.iso')
    assert runtime.read_text(encoding='utf-8') == trace and installer.read_text(encoding='utf-8') == original
    print('Installation, failure capture, Log=0/1, --log, metadata and log preservation passed.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='JOTO logging ') as folder:
        check(Path(sys.argv[1]).resolve(), Path(folder))
