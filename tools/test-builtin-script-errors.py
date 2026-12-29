#!/usr/bin/env python3
"""Exercise the actual builtin result check and getAt with minimal Lingo stand-ins."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1]) / 'engines/director/lingo'
code = (root / 'lingo-code.cpp').read_text()
builtins = (root / 'lingo-builtins.cpp').read_text()
utils = (root / 'lingo-utils.h').read_text()
pos = code.index('uint stackSize = g_lingo->_state->stack.size();', code.index('void LC::call(const Symbol &'))
start = code.index('if (stackSize == stackSizeBefore + 1)', pos)
end = code.index('\n\t\t}\n\t\treturn;', start)
check = code[start:end]
get_at = builtins[builtins.index('void LB::b_getAt(int nargs) {'):builtins.index('\nvoid LB::b_getLast(int nargs)')]
prop = builtins[builtins.index('void LB::b_getProp(int nargs) {'):builtins.index('\nvoid LB::b_getPropAt(int nargs)')]
prop_default = prop[prop.rindex('default:'):prop.rindex('\n\t}')]
macros = '\n'.join(re.search(r'^#define ' + name + r'\([^\n]*\n(?:[^\n]*\\\n)*[^\n]*', utils, re.M).group()
                   for name in ('TYPECHECK2', 'TYPECHECK3', 'TYPECHECK4', 'ARRBOUNDSCHECK'))
cpp = r'''
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>
enum Type { VOID, INT, FLOAT, ARRAY, PARRAY, POINT, RECT, OBJECT };
struct Array; struct PArray;
struct Datum {
    Type type = VOID;
    int val = 0;
    struct { Array *farr = nullptr; PArray *parr = nullptr; } u;
    Datum() = default;
    explicit Datum(int n):type(INT),val(n){}
    int asInt() const { return val; }
    const char *type2str() const { return "type"; }
    std::string asString(bool) const { return "value"; }
};
struct Array { std::vector<Datum> arr; };
struct Entry { Datum v; };
struct PArray { std::vector<Entry> arr; };
using uint = unsigned;
struct Lingo {
    bool _abort=false, _expectError=false, _caughtError=false;
    int errors=0;
    std::vector<Datum> stack;
    void push(Datum d) { stack.push_back(d); }
    Datum pop() { assert(!stack.empty()); Datum d=stack.back(); stack.pop_back(); return d; }
    void pushVoid() { push(Datum()); }
    void lingoError(const char *, ...) {
        ++errors;
        if (_expectError) _caughtError=true; else _abort=true;
    }
};
Lingo *g_lingo;
struct Fatal {};
void warning(const char *, ...) {}
void error(const char *, ...) { throw Fatal{}; }
struct LB { static void b_getAt(int); };
''' + macros + '\n' + get_at + r'''
static void checkResult(uint stackSizeBefore, bool allowRetVal) {
    std::string name="testBuiltin";
    struct Symbol { std::string *name; } funcSym{&name};
    uint stackSize=g_lingo->stack.size();
''' + check + r'''
}
static void invalidProperty(Datum list) {
    switch (list.type) {
''' + prop_default + r'''
    }
}
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    std::string group=argv[1];
    unsigned cases=0;
    // Control cases: keep valid results, discard unused results, tolerate commands
    // without values, detect more/fewer stack items than the contract allows.
    if(group=="controls") {
        for(int base=1;base<=8;++base) for(bool value:{false,true}) {
            Lingo l; g_lingo=&l; l.stack.assign(base,Datum(77)); l.push(Datum(99));
            checkResult(base,value);
            assert(l.stack.size()==unsigned(base+value) && l.errors==0);
            if(value) assert(l.stack.back().val==99);
            assert(l.stack.front().val==77); ++cases;
            l.stack.assign(base,Datum(77));
            checkResult(base,false);
            assert(l.stack.size()==unsigned(base)&&l.errors==0); ++cases;
            for(int delta:{-1,2}) {
                l.stack.assign(base+delta,Datum(77));
                bool fatal=false;
                try { checkResult(base,value); } catch(Fatal&) {fatal=true;}
                assert(fatal); ++cases;
            }
        }
        Array a{{Datum(11),Datum(22),Datum(33)}};
        for(int i=1;i<=3;++i) {
            Lingo l;g_lingo=&l;l.push(Datum(77));
            Datum list; list.type=ARRAY;list.u.farr=&a;
            l.push(list);l.push(Datum(i));LB::b_getAt(2);checkResult(1,true);
            assert(l.stack.size()==2&&l.stack.back().val==i*11&&!l._abort);++cases;
        }
    } else if(group=="regression") {
        // Ordinary and explicitly expected script errors; prior error must not be reported twice.
        for(int base=1;base<=8;++base) for(bool expect:{false,true}) for(bool reported:{false,true}) {
            Lingo l; g_lingo=&l;l.stack.assign(base,Datum(77));l._expectError=expect;
            if(reported)l.lingoError("original");
            try {checkResult(base,true);} catch(Fatal&) {std::cerr<<"FAIL: missing builtin result terminates engine\n";return 1;}
            assert(l.stack.size()==unsigned(base+1)&&l.stack.back().type==VOID&&l.stack.front().val==77);
            assert(l.errors==1&&l._abort==!expect&&l._caughtError==expect);++cases;
        }
        Array a{{Datum(11),Datum(22)}};
        for(bool expect:{false,true}) for(int kind=0;kind<3;++kind) {
            Lingo l;g_lingo=&l;l._expectError=expect;l.push(Datum(77));
            Datum list; if(kind!=0){list.type=ARRAY;list.u.farr=&a;}
            l.push(list);l.push(Datum(kind==2?3:kind==1?0:1));
            LB::b_getAt(2);checkResult(1,true);
            assert(l.errors==1&&l.stack.size()==2&&l.stack.back().type==VOID);
            assert(l._abort==!expect&&l._caughtError==expect);++cases;
        }
        for(bool expect:{false,true}) {
            Lingo l;g_lingo=&l;l._expectError=expect;l.push(Datum(77));
            invalidProperty(Datum());
            assert(l.errors==1);checkResult(1,true);
            assert(l.errors==1&&l.stack.size()==2&&l.stack.back().type==VOID);++cases;
        }
    } else return 2;
    std::cout<<"PASS "<<cases<<" "<<group<<" cases\n";
}
'''
with tempfile.TemporaryDirectory() as d:
    src=pathlib.Path(d)/'test.cpp'
    exe=pathlib.Path(d)/('test.exe' if os.name=='nt' else 'test')
    src.write_text(cpp)
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-O0',str(src),'-o',str(exe)],check=True)
    for group in ('controls','regression'):
        subprocess.run([str(exe),group],check=True,timeout=5)
