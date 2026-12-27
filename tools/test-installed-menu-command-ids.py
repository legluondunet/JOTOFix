#!/usr/bin/env python3
"""Source regression: exercise real menu parser and Lingo row serialization.

Compile extracted production C++ against minimal stand-ins for the menu/string
containers. This is not a full Director runtime or a game-data test.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
lingo = (root / "engines/director/lingo/lingo-builtins.cpp").read_text()
mac = (root / "graphics/macgui/macmenu.cpp").read_text()

def section(s, start, end):
    return s[s.index(start):s.index(end, s.index(start))]

install = section(lingo, "void LB::b_installMenu(", "void LB::b_label(")
parser = section(mac, "void MacMenu::appendMenu(", "const Font *MacMenu::getMenuFont(")
callback = section(lingo, "void menuCommandsCallback(", "void LB::b_installMenu(")
# Extract the actual serialization expressions, not a second implementation.
with_script = re.search(r'submenuText \+= Common::String::format\("\[%d\];", commandId\);', install).group()
without_script = re.search(r"submenuText \+= (?:';'|\"\[0\];\");", install).group()
# Validate the actual generated row IDs before asserting the dispatch policy.
test = r'''
#include <cassert>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <iostream>
using uint = unsigned int;
using uint8 = unsigned char;
namespace Common {
class String {
    std::string v;
public:
    static constexpr size_t npos = std::string::npos;
    String() = default;
    String(const char *s) : v(s ? s : "") {}
    String(const char *s, size_t n) : v(s,n) {}
    String(const char *start, const char *end) : v(start,end) {}
    const char *c_str() const { return v.c_str(); }
    size_t size() const { return v.size(); }
    char lastChar() const { return v.empty() ? 0 : v.back(); }
    char operator[](size_t i) const { return v[i]; }
    void deleteLastChar() { v.pop_back(); }
    void deleteChar(size_t i) { v.erase(i,1); }
    bool hasPrefix(const char *s) const { return v.rfind(s,0)==0; }
    void trim() {
        auto a=v.find_first_not_of(" \t");
        if(a==npos){v.clear();return;} v=v.substr(a,v.find_last_not_of(" \t")-a+1);
    }
    String substr(size_t a, size_t b) const { return String(v.substr(a,b).c_str()); }
    String &operator+=(char s) { v+=s; return *this; }
    String &operator+=(const String &s) { v+=s.v; return *this; }
    bool operator==(const char *s) const { return v==s; }
    void clear(){v.clear();}
    static String format(const char *fmt,int n){char b[64];std::snprintf(b,sizeof(b),fmt,n);return b;}
};
}
enum { kMacFontBold=1,kMacFontItalic=2,kMacFontUnderline=4,kMacFontOutline=8,
       kMacFontShadow=16,kMacFontCondense=32,kMacFontExtend=64 };
void error(const char *, ...) { std::abort(); }
struct MacMenuSubMenu;
struct MacMenuItem {
    Common::String text; int action, style; char shortcut; int shortcutPos;
    bool enabled, checked; MacMenuSubMenu *submenu=nullptr;
};
struct MacMenuSubMenu { std::vector<MacMenuItem*> items; ~MacMenuSubMenu(){for(auto p:items)delete p;} };
struct MacMenu {
    bool _jotoMenuStyleConfigured=false;
    MacMenuItem top{"Top",0,0,0,-1,true,false,nullptr};
    void appendMenu(MacMenuSubMenu *, const Common::String &, int);
    void addMenuItem(MacMenuSubMenu *submenu, const Common::String &text,
        int action, int style=0, char shortcut=0,bool enabled=true,bool checked=false){
        submenu->items.push_back(new MacMenuItem{text,action,style,shortcut,-1,enabled,checked,nullptr});
    }
    int numberOfMenus(){return 1;}
    MacMenuItem *getMenuItem(int){return &top;}
};
namespace Graphics { using ::MacMenuItem; }
namespace Joto { bool menuShortcutKeySupported(unsigned int key){return key>=0x20 && key<=0x7e;} }
constexpr int kEventScript=1;
struct Archive {
    bool getScriptContext(int,int id){return id==100||id==101||id==102;}
};
'''
test += parser
test += '''
void appendRow(Common::String &submenuText, const char *label, int commandId) {
    submenuText += label;
    if (commandId) { ''' + with_script + ''' }
    else { ''' + without_script + ''' }
}
'''
# The postprocessing block is extracted only if present; baseline gets the
# equivalent legacy block, then fails on the actual inherited ID assertion.
if "// A Lingo accelerator must belong" in install:
    filter_code = section(install, "\tfor (int i = 0; i < menu->numberOfMenus();", "\n\tif (jotoMenu) {")
else:
    filter_code = section(install, "\tif (jotoMenu) {\n\t\t// Do not advertise", '\n\t\tdebug("JOTOFix menu: game installed') + "\n}"
test += '''
void filterShortcuts(MacMenu *menu, Archive *mainArchive, bool jotoMenu) {
''' + filter_code + '''
}
int main() {
    for(bool jotoMenu : {false,true}) {
        for(int i=0;i<1000;++i) {
            Common::String text;
            appendRow(text,"First/A",100);
            appendRow(text,"NoHandler/B",0);
            appendRow(text,"(Disabled/C",0);
            appendRow(text,"(-",0);
            appendRow(text,"Second/D<B",101);
            appendRow(text,"Another/E",0);
            appendRow(text,"Last/F",102);
            MacMenu menu; menu._jotoMenuStyleConfigured=jotoMenu;
            MacMenuSubMenu submenu; menu.top.submenu=&submenu;
            menu.appendMenu(&submenu,text,0);
            auto &rows=submenu.items;
            assert(rows.size()==7);
            assert(rows[0]->action==100 && rows[0]->shortcut=='A');
            assert(rows[1]->action==0 && "Unscripted row inherited the previous event script");
            assert(rows[2]->action==0 && !rows[2]->enabled);
            assert(rows[3]->action==0 && rows[3]->text=="");
            assert(rows[4]->action==101 && rows[4]->style==kMacFontBold);
            assert(rows[5]->action==0 && rows[6]->action==102);
            Archive archive;
            filterShortcuts(&menu,&archive,jotoMenu);
            assert(rows[1]->shortcut==0 && rows[2]->shortcut==0 && rows[5]->shortcut==0);
            assert(rows[0]->shortcut=='A' && rows[4]->shortcut=='D' && rows[6]->shortcut=='F');
            assert(rows[1]->enabled && !rows[2]->enabled);
        }
    }
    // Other MacGUI callers retain the supplied default command ID and shortcut.
    MacMenu menu; MacMenuSubMenu submenu;
    menu.appendMenu(&submenu,"Regular/G;Second/H;",42);
    assert(submenu.items.size()==2 && submenu.items[0]->action==42 && submenu.items[1]->action==42);
    assert(submenu.items[0]->shortcut=='G' && submenu.items[1]->shortcut=='H');
    std::cout << "PASS: 2000 Lingo row sequences, labels/indices/states, other MacGUI default IDs\\n";
}
'''
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "menu.cpp"
    binary = Path(tmp) / "menu-test"
    source.write_text(test)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra", str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, cwd=tmp)
assert re.search(r"if \(action == 0\)\s*return;\s*g_director->getStage\(\)->getCurrentMovie\(\)->queueInputEvent", callback)
assert "_jotoMenuStyleConfigured" not in parser
assert "if (jotoMenu)" not in filter_code
print("PASS: no action-zero callback, no appearance-dependent parser/filter")
