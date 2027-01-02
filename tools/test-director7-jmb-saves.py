#!/usr/bin/env python3
"""Check both Jewels save formats and atomic replacement without game assets."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"


def namespace(header):
    source = (director / header).read_text()
    return source[source.index("namespace Director {"):source.rindex("#endif")]


program = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <string>
using uint = unsigned;
using int64 = int64_t;
using uint32 = uint32_t;
using byte = unsigned char;
namespace Common {
using String = std::string;
struct SeekableReadStream {
    const byte *data;
    uint length, offset;
    SeekableReadStream(const byte *p, uint n) : data(p), length(n), offset(0) {}
    bool seek(uint pos) { offset=pos; return pos<=length; }
    int64 pos() const { return offset; }
    int64 size() const { return length; }
    bool err() const { return false; }
    uint read(void *out, uint n) {
        assert(offset<=length && n<=length-offset);
        memcpy(out, data+offset, n);
        offset += n;
        return n;
    }
};
using MemoryReadStream = SeekableReadStream;
struct SaveFileManager {
    bool writable = true;
    String saved;
    bool writeSavefileAtomically(const String &, const byte *p, uint n) {
        if (!writable) return false;
        saved.assign(reinterpret_cast<const char *>(p), n);
        return true;
    }
};
}
""" + namespace("joto-save-validation.h") + namespace("joto-save-transaction.h") + r"""
using namespace Director;
using namespace JotoSaveTransaction;
using std::string;
Common::SaveFileManager disk;
Result writeGame(const string &data, bool jmb) {
    return commit(disk, "game.txt", reinterpret_cast<const byte *>(data.data()), data.size(), jmb);
}
bool valid(const string &s, bool jmb) {
    Common::MemoryReadStream in(reinterpret_cast<const byte *>(s.data()), s.size());
    const bool ok = JotoSaveValidation::inspect(in,jmb) == JotoSaveValidation::Valid;
    if (ok) assert(in.pos()==0);
    return ok;
}
int main() {
    const string classic = "JEWELS FILE\rtest\rEND FILE\r";
    string results = "--JMB159SG\r";
    for (int i=1; i<=24; ++i)
        results += i==15 ? "solved\r" : i==5 ? "forfeit\r" : "unsolved\r";
    const string altar = results + "00", room = results + "15";
    assert(valid(classic,false) && !valid(classic,true));
    assert(!valid(altar,false) && valid(altar,true) && valid(room,true));
    assert(writeGame(classic,false)==Saved && writeGame(altar,false)==Incomplete);
    assert(writeGame(classic,true)==Incomplete && disk.saved==classic);
    assert(writeGame(altar,true)==Saved && disk.saved==altar);
    assert(writeGame(room,true)==Saved && disk.saved==room);
    for (uint n=0; n<room.size(); ++n) assert(writeGame(room.substr(0,n),true)==Incomplete);
    assert(valid(results+"33",true) && valid(results+"99",true) && !valid(results+"34",true));
    assert(writeGame(results+"24",true)==Saved);
    const string last = disk.saved;
    for (const string &bad : {results+"25", results+"07\r", results+"x1", results+"solved\r00",
            string(room).replace(5,1,"X"), string(room).replace(11,8,"unknown"),
            string(room).replace(11,1,1,'\0'), string(1000,'0')})
        assert(writeGame(bad,true)==Incomplete);
    disk.writable=false;
    assert(writeGame(altar,true)==IOFailure && disk.saved==last);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("save.exe" if os.name == "nt" else "save")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 JMB save validation, D4 isolation and replacement checks passed")
