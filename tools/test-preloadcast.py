#!/usr/bin/env python3
"""Exercise the actual preLoadCast implementation using synthetic archives and Lingo state."""
import os
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
s = (root / 'engines/director/lingo/lingo-builtins.cpp').read_text()
start = s.index('void LB::b_preLoadCast(int nargs)')
if 'static uint32 getMediaOffset(CastMember *member)' in s:
    start = s.index('static uint32 getMediaOffset(CastMember *member)')
end = s.index('\nvoid LB::b_preLoadMovie(', start)
impl = s[start:end]
cpp = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <memory>
#include <string>
#include <vector>
using uint32=uint32_t;
#define MAX(a,b) std::max((a),(b))
#define MKTAG(a,b,c,d) ((uint32(a)<<24)|(uint32(b)<<16)|(uint32(c)<<8)|uint32(d))
namespace Common {
template<class T> using Array=std::vector<T>;
template<class T> using SharedPtr=std::shared_ptr<T>;
using std::sort;
}
enum { kCastBitmap, kCastText, kCastButton, kCastFilmLoop, kCastSound, kCastScript, kFileVer400=400 };
struct CastMemberID {
    int member=0,castLib=0;
    CastMemberID()=default;
    CastMemberID(int m,int l):member(m),castLib(l){}
    bool operator==(const CastMemberID& o)const{return member==o.member&&castLib==o.castLib;}
};
struct Archive {
    std::map<std::pair<uint32,int>,uint32> offsets;
    bool hasResource(uint32 tag,int id)const{return offsets.count({tag,id})!=0;}
    uint32 getOffset(uint32 tag,int id)const{return offsets.at({tag,id});}
};
template<class T> struct Map {
    struct Entry { int _key; T _value; };
    std::vector<Entry> values;
    auto begin()const{return values.begin();}
    auto end()const{return values.end();}
    T getValOrDefault(int key,T def)const{
        for(auto& e:values)if(e._key==key)return e._value;
        return def;
    }
    T getVal(int key)const{return getValOrDefault(key,T{});}
    void add(int key,T v){values.push_back({key,v});}
};
struct CastMember;
struct Cast {
    int _version=kFileVer400,_castIDoffset=0;
    Map<CastMember*> members;
    Map<CastMember*> *_loadedCast=&members;
    std::shared_ptr<Archive> arc=std::make_shared<Archive>();
    std::shared_ptr<Archive> getArchive()const{return arc;}
};
struct CastMember {
    int _type,id; Cast *owner;
    struct Child{uint32 tag;int index;};
    std::vector<Child> _children;
    CastMember(int typ,int i,Cast* c):_type(typ),id(i),owner(c){c->members.add(i,this);}
    int getID(){return id;} Cast* getCast(){return owner;}
    void media(uint32 tag,int rid,uint32 offset){
        _children.push_back({tag,rid});owner->arc->offsets[{tag,rid}]=offset;
    }
};
struct Movie {
    Map<Cast*> casts;
    Cast* shared=nullptr;
    const Map<Cast*> *getCasts() const{return &casts;}
    Cast* getSharedCast() const{return shared;}
};
struct Director {int version=400; Movie *movie;
    int getVersion()const{return version;}
    Movie *getCurrentMovie()const{return movie;}
};
Director *g_director;
enum DatumType { VOID, INT, FLOAT, STRING, CASTREF, FIELDREF, ARRAY, SYMBOL };
struct FArray;
struct Datum {
    DatumType type=VOID; int val=0; CastMemberID id;
    struct {FArray *farr=nullptr;} u;
    Datum()=default; Datum(int v):type(INT),val(v),id(v,1){}
    static Datum ref(DatumType t,int m,int l){Datum d(m);d.type=t;d.id=CastMemberID(m,l);return d;}
    CastMemberID asMemberID() const{return id;}
};
struct FArray{std::vector<Datum> arr;};
struct Lingo {
    Datum _theResult;
    std::vector<Datum> stack;
    int errors=0;
    Datum pop(){assert(!stack.empty());Datum d=stack.back();stack.pop_back();return d;}
    void dropStack(int n){assert(n>=0&&size_t(n)<=stack.size());stack.resize(stack.size()-n);}
    int getMembersNum(int lib) const{
        Cast *cast=g_director->movie->casts.getVal(lib);if(!cast)return 0;
        int n=0;
        for(auto c:{cast,g_director->movie->shared})if(c&&c->_loadedCast)
            for(auto& e:*c->_loadedCast)n=std::max(n,e._key);
        return n;
    }
    void lingoError(const char*,...){++errors;}
};
Lingo *g_lingo;
struct LB{static void b_preLoadCast(int);};
''' + impl + r'''
int main(int argc,char**argv){
    Movie movie; Cast main,shared,external; movie.casts.add(1,&main);
    CastMember a(kCastBitmap,1,&main),b(kCastText,2,&main),c(kCastSound,3,&main);
    a.media(MKTAG('B','I','T','D'),11,10);
    b.media(MKTAG('S','T','X','T'),12,20);
    c.media(MKTAG('s','n','d',' '),13,30);
    c.media(MKTAG('e','d','i','M'),14,30);
    Director director{400,&movie};g_director=&director;
    Lingo l;g_lingo=&l;
    unsigned cases=0;
    auto call=[&](std::initializer_list<Datum> args,int expected,int errors=0){
        l.stack={Datum(77),Datum(88)};l.stack.insert(l.stack.end(),args);
        l._theResult=Datum(-999);l.errors=0;
        LB::b_preLoadCast(int(args.size()));
        if(l.stack.size()!=2||l.stack[0].val!=77||l.stack[1].val!=88||
            l.errors!=errors||(!errors&&(l._theResult.type!=INT||l._theResult.val!=expected))){
            std::cerr<<"FAIL: args="<<args.size()<<" stack="<<l.stack.size()
                <<" result="<<l._theResult.val<<" errors="<<l.errors
                <<" expected result="<<expected<<" errors="<<errors<<"\n";
            std::exit(1);
        }
        ++cases;
    };
    std::string group=argv[1];
    if(group=="controls"){
        for(int version:{300,400,500,600,700,850}){
            director.version=version;
            call({1,3},3);call({2,3},3);call({2,2},2);
        }
    }else if(group=="stack"){
        // Original leaks the one-argument value; test that before other new behavior.
        call({2},2);call({1,3,99,100},3);
    }else if(group=="order"){
        call({},3); // no-argument request returns the last media in file order
        for(int version:{300,400,500,600}){
            director.version=version;
            a.owner->arc->offsets[{MKTAG('B','I','T','D'),11}]=50;
            call({},1);call({1,3},1);call({2,3},3);call({3,1},0);
            call({Datum::ref(STRING,2,1)},2);call({Datum::ref(CASTREF,1,1)},1);
        }
        // D3 file structure: resources use member ID plus cast ID offset.
        director.version=300;main._version=300;main._castIDoffset=100;
        main.arc->offsets[{MKTAG('B','I','T','D'),101}]=5;
        main.arc->offsets[{MKTAG('S','T','X','T'),102}]=300;
        main.arc->offsets[{MKTAG('s','n','d',' '),103}]=100;
        call({},2);call({1,3},2);
        main._version=kFileVer400;director.version=400;
        // A missing member uses shared cast; members without media have offset zero.
        CastMember sh(kCastBitmap,4,&shared);sh.media(MKTAG('B','I','T','D'),40,200);
        movie.shared=&shared;
        CastMember noMedia(kCastScript,5,&main);
        call({},4);call({4,5},4);call({5},5);
        // Missing resource or archive contributes offset zero.
        main.arc.reset();call({1,5},4);call({1,3},1);
        call({99},0,1);call({Datum::ref(SYMBOL,0,1)},0,1);
        // D7+: member number instead of file offset, even with holes and shared cast.
        director.version=700;call({},5);call({1,3},3);call({5,1},5);call({4},4);
        FArray list{{Datum(1),Datum(3)}};Datum ar;ar.type=ARRAY;ar.u.farr=&list;
        call({ar},3);list.arr.clear();call({ar},0);
    }else return 2;
    std::cout<<"PASS "<<cases<<" "<<group<<" cases\n";
}
'''
with tempfile.TemporaryDirectory() as d:
    src=pathlib.Path(d)/'test.cpp'
    exe=pathlib.Path(d)/('test.exe' if os.name=='nt' else 'test')
    src.write_text(cpp)
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-O0',str(src),'-o',str(exe)],check=True)
    for group in ('controls','stack','order'):
        subprocess.run([str(exe),group],check=True,timeout=5)
