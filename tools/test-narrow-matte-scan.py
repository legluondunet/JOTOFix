#!/usr/bin/env python3
"""Exercise the production CLUT8 matte border scan without a Director movie.
Run against unmodified and patched engine trees. C++17 compiler required.
The parent process times out on the historical infinite loop.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
s = (root / 'engines/director/castmember/bitmap.cpp').read_text()
start_method = s.index('void BitmapCastMember::createMatte(')
start = s.index('if (tmp.format.isCLUT8()) {', start_method)
end = s.index('{', start) + 1
level = 1
while level:
    level += (s[end] == '{') - (s[end] == '}')
    end += 1
scan = s[start:end]
cpp = r'''
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <vector>
using byte=uint8_t; using uint32=uint32_t;
struct Surface {
    struct Format { bool isCLUT8() const { return true; } } format;
    int w,h; std::vector<byte> v;
    Surface(int w,int h):w(w),h(h),v(w*h,1){}
    const byte* getBasePtr(int x,int y) const {assert(x>=0&&x<w&&y>=0&&y<h);return &v[y*w+x];}
};
static bool scanBorder(Surface tmp) {
    byte pal[256*3]={};pal[6]=pal[7]=pal[8]=255;
    const byte* palette=pal; uint32 whiteColor=0; bool colorFound=false;
''' + scan + r'''
    if(colorFound) assert(whiteColor==2);
    return colorFound;
}
int main(int argc,char**argv){
    int minW=std::atoi(argv[1]);
    int maxW=std::atoi(argv[2]);
    int cases=0;
    for(int w=minW;w<=maxW;++w) for(int h=1;h<=8;++h){
        Surface plain(w,h);
        assert(!scanBorder(plain));++cases;
        for(int y=0;y<h;++y)for(int x=0;x<w;++x){
            Surface img(w,h);img.v[y*w+x]=2;
            assert(scanBorder(img)==(x==0||x==w-1||y==0||y==h-1));++cases;
        }
    }
    std::cout<<"PASS "<<cases<<" border and interior cases, widths "<<minW<<".."<<maxW<<'\n';
}
'''
with tempfile.TemporaryDirectory() as d:
    source=pathlib.Path(d)/'test.cpp'; exe=pathlib.Path(d)/('test.exe' if os.name == 'nt' else 'test');source.write_text(cpp)
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-O0',str(source),'-o',str(exe)],check=True)
    # Control group checks ordinary surfaces before probing the old hang.
    subprocess.run([str(exe),'2','12'],check=True,timeout=5)
    try:
        subprocess.run([str(exe),'1','1'],check=True,timeout=2)
    except subprocess.TimeoutExpired:
        print('FAIL: one-pixel-wide matte border scan hangs',flush=True)
        sys.exit(1)
