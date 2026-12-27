#!/usr/bin/env python3
"""Source-level test of the temporary #17547 experiment, not an engine build."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("engines/director/lingo/lingo-events.cpp")
source = path.read_text()
begin = source.index("static unsigned parseLegacyEventPatchMask")
end = source.index("struct EventHandlerType", begin)
helpers = source[begin:end]

# Verify the production dispatch locations still use the same native guards
# and preserve the original eligible-state calculation and restore path.
assert source.count("legacyInputTrialShouldDefer(nativeBusy,") == 2
assert source.count("legacyWindowTrialShouldSync(eligible, eventTrialMask)") == 2
assert source.count("if (syncState)\n\t\t_lingo->switchStateFromWindow();") == 2
assert source.count("if (syncState)\n\t\t\t_lingo->switchStateFromWindow();") == 2
assert "const bool nativeBusy = !_lingo->_state->callstack.empty() || _lingo->_currentInputEvent.type != VOIDSYM;" in source
assert "const bool nativeBusy = _currentInputEvent.type != VOIDSYM;" in source
assert source.count("const bool eligible = crossWindow &&") == 2
assert source.count("if (!nativeBusy && _executionDepth != 0)") == 1
assert source.count("if (!nativeBusy && _lingo->_executionDepth != 0)") == 1

harness = r"""
#include <cassert>
#include <cstdlib>
#include <cstdarg>
#include <cstdio>
static void warning(const char *format, ...) {
    va_list args;
    va_start(args, format);
    vfprintf(stdout, format, args);
    va_end(args);
    puts("");
}
""" + helpers + r"""
int main(int argc, char **argv) {
    assert(argc == 2);
    for (unsigned m=0; m<4; ++m) {
        char value[] = {static_cast<char>('0'+m), 0};
        assert(parseLegacyEventPatchMask(value) == m);
        for (bool busy : {false,true})
            for (unsigned depth : {0u,1u,2u,17u,999u}) {
                // In modes with 0001 active this is the validated condition.
                // With it inactive it is the original ScummVM native guard.
                bool expected = (m & 1u) ? (depth != 0 || busy) : busy;
                assert(legacyInputTrialShouldDefer(busy, depth, m) == expected);
            }
        for (bool eligible : {false,true}) {
            bool expected = (m & 2u) ? eligible : false;
            assert(legacyWindowTrialShouldSync(eligible, m) == expected);
        }
    }
    for (const char *v : {nullptr, "", "4", "-1", "10", " 0", "0 ", "test"})
        assert(parseLegacyEventPatchMask(v) == 3);
    const unsigned selected = legacyEventPatchMask();
    assert(selected == static_cast<unsigned>(std::atoi(argv[1])));
    assert(legacyEventPatchMask() == selected);
    unsigned count=0;
    for (unsigned i=0; i<10; ++i)
        traceLegacyEventOpportunity("test", "synthetic", count, true);
    assert(count==10);
}
"""
# Required by the initializer-list loops in the extracted harness.
harness = "#include <initializer_list>\n" + harness
# nullptr must use the same pointer type for initializer-list deduction.
harness = harness.replace('{nullptr, "",', '{static_cast<const char *>(nullptr), "",')
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    cpp = root / "trial.cpp"
    cpp.write_text(harness)
    exe = root / ("trial.exe" if os.name == "nt" else "trial")
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(exe)], check=True)
    for value, expected in [(None, 3), ("0", 0), ("1", 1), ("2", 2), ("3", 3), ("invalid", 3)]:
        env = os.environ.copy()
        env.pop("JOTOFIX_EVENT_PATCHES", None)
        if value is not None:
            env["JOTOFIX_EVENT_PATCHES"] = value
        result = subprocess.run([str(exe), str(expected)], env=env, text=True, capture_output=True, check=True).stdout
        assert result.count("JOTOFix event trial: mask=") == 1
        assert f"mask={expected} patch0001={expected & 1} patch0002={(expected >> 1) & 1}" in result
        assert [int(line.split("opportunities=")[1].split()[0]) for line in result.splitlines() if "opportunities=" in line] == [1,2,4,8]
        print(f"PASS: environment {value!r} maps to {expected}; decisions and sampling verified")
print("PASS: extracted trial code and dispatch wiring")
