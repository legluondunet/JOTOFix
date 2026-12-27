#!/usr/bin/env python3
"""Source regression test: Lingo menu.enabled is authoritative in the active engine."""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
paths = (
    "engines/director/events.cpp",
    "engines/director/lingo/lingo-builtins.cpp",
    "engines/director/lingo/lingo-the.cpp",
    "graphics/macgui/macmenu.cpp",
    "graphics/macgui/macmenu.h",
    "graphics/macgui/macwindowmanager.cpp",
)
src = {p: (root / p).read_text() for p in paths}

def has(path, pattern):
    assert re.search(pattern, src[path], flags=re.S), f"Missing native menu path: {path}: {pattern}"

for name, data in src.items():
    for token in ("joto-save-policy.h", "JotoSavePolicy", "jotoSaveBlocked", "setJotoSaveBlocked",
                  "isJotoSaveAction", "markJotoSaveAction", "jotoBlockedSaveShortcut", "_jotoSaveActions"):
        assert token not in data, f"Unexpected independent Save policy: {name}: {token}"
assert not (root / "engines/director/joto-save-policy.h").exists()

header = "graphics/macgui/macmenu.h"
menu = "graphics/macgui/macmenu.cpp"
wm = "graphics/macgui/macwindowmanager.cpp"
the = "engines/director/lingo/lingo-the.cpp"
builtins = "engines/director/lingo/lingo-builtins.cpp"

has(header, r"bool isEnabled\(\) const\s*\{\s*return enabled;\s*\}")
has(menu, r"void MacMenu::setEnabled\([^)]*\)\s*\{\s*if \(menuItem\)\s*\{\s*menuItem->enabled = enabled;\s*_contentIsDirty = true;")
has(menu, r"bool MacMenu::getEnabled\([^)]*\)\s*\{\s*return menuItem \? menuItem->enabled : false;")
has(wm, r"void MacWindowManager::setMenuItemEnabled\([^)]*\).*?_menu->setEnabled\(menuItem, enabled\)")
has(the, r"case kTheEnabled:\s*(?:\{\s*const int enabled = d\.asInt\(\);\s*)?g_director->_wm->setMenuItemEnabled\(menuItem, (?:enabled|d.asInt\(\))\);")
has(the, r"case kTheEnabled:\s*d = g_director->_wm->getMenuItemEnabled\(menuItem\);")
has(menu, r"bool MacMenu::mouseRelease\([^)]*\).*?_items\[_activeItem\]->isEnabled\(\) && _menustack.back\(\)->items\[_activeSubItem\]->isEnabled\(\)")
has(menu, r"void MacMenu::getMenuShortCut\([^)]*\).*?_items\[i\]->isEnabled\(\).*?_items\[i\]->submenu->items\[j\]->isEnabled\(\)")
has(menu, r"getMenuShortCut\(key, menuItem, submenuItem\);\s*if \(menuItem < 0 \|\| submenuItem < 0\)\s*return false;")
has(builtins, r"void menuCommandsCallback\([^)]*\).*?queueInputEvent\(kEventMenuCallback, action\)")
print("PASS: native Lingo enabled writes/readback, pointer and shortcut dispatch, no independent Save policy")
