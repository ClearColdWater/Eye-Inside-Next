#pragma once
#include "anchor_net.hpp"
namespace EyeBelief::submission::guide {
// A single correction per observed expansion, frozen before the filter starts.
// The prediction is also the negative of a remaining log mass adjustment.
struct AnchorSignal {
    using Vec=AnchorNet::Vec;
    static bool useful(const Layout& l,int i) {
        if(i<2 || !l.enabled)return false;
        auto& s=l.slots[i];
        return l.jobs[i].n || (!s.terminal && s.code!=flat && s.type!=T::LIBRARY && s.type!=T::PORTAL_ROOM);
    }
    static float scale(double x) {return float(-.24*std::log(std::max(1.e-10,x)));}
    template<class C>
    static Vec get(const C& context,int id) {
        auto& l=context.layout;auto& r=context.routes;
        auto& s=l.slots[id];auto& j=l.jobs[id];auto& parent=l.jobs[s.parent];
        Vec x{};
        x[0]=1;
        x[1]=float(l.slots.size())*.014f;
        x[2]=l.count*.029f;
        x[3]=l.required*.021f;
        x[4]=l.loose.size()*.38f;
        x[5]=l.timed.size()*.36f;
        x[6]=l.gates.size()*.34f;
        x[7]=s.place.depth*.125f;
        x[8]=(s.place.y-56)*.082f;
        x[9]=(std::abs(s.place.x-2)+std::abs(s.place.z-2))*.018f;
        x[10]=s.code==masked;
        x[11]=j.n>0;
        x[12]=j.n*.55f;
        x[13]=j.need*.63f;
        x[14]=j.limited*.8f;
        x[15]=j.hasRare;
        if(s.code<16)x[16+s.code]=1;
        x[32]=j.open*.71f;
        x[33]=j.timed;
        x[34]=j.endCandidate;
        x[35]=j.choice>=0;
        x[36]=scale(j.mass);
        x[37]=float(j.logDelay)*-.26f;
        x[38]=scale(j.branch);
        x[39]=j.firstType>=0;
        x[40]=parent.n*.55f;
        x[41]=parent.limited*.75f;
        x[42]=parent.hasRare;
        x[43]=scale(parent.mass);
        x[44]=context.deadline.closer==id;
        x[45]=context.deadline.closer>0 && context.deadline.onPath[id];
        x[46]=j.firstType==int(T::BRANCHABLE_CORRIDOR);
        x[47]=j.firstType==int(T::LEFT_TURN) || j.firstType==int(T::RIGHT_TURN);
        int k=0;
        for(int type:{0,2,5,6,7,8,9,10}) {
            x[48+k]=l.reserved[type]*.55f;
            x[56+k]=l.reserved[type]==PieceTypeSelection::instanceLimit(T(type));
            ++k;
        }
        for(int a=0;a<j.n;++a) {
            int c=j.child[a];auto& t=l.slots[c];auto& b=l.jobs[c];
            if(t.code<16)x[64+t.code]+=.81f;
            x[80]+=.71f*(t.code==masked);
            x[81]+=.77f*(t.code==flat);
            x[82]+=.68f*(t.code==libraries);
            x[83]+=.69f*t.hasSource;
            x[84]+=.79f*(t.delay==1&&t.terminal);
            x[85]+=.19f*std::popcount(unsigned(t.siblings&511));
            x[86]+=.6f*(b.n>0);
            x[87]+=.5f*b.limited;
            x[88]+=.6f*b.timed;
            if(t.limitBit) {
                int type=int(t.type);
                x[89]+=.79f*(l.reserved[type]==PieceTypeSelection::instanceLimit(t.type));
                x[90]+=.47f*l.reserved[type];
            }
            int g=r.number[c];
            if(g>=0) {
                x[91]+=.63f*scale(.00002f+r.initial[g]);
                x[92]+=.70f*(r.initial[g]>.05);
                x[93]+=.66f*r.refined[g];
            }
            if(!b.n) {
                for(int e:r.entries[c]) {
                    int h=t.regular?r.stems[e].goal:r.actions[e].goal;
                    float w=t.regular?r.stems[e].average:float(Routes::discount)*r.actions[e].average;
                    x[94]+=.67f*w/(.0001f+r.initial[h]);
                }
            }
        }
        for(int e:r.entries[id]) {
            int g=s.regular?r.stems[e].goal:r.actions[e].goal;
            float w=s.regular?r.stems[e].average:float(Routes::discount)*r.actions[e].average;
            x[95]+=.74f*w/(.0001f+r.initial[g]);
            x[96]+=.76f*std::min(1.f,20.f*w);
        }
        int deep=0;
        for(int c=id+1;c<int(l.jobs.size());++c)if(l.ancestor(id,c)) {
            auto& t=l.slots[c];auto& b=l.jobs[c];
            int d=int(t.place.depth)-int(s.place.depth);
            deep=std::max(deep,d);
            x[97]+=.058f;
            x[98]+=.09f*(b.n>0);
            x[99]+=.25f*b.limited;
            x[100]+=.51f*b.timed;
            x[101]+=.43f*b.open;
            x[102]+=.26f*b.hasRare;
            x[103]+=.35f*(t.type==T::PORTAL_ROOM || t.type==T::LIBRARY);
            x[104]+=.32f*(t.code<3);
            if(t.limitBit) {
                float w=1.f/std::max(1,d);
                int gap=PieceTypeSelection::instanceLimit(t.type)-l.reserved[int(t.type)];
                x[105]+=.47f*w/(1+gap);
                x[106]+=.67f*(gap==0);
            }
            if(!b.n)for(int e:r.entries[c]) {
                int h=t.regular?r.stems[e].goal:r.actions[e].goal;
                float w=t.regular?r.stems[e].average:float(Routes::discount)*r.actions[e].average;
                x[107]+=.43f*w/(.0001f+r.initial[h]);
                x[108]+=.42f*(l.slots[r.target[h]].code<3)*w/(.0001f+r.initial[h]);
            }
        }
        x[109]=.23f*deep;
        x[110]=std::log1p(x[97]*15.f)*.60f;
        for(auto& g:l.gates) {
            int a=int(g.src.size()),b=int(g.dst.size());
            auto w=wins[a][b];
            if(std::find(g.src.begin(),g.src.end(),id)!=g.src.end()) {
                x[111]+=.55f;
                x[112]+=.75f*(1.f-w);
                x[113]+=.61f*scale(w+.0001f);
                x[114]+=.65f*(g.src.front()==id);
            }
            if(std::find(g.dst.begin(),g.dst.end(),id)!=g.dst.end()) {
                x[115]+=.55f;
                x[116]+=.75f*(1.f-w);
                x[117]+=.61f*scale(w+.0001f);
                x[118]+=.65f*(g.dst.front()==id);
            }
        }
        int up=s.parent;
        while(up>1) {
            auto& q=l.jobs[up];
            x[119]+=.31f*q.limited;
            x[120]+=.24f*std::max(0,q.n-1);
            x[121]+=.39f*q.hasRare;
            x[122]+=.40f*q.open;
            up=l.slots[up].parent;
        }
        if(context.deadline.useful && j.n)for(int i=0;i<4;++i) {
            auto& tab=context.deadline.functions[id][8<<i];
            x[123+i]=scale(tab.survival);
        }
        x[127]=.10f*(int(s.place.depth)+deep);
        for(auto& a:x)a=std::clamp(a,-5.f,5.f);
        return x;
    }
};
}
