#pragma once
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <vector>
#include <cassert>
typedef uint32_t uint32;
namespace Common {
struct Point { int x,y; Point(int x,int y):x(x),y(y){} };
struct Rect { int left,top,right,bottom; Rect(int l,int t,int r,int b):left(l),top(t),right(r),bottom(b){}
int width()const{return right-left;} int height()const{return bottom-top;} bool isValidRect()const{return right>=left && bottom>=top;} bool isEmpty()const{return width()<=0||height()<=0;}
void clip(Rect b){left=std::max(left,b.left);top=std::max(top,b.top);right=std::min(right,b.right);bottom=std::min(bottom,b.bottom);}
};
}
namespace Graphics {
struct PixelFormat {
int bytesPerPixel=4, rs,gs,bs,as,ab;
PixelFormat(int R,int G,int B,int A,int AB):rs(R),gs(G),bs(B),as(A),ab(AB){}
int rBits()const{return 8;}int gBits()const{return 8;}int bBits()const{return 8;}int aBits()const{return ab;}
bool operator!=(const PixelFormat& f)const{return rs!=f.rs||gs!=f.gs||bs!=f.bs||as!=f.as||ab!=f.ab||bytesPerPixel!=f.bytesPerPixel;}
uint32 ARGBToColor(uint32 a,uint32 r,uint32 g,uint32 b)const{return (ab?a<<as:0)|(r<<rs)|(g<<gs)|(b<<bs);}
};
struct ManagedSurface {
int w,h,pitch; PixelFormat format; std::vector<uint32> v; bool key=false; uint32 color=0; int dirty=0;
ManagedSurface(int w,int h,PixelFormat f):w(w),h(h),pitch(w+3),format(f),v(pitch*h){}
const void* getPixels()const{return v.data();} void* getPixels(){return v.data();}
const void* getBasePtr(int x,int y)const{assert(x>=0&&x<w&&y>=0&&y<h);return &v[y*pitch+x];}
void* getBasePtr(int x,int y){return const_cast<void*>(static_cast<const ManagedSurface*>(this)->getBasePtr(x,y));}
bool hasTransparentColor()const{return key;}uint32 getTransparentColor()const{return color;}
Common::Rect getBounds()const{return Common::Rect(0,0,w,h);}
void addDirtyRect(const Common::Rect&){++dirty;}
};
}
