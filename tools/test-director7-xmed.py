#!/usr/bin/env python3
"""Exercise the Director 7 XMED decoder with synthetic, asset-free documents."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/lingo/xtras-cast/textxtra.cpp").read_text(encoding="utf-8")
decoder = source[source.index("static bool isHexDigit"):source.index("bool parseXtraData")]
program = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
using byte = unsigned char;
using uint = unsigned;
using uint32 = uint32_t;
namespace Common {
template<class T> using Array = std::vector<T>;
using String = std::string;
}
""" + decoder + r"""
using std::string;
string record(unsigned tag, unsigned offset, const string &payload) {
    char header[24];
    std::snprintf(header, sizeof(header), "\003%04X%08X%08X", tag, (unsigned)payload.size()+1, offset);
    return header + payload;
}
string span(const string &value) {
    char count[16];
    std::snprintf(count, sizeof(count), "%x,", (unsigned)value.size());
    return string(1, '\0') + count + value;
}
bool decode(const string &data, string &out) {
    return decodeXMED(Common::Array<byte>(data.begin(), data.end()), out);
}
int main() {
    const string header = "FFFFdoc" + record(0,0,"info") + record(1,3,"blocks");
    const string style = record(4,2,"style") + record(8,1,span("not part of the text"));
    const string first = record(2,0,span("one\rtw"));
    const string second = record(2,6,span("o\rthree\r"));
    const string third = record(2,14,span("four, five!"));
    string out;
    assert(decode(header+first+second+third+style,out) && out=="one\rtwo\rthree\rfour, five!");
    assert(decode(header+first+style,out) && out=="one\rtw");
    assert(decode(header+style,out) && out.empty());
    assert(decode("FFFFlegacy"+span("old format"),out) && out=="old format");
    assert(decode(header+record(2,0,span(""))+style,out) && out.empty());
    assert(decode(header+record(2,0,span(string(4097,'x')))+record(2,4097,span("Z")),out));
    assert(out==string(4097,'x')+"Z");
    for (const string &bad : {string("FFFFdoc\0030002FFFFFFFF00000000"), string("FFFFdoc\0030002"),
            header+first+record(2,7,span("gap")), header+first+record(2,4,span("overlap")),
            header+first+second.substr(0,second.size()-1), header+record(2,0,span(string("a\0b",3))),
            header+record(2,0,string(1,'\0')+"FFFFFFFF,a"), header+record(2,0,string(1,'\0')+"z,a")}) {
        out = "unchanged";
        assert(!decode(bad,out) && out=="unchanged");
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("xmed.exe" if os.name == "nt" else "xmed")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 XMED text, continuation, metadata and malformed record checks passed")
