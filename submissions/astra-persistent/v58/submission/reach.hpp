#pragma once
#include "routes.hpp"
#include <fstream>

namespace EyeBelief::submission::guide {
struct Reach {
    static constexpr int range=59,width=2*range+1,base=-8,layers=16;
    static constexpr unsigned block=layers*width*width*4;
    static constexpr float scale=11.f;
    static constexpr float discount=.62f;
    static constexpr int noneRow=3;
    std::vector<uint8_t> scores;
    std::array<float,256> value{};
    bool read() {
        std::ifstream in("submission/reach.dat",std::ios::binary);
        if(!in)return false;
        scores.resize(4*block);
        if(!in.read(reinterpret_cast<char*>(scores.data()),std::streamsize(scores.size()))) {
            scores.clear();
            return false;
        }
        for(int i=1;i<=255;++i)value[i]=std::exp((i-255)/scale);
        return true;
    }
    static int shifted(int x,int y,int z,unsigned dir) {
        int h=(y-base)/2;
        if(std::abs(x)>range || std::abs(z)>range || h<0 || h>=layers || (y&1))return -1;
        return (((h*width+(z+range))*width+x+range)*4+int(dir));
    }
    // The reference connector points south. Rotate about the center
    // of the three-wide opening, not either corner of the doorway.
    static int index(const Place& p,const Place& goal) {
        unsigned d=unsigned(p.dir),t=unsigned(goal.dir);
        int dx=p.x-goal.x+int(t&1)-int(d&1);
        int dz=p.z-goal.z+int(d&1)-int(t&1);
        int y=p.y-goal.y;
        switch(t) {
            case 0:return shifted(-dx,y,-dz,(d+2)&3);
            case 1:return shifted(-dz,y,dx,(d+1)&3);
            case 2:return shifted(dx,y,dz,d);
            default:return shifted(dz,y,-dx,(d+3)&3);
        }
    }
    float score(const Place& p,const Slot& goal) const {
        int ix=index(p,goal.place);
        if(ix<0 || p.doomed())return 0;
        unsigned offset=(goal.code==none?noneRow:goal.code)*block;
        return value[scores[offset+ix]];
    }
};
}
