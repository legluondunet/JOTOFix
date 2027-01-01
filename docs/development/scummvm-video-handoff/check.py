#!/usr/bin/env python3
"""Compare the stock and patched Director presentation paths in a temporary tree."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PATCH = HERE / "director-video-handoff.patch"
FILES = (
    "director.h", "director.cpp", "graphics.cpp", "game-quirks.cpp",
    "channel.cpp", "castmember/digitalvideo.cpp", "transitions.cpp",
    "lingo/lingo.cpp", "lingo/lingo-builtins.cpp",
)


def extract(source, pattern):
    match = re.search(pattern, source, re.S)
    if not match:
        raise RuntimeError("Unexpected Director source layout for " + pattern)
    return match.group(0)


def method(source, name):
    return extract(source, r"(?m)^(?:static )?(?:void|bool) " + name + r"\([^\n]*\).*?\n\}")


def build(root, patched):
    dr = root / "engines/director"
    files = {f: (dr / f).read_text(encoding="utf-8") for f in FILES}
    graphics = files["graphics.cpp"]
    lingo = files["lingo/lingo.cpp"]
    video = files["castmember/digitalvideo.cpp"]
    main = files["director.cpp"]
    data = {
        "showing": method(files["channel.cpp"], "Channel::isShowing"),
        "draw": method(graphics, "DirectorEngine::draw"),
        "rate": method(video, "DigitalVideoCastMember::setMovieRate"),
        "modified": method(video, "DigitalVideoCastMember::isModified"),
        "periodic": extract(lingo, r"if \(_needsWindowDraw.*?g_system->updateScreen\(\);"),
        "frame": main.split("DT::renderPendingWindow();", 1)[1].split("while (!_windowsToForget", 1)[0],
        "members": "", "guard": "", "quirk": "", "registration": "",
    }
    stage = method(files["lingo/lingo-builtins.cpp"], "LB::b_updateStage")
    assert stage.index("movie->getWindow()->render();") < stage.index("g_director->draw();")
    if patched:
        header = files["director.h"]
        data["members"] = extract(header, r"bool _guardVideoHandoff = false;") + "\n" + extract(
            header, r"struct VideoHandoff \{.*?\} _videoHandoff;")
        data["guard"] = "\n".join(method(graphics, "DirectorEngine::" + name) for name in
                                  ("beginVideoHandoff", "cancelVideoHandoff", "shouldDeferVideoDraw"))
        quirks = files["game-quirks.cpp"]
        data["quirk"] = method(quirks, "quirkJewelsVideoHandoff")
        data["registration"] = extract(quirks, r'\{ "jewels1", [^\n]*&quirkJewelsVideoHandoff \},')
        transition = method(files["transitions.cpp"], "Window::playTransition")
        assert transition.index("cancelVideoHandoff(this)") < transition.index("t.type = transType;")
        assert main.index("cancelVideoHandoff(window)") < main.index("_windowList.remove_at(i)")
    source = (HERE / "renderer.cpp.in").read_text(encoding="utf-8")
    for marker, code in data.items():
        source = source.replace("@" + marker + "@", code)
    target = root / ("trial" if patched else "control")
    if os.name == "nt":
        target = target.with_suffix(".exe")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-DPATCHED=" + str(int(patched)), "-x", "c++", "-", "-o", str(target)],
                   check=True, text=True, input=source)
    subprocess.run([str(target)], check=True)


def check(stock):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name in FILES:
            path = Path("engines/director") / name
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stock / path, root / path)
        build(root, False)
        for flags in (["--check"], [], ["--reverse", "--check"]):
            subprocess.run(["git", "apply", "--whitespace=error-all", *flags, str(PATCH)],
                           cwd=root, check=True)
        build(root, True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 check.py /path/to/clean/scummvm")
    check(Path(sys.argv[1]))
