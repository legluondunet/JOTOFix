#!/usr/bin/env python3
"""Exercise the actual Director cast-name lookup/mutation functions with stand-ins."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
cast = (root / "engines/director/cast.cpp").read_text()
header = (root / "engines/director/cast.h").read_text()

def function(signature):
    return cast[cast.index(signature):].split("\n}\n", 1)[0] + "\n}\n"

functions = "\n".join(function(s) for s in (
    "CastMember *Cast::getCastMemberByNameAndType(",
    "CastMember *Cast::setCastMember(",
    "bool Cast::duplicateCastMember(",
    "bool Cast::eraseCastMember(",
    "void Cast::rebuildCastNameCache(",
))
dirty = "\tbool _castNamesDirty = false;" if "bool _castNamesDirty = false;" in header else ""
source = r'''
#include <algorithm>
#include <cassert>
#include <cctype>
#include <cstdio>
#include <string>
#include <vector>
namespace Common {
struct String : std::string {
    using std::string::string;
    static String format(const char *fmt, const char *name, int type) {
        char buf[128];
        std::snprintf(buf, sizeof(buf), fmt, name, type);
        return String(buf);
    }
};
}
template<class K> bool equalKey(const K &a, const K &b) { return a == b; }
bool equalKey(const Common::String &a, const Common::String &b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(),
        [](unsigned char x, unsigned char y) { return std::tolower(x) == std::tolower(y); });
}
template<class K, class V> struct Map {
    struct Entry { K _key; V _value; };
    std::vector<Entry> m;
    auto find(const K &k) {
        return std::find_if(m.begin(), m.end(), [&](const Entry &e) { return equalKey(e._key, k); });
    }
    bool contains(const K &k) { return find(k) != m.end(); }
    V &operator[](const K &k) {
        auto i = find(k);
        if (i == m.end()) { m.push_back({k, V{}}); return m.back()._value; }
        return i->_value;
    }
    V getVal(const K &k) { auto i = find(k); assert(i != m.end()); return i->_value; }
    void setVal(const K &k, V v) { (*this)[k] = v; }
    void erase(const K &k) { auto i = find(k); if (i != m.end()) m.erase(i); }
    void clear() { m.clear(); }
    auto begin() { return m.begin(); }
    auto end() { return m.end(); }
};
enum CastType { kCastTypeAny, kBitmap, kText };
struct Cast;
struct CastMemberInfo { Common::String name; };
struct CastMember {
    Cast *owner;
    int id;
    CastType _type;
    int refs = 0;
    int _sourceType = 0;
    std::vector<int> _children;
    bool refuses = false;
    int getID() { return id; }
    Cast *getCast() { return owner; }
    void incRefCount() { ++refs; }
    void decRefCount() { if (!--refs) delete this; }
    CastMember *duplicate(Cast *dest, int destID) {
        if (refuses) return nullptr;
        return new CastMember{dest, destID, _type};
    }
};
const char *castType2str(CastType) { return ""; }
#define warning(...) ((void)0)
#define debugCN(...) ((void)0)
#define debugC(...) ((void)0)
struct Cast {
    Map<int, CastMember *> members;
    Map<int, CastMember *> *_loadedCast = &members;
    Map<int, CastMemberInfo *> _castsInfo;
    Map<Common::String, int> _castsNames;
''' + dirty + r'''
    CastMember *getCastMember(int id) { return members.contains(id) ? members.getVal(id) : nullptr; }
    CastMember *getCastMemberByNameAndType(const Common::String &, CastType);
    CastMember *setCastMember(int, CastMember *);
    bool duplicateCastMember(CastMember *, CastMemberInfo *, int);
    bool eraseCastMember(int);
    void rebuildCastNameCache();
    void add(int id, CastType type, const char *name = nullptr) {
        setCastMember(id, new CastMember{this, id, type});
        if (name) _castsInfo[id] = new CastMemberInfo{Common::String(name)};
        rebuildCastNameCache();
    }
    ~Cast() {
        for (auto &it : members) it._value->decRefCount();
        for (auto &it : _castsInfo) delete it._value;
    }
};
''' + functions + r'''
int main() {
    Cast c;
    c.add(1, kBitmap, "Shared");
    c.add(2, kBitmap, "shared");
    c.add(3, kText, "SHARED");
    c.add(4, kBitmap, "Unique");
    c.add(5, kText);
    assert(c.getCastMemberByNameAndType("shared", kCastTypeAny)->id == 1);
    assert(c.getCastMemberByNameAndType("SHARED", kBitmap)->id == 1);
    assert(c.getCastMemberByNameAndType("Shared", kText)->id == 3);

    // Replacing a named slot with an unnamed source used to preserve the stale lookup.
    assert(c.duplicateCastMember(c.getCastMember(5), nullptr, 4));
    assert(c.getCastMember(4) && c.getCastMember(4)->_type == kText);
    assert(!c.getCastMemberByNameAndType("unique", kCastTypeAny));
    assert(!c.getCastMemberByNameAndType("unique", kBitmap));

    // The next member with the same name must now win (both typed and any).
    assert(c.eraseCastMember(1));
    assert(c.getCastMemberByNameAndType("shared", kCastTypeAny)->id == 2);
    assert(c.getCastMemberByNameAndType("shared", kBitmap)->id == 2);
    assert(c.getCastMemberByNameAndType("Shared", kText)->id == 3);
    assert(c.eraseCastMember(2));
    assert(!c.getCastMemberByNameAndType("shared", kBitmap));
    assert(c.getCastMemberByNameAndType("Shared", kCastTypeAny)->id == 3);

    // Named duplication still rebuilds immediately, preserving the earliest ID.
    assert(c.duplicateCastMember(c.getCastMember(3), c._castsInfo.getVal(3), 1));
    assert(c.getCastMemberByNameAndType("shared", kText)->id == 1);
    assert(c.eraseCastMember(1));
    assert(c.getCastMemberByNameAndType("shared", kText)->id == 3);

    // Missing source and failed duplication leave the same deletion behavior.
    c.add(6, kBitmap, "Gone");
    assert(c.duplicateCastMember(nullptr, nullptr, 6));
    assert(!c.getCastMemberByNameAndType("Gone", kCastTypeAny));
    c.add(6, kBitmap, "Gone");
    c.getCastMember(5)->refuses = true;
    assert(!c.duplicateCastMember(c.getCastMember(5), nullptr, 6));
    assert(!c.getCastMemberByNameAndType("Gone", kCastTypeAny));
    c.getCastMember(5)->refuses = false;

    // Exercise repeated replacement and erasure; case-insensitive lookup and types.
    for (int i = 0; i < 1000; ++i) {
        c.add(6, kBitmap, "Loop");
        assert(c.getCastMemberByNameAndType("LOOP", kBitmap)->id == 6);
        assert(c.duplicateCastMember(c.getCastMember(5), nullptr, 6));
        assert(!c.getCastMemberByNameAndType("loop", kCastTypeAny));
        assert(c.eraseCastMember(6));
        assert(!c.getCastMemberByNameAndType("Loop", kBitmap));
    }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "test.cpp"
    exe = Path(tmp) / ("test.exe" if os.name == "nt" else "test")
    src.write_text(source)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Director cast name cache: 1000 replacement cycles, duplicate names, typed lookup and erasure passed")
