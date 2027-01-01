#!/usr/bin/env python3
"""Exercise the runtime PFR1 converter with synthetic geometry, never game fonts."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/lingo/xtras-cast/pfr1.h").read_text(encoding="utf-8")
decoder = source[source.index("namespace Pfr1 {"):source.index("} // namespace Pfr1")+len("} // namespace Pfr1")]
program = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <vector>
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <iterator>
using byte = uint8_t;
using uint16 = uint16_t;
using uint32 = uint32_t;
using uint = unsigned;
namespace Common { template<class T> using Array = std::vector<T>; }
template<class T> T MIN(T a, T b) { return std::min(a,b); }
template<class T> T MAX(T a, T b) { return std::max(a,b); }
#define debug(...) ((void)0)
""" + decoder + r"""
using namespace Pfr1;
uint number(const Bytes &v, uint i, uint n) {
    uint accum=0;
    while(n--) accum=(accum<<8)|v.at(i++);
    return accum;
}
void append(Bytes &dest, const Bytes &src) { dest.insert(dest.end(),src.begin(),src.end()); }
Bytes fixture() {
    // Implicit start at (0,0), line to (+20,0), (+20,+20), (0,+20).
    // First nibble=initial coordinate mask, then op1/op2 with signed U8
    // deltas; the last low nibble pads the glyph to an integral byte.
    const Bytes simple = {0, 0x01,0x14,0x21,0x41,0xec,0x00};
    // Separate simple glyph program then a compound referencing it by
    // backwards length, with unit scale and no offset.
    const Bytes composite = {0x81,0,static_cast<byte>(simple.size())};
    Bytes phys(14,0);
    patch(phys,2,2048,2); patch(phys,4,2048,2);
    patch(phys,10,40,2);patch(phys,12,40,2);
    // Name extra: "Synthetic_400_0". No aux data, no blue values.
    const char name[]="Synthetic_400_0";
    append(phys,{0x96,1,sizeof(name)-1,2});
    for(char c:name) if(c) phys.push_back(c);
    append(phys,{0,0,0,0,0,0,0,0,0,0,0,3});
    // Character 32 blank, 65 simple, 66 compound.
    append(phys,{0x0d,32,0,40,1,
                 0x01,32,static_cast<byte>(simple.size()),
                 0x00,static_cast<byte>(composite.size())});
    Bytes gps{0}; append(gps,simple); append(gps,composite);
    Bytes data(84,0);
    memcpy(data.data(),"PFR1",4);
    patch(data,4,4,2);patch(data,6,0x0d0a,2);patch(data,8,58,2);
    patch(data,10,7,2);patch(data,12,58,2);patch(data,14,19,2);patch(data,16,19,3);patch(data,19,65,3);
    patch(data,22,phys.size(),2);patch(data,24,phys.size(),3);patch(data,27,84,3);
    patch(data,30,simple.size(),2);patch(data,32,gps.size(),3);patch(data,35,84+phys.size(),3);
    patch(data,53,1,1);patch(data,56,3,2);patch(data,58,1,2);
    patch(data,60,19,2);patch(data,62,65,3);patch(data,65,65536,3);patch(data,74,65536,3);
    patch(data,78,phys.size(),2);patch(data,80,84,3);
    append(data,phys);append(data,gps);
    return data;
}
void checkPoint(Point p, int x, int y) {
    assert(p.x == x && p.y == y);
}
void checkTangentCurves() {
    // Synthetic ORUs x=[100,200], y=[100,200]. 130 is nearer to
    // 100, but the outgoing tangent travels toward 200, so the
    // implicit ORU must be 200. No private glyph data is used.
    const Bytes horizontal{0x01,0x22,0x64,0x64,0x64,0x64,0x0b,0x23,0x08,0x26,0xe0};
    Reader h(horizontal,1,horizontal.size()-1);
    Common::Array<Segment> path;
    assert(simple(h,horizontal[0],path) && path.size()==2);
    assert(path[1].command==8);
    checkPoint(path[1].points[0],130,0);
    checkPoint(path[1].points[1],200,110);
    checkPoint(path[1].points[2],200,200);
    const Bytes vertical{0x01,0x22,0x64,0x64,0x64,0x64,0x0c,0x0b,0x08,0x26,0xe0};
    Reader v(vertical,1,vertical.size()-1);
    path.clear();
    assert(simple(v,vertical[0],path) && path.size()==2);
    checkPoint(path[1].points[0],0,130);
    checkPoint(path[1].points[1],110,200);
    checkPoint(path[1].points[2],200,200);
    const Bytes downward{0x01,0x22,0x64,0x64,0x64,0x64,0xa0,0x10,0x1b,0x22,0xba,0xa6};
    Reader d(downward,1,downward.size()-1);
    path.clear();
    assert(simple(d,downward[0],path) && path.size()==2);
    checkPoint(path[0].points[0],200,200);
    checkPoint(path[1].points[0],130,200);
    checkPoint(path[1].points[1],100,110);
    checkPoint(path[1].points[2],100,100);
    const Common::Array<int> axis{100,200};
    assert(tangentControl(axis,100,0)==100);
    assert(tangentControl(axis,200,300)==200);
    assert(tangentControl(axis,130,130)==100);
    assert(tangentControl({},130,0)==130);
}
int main(int argc, char **argv) {
    checkTangentCurves();
    // Optional local testing of private resources. The repository and CI
    // always use synthetic data.
    if(argc>1) {
        for(int i=1;i<argc;++i) {
            std::ifstream in(argv[i], std::ios::binary);
            Bytes input((std::istreambuf_iterator<char>(in)),{}), output;
            assert(convert(input,output));
            std::printf("Private PFR1 structure: %zu -> %zu bytes\n",input.size(),output.size());
        }
        return 0;
    }
    Bytes input=fixture(), result;
    assert(convert(input,result,"Synthetic"));
    assert(memcmp(result.data(),"PFR0",4)==0);
    const uint phyLength=number(result,24,3), gpsOffset=number(result,35,3);
    assert(gpsOffset==84+phyLength && number(result,78,2)==phyLength);
    const uint chars=gpsOffset-27;
    assert(number(result,chars,2)==32 && number(result,chars+9,2)==65 && number(result,chars+18,2)==66);
    const uint a=number(result,chars+9+6,3), b=number(result,chars+18+6,3);
    const uint size=number(result,chars+9+4,2);
    assert(size==number(result,chars+18+4,2));
    assert(memcmp(result.data()+gpsOffset+a,result.data()+gpsOffset+b,size)==0);
    assert(convert(input,result,"Other")==false);
    Bytes bad=input;
    bad[35]=0xff; assert(!convert(bad,result));
    bad=input; bad[77]=1; assert(!convert(bad,result));
    bad=input;bad.pop_back();assert(!convert(bad,result));
    bad=input;bad.back()=0xff;assert(!convert(bad,result));
    for(uint n=0;n<input.size();++n) {
        bad.assign(input.begin(),input.begin()+n);
        assert(!convert(bad,result));
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("pfr1.exe" if os.name == "nt" else "pfr1")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target), *sys.argv[2:]], check=True)
print("Director PFR1 glyph, composite, metric, bounds and font-family checks passed")
