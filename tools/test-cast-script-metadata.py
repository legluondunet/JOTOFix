#!/usr/bin/env python3
"""Run extracted production cast metadata code against minimal container stand-ins."""
import argparse
import pathlib
import subprocess
import sys
import tempfile

p = argparse.ArgumentParser()
p.add_argument('source', type=pathlib.Path, help='Director engine source root')
a = p.parse_args()
cast = (a.source / 'engines/director/cast.cpp').read_text()
member = (a.source / 'engines/director/castmember/castmember.cpp').read_text()
get = cast[cast.index('CastMemberInfo *Cast::getCastMemberInfo('):].split('\n}\n', 1)[0] + '\n}\n'
helper = ''
if 'CastMemberInfo *Cast::ensureCastMemberScriptInfo(' in cast:
    helper = cast[cast.index('CastMemberInfo *Cast::ensureCastMemberScriptInfo('):].split('\n}\n', 1)[0] + '\n}\n'
setter = member[member.index('void CastMember::setField('):]
case = setter[setter.index('\tcase kTheScriptText:'):setter.index('\tcase kTheWidth:')]
source = r'''
#include <cassert>
#include <cstdint>
#include <string>
#include <unordered_map>
using uint = unsigned;
using uint16 = uint16_t;
using uint32 = uint32_t;
template<class K, class V> struct Map {
    std::unordered_map<K,V> m;
    bool contains(K k) { return m.count(k) != 0; }
    V &operator[](K k) { return m[k]; }
    V getVal(K k) { return m.at(k); }
};
struct CastMemberInfo {
    uint32 unk1, unk2, flags;
    uint16 count;
    bool autoHilite = false, isExternal = false;
    uint32 scriptId = 0;
    std::string script, name;
    CastMemberInfo() : unk1(123), unk2(456), flags(789), count(999) {} // poison uninitialized header
};
enum ScriptType { kCastScript, kMovieScript };
enum Field { kTheScriptText };
const int kCastLingoScript = 1;
struct Archive {
    unsigned calls = 0;
    std::string last;
    ScriptType type = kCastScript;
    uint16 id = 0;
    void replaceCode(const std::string &code, ScriptType t, uint16 i) { ++calls; last = code; type = t; id = i; }
};
struct CastMember;
struct Cast {
    Map<int, CastMember *> * _loadedCast = nullptr;
    Map<uint16, CastMemberInfo *> _castsInfo;
    Archive *_lingoArchive;
    CastMemberInfo *getCastMemberInfo(int castId);
    CastMemberInfo *ensureCastMemberScriptInfo(CastMember *member);
    ~Cast() { for (auto &entry : _castsInfo.m) delete entry.second; }
};
struct Datum {
    std::string storage;
    struct { std::string *s; } u;
    explicit Datum(std::string value) : storage(value), u{&storage} {}
    std::string asString() const { return storage; }
};
struct CastMember {
    Cast *_cast;
    uint16 _castId;
    int _type = 0;
    bool modified = false;
    Cast *getCast() { return _cast; }
    uint16 getID() { return _castId; }
    void setModified(bool v) { modified = v; }
    void setField(int field, const Datum &d);
};
struct ScriptCastMember : CastMember { ScriptType _scriptType = kMovieScript; };
void warning(const char *, ...) {}
''' + get + helper + r'''
void CastMember::setField(int field, const Datum &d) {
    CastMemberInfo *castInfo = _cast->getCastMemberInfo(_castId);
    switch (field) {
''' + case + r'''
    default: return;
    }
}
int main() {
    Archive arc;
    Map<int, CastMember*> members;
    Cast cast;
    cast._loadedCast = &members;
    cast._lingoArchive = &arc;
    CastMember unnamed{&cast, 10};
    members[10] = &unnamed;
    Datum code("on mouseUp\nend");
    unnamed.setField(kTheScriptText, code);
    assert(arc.calls == 1 && arc.id == 10 && arc.last == code.storage && unnamed.modified);
    auto *info = cast.getCastMemberInfo(10);
    assert(info && info->script == code.storage && info->count == 1);
    assert(info->unk1 == 0 && info->unk2 == 0 && info->flags == 0);
    assert(info->name.empty() && info->scriptId == 0 && !info->isExternal);
    Datum empty("");
    unnamed.setField(kTheScriptText, empty);
    assert(arc.calls == 2 && cast.getCastMemberInfo(10) == info && info->script.empty());
    ScriptCastMember named;
    named._cast = &cast; named._castId = 11; named._type = kCastLingoScript;
    members[11] = &named;
    auto *existing = new CastMemberInfo;
    existing->name = "unchanged"; existing->count = 9;
    cast._castsInfo[11] = existing;
    named.setField(kTheScriptText, code);
    assert(arc.calls == 3 && arc.type == kMovieScript && arc.id == 11);
    assert(cast.getCastMemberInfo(11) == existing && existing->name == "unchanged" && existing->count == 9);
    CastMember detached{&cast, 12};
    detached.setField(kTheScriptText, code);
    assert(arc.calls == 3 && !cast.getCastMemberInfo(12) && !detached.modified);
    CastMember replacement{&cast, 13}, obsolete{&cast, 13};
    members[13] = &replacement;
    obsolete.setField(kTheScriptText, code);
    assert(arc.calls == 3 && !cast.getCastMemberInfo(13) && !obsolete.modified);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    cpp = pathlib.Path(tmp) / 'test.cpp'
    exe = pathlib.Path(tmp) / ('test.exe' if sys.platform == 'win32' else 'test')
    cpp.write_text(source)
    subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', str(cpp), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('Cast script metadata regression checks passed')
