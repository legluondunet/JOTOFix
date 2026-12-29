#include "graphics/macgui/macwindow-blit-fast.h"
#include <random>
#include <cstdio>
using namespace Graphics;
int main() {
  std::mt19937 rng(1549);
  for(PixelFormat f: {PixelFormat(0,8,16,24,8),PixelFormat(24,16,8,0,8),PixelFormat(16,8,0,24,0),PixelFormat(24,16,8,0,0)}) {
    const uint32 mask=f.ARGBToColor(255,0,0,0), rgb=f.ARGBToColor(0,255,255,255);
    for(bool key : {false,true}) for(int i=0;i<1000;++i) {
      ManagedSurface src(19,13,f),dst(17,15,f);
      for(auto &p:src.v) {p=rng();if(mask){p&=~mask;if(rng()%2)p|=mask;}if(rng()%3==0)p=0;}
      for(auto &p:dst.v)p=rng();
      auto want=dst.v;
      int dx=int(rng()%40)-20,dy=int(rng()%36)-18;
      for(int y=0;y<src.h;++y)for(int x=0;x<src.w;++x){
        int xx=x+dx,yy=y+dy;if(xx<0||xx>=dst.w||yy<0||yy>=dst.h)continue;
        uint32 p=src.v[y*src.pitch+x];
        if((key&&p==0)||(mask&&(p&mask)==0))continue;
        want[yy*dst.pitch+xx]=key&&!mask?p&rgb:p;
      }
      assert(tryMacWindowBlit32(src,dst,Common::Point(dx,dy),key));
      assert(want==dst.v);
      if(mask) {
        src.v[0]=f.ARGBToColor(123,1,2,3);
        auto before=dst.v; int dirty=dst.dirty;
        assert(!tryMacWindowBlit32(src,dst,Common::Point(0,0),key));
        assert(dst.v==before && dst.dirty==dirty);
      }
      if(key){src.key=true;src.color=0x100u;auto before=dst.v;assert(!tryMacWindowBlit32(src,dst,Common::Point(0,0),key));assert(dst.v==before);}
    }
  }
  std::puts("8000 randomized binary-alpha/zero-key cases passed; partial-alpha and incompatible key fallback unchanged");
}
