#!/usr/bin/env python3
"""Verify XMED style parsing on synthetic single-format Paige documents."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

directory = Path(sys.argv[1]) / "engines/director/lingo/xtras-cast"
source = (directory / "textxtra.cpp").read_text()
header = (directory / "textxtra.h").read_text()
style = header[header.index("struct TextStyle"):header.index("bool decodeXMEDStyle")]
decoder = source[source.index("static bool isHexDigit"):source.index("// Hermes-Paige can split")]
decoder += source[source.index("// XMED 0x40001 uses"):source.index("CastMember *createCastMember")]
program = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <fstream>
#include <iterator>
using byte = unsigned char;
using uint = unsigned;
using uint32 = uint32_t;
namespace Common { template<class T> using Array = std::vector<T>; using String = std::string; }
""" + style + decoder + r"""
using std::string;
string record(unsigned tag,unsigned count,const string &payload) {
    char h[24];
    std::snprintf(h,sizeof(h),"\003%04X%08X%08X",tag,(unsigned)payload.size()+1,count);
    return h+payload;
}
string number(uint32 v) {
    char h[16]; std::snprintf(h,sizeof(h),"\002%x",v);return h;
}
string numbers(const std::vector<uint32> &items) {
    string s;
    for(uint v:items) s+=number(v);
    return s;
}
string name(const string &s) {
    return string(1,'\0')+"40,"+string(1,(char)s.size())+s+string(63-s.size(),'\0');
}
string doc(uint alignment=1,uint actual=1,uint size=12) {
    std::vector<uint32> first(77,0),second(77,0),para(54*2,0),rest(17,0);
    first[18]=9<<16;second[0]=1;second[3]=12;second[4]=4;second[5]=1;
    second[9]=0xff00;second[10]=0xd200;second[11]=0x2e00;second[18]=size<<16;
    second[39]=1;second[40]=1;para[54]=alignment;
    return "FFFF"+record(0,0,number(0x40001))+record(4,2,numbers({0,actual,6,0}))+
        record(5,2,numbers({0,1,6,0}))+record(6,2,number(0)+numbers(first)+numbers(second))+
        record(7,2,numbers(para))+record(8,2,name("Other")+name("Other")+numbers(rest)+
        name("Synthetic *")+name("Synthetic")+numbers(rest));
}
bool decode(const string &s, TextStyle &style) { return decodeXMEDStyle(Common::Array<byte>(s.begin(),s.end()),4,style); }
int main(int argc,char **argv) {
    if(argc>1) {
        for(int i=1;i<argc;++i) {
            std::ifstream in(argv[i],std::ios::binary);
            string s((std::istreambuf_iterator<char>(in)),{});
            uint32 length=0;
            // Decode text byte count from record 0002 payload lengths.
            for(size_t p=4;p+21<=s.size(); ) {
                if(s[p]!=3) {++p;continue;}
                uint32 tag=0,z=0;
                if(!readHex((const byte*)s.data()+p+1,4,tag) || !readHex((const byte*)s.data()+p+5,8,z) || z<1 || p+20+z>s.size()) break;
                if(tag==2) { uint32 n=0;sscanf(s.c_str()+p+22,"%x",&n);length+=n; }
                p+=20+z;
            }
            TextStyle x;
            assert(decodeXMEDStyle(Common::Array<byte>(s.begin(),s.end()),length,x));
            std::printf("Private XMED: font=%s size=%d color=%02x%02x%02x align=%d line=%d\n",x.family.c_str(),x.size,x.red,x.green,x.blue,x.alignment,x.lineHeight);
        }
        return 0;
    }
    TextStyle x;
    assert(decode(doc(),x) && x.valid && x.family=="Synthetic *" && x.size==12 && x.lineHeight==17);
    assert(x.red==255 && x.green==210 && x.blue==46 && x.alignment==1 && x.bold && x.italic);
    assert(decode(doc(2),x) && x.alignment==2);
    assert(decode(doc(0,0),x) && x.family=="Other" && x.size==9);
    assert(!decode(doc(3),x));assert(!decode(doc(1,2),x));assert(!decode(doc(1,1,0),x));
    string valid=doc();assert(!decode(valid.substr(0,valid.size()-1),x));
    string bad=valid;bad[bad.find("40001")]='5';assert(!decode(bad,x));
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("style.exe" if os.name == "nt" else "style")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target), *sys.argv[2:]], check=True)
print("Director 7 XMED font, color, size, alignment and run selection checks passed")
