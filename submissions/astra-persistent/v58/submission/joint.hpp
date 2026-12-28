#pragma once
#include "routes.hpp"

namespace EyeBelief::submission::guide {
// A single hidden branch can account for two observed end pieces.
// Link only actions whose entire prefix is identical. Conditional on a
// particular new room, contacts on different child doors are approximated
// as independent; a contact on the same door is integrated recursively.
struct Joint {
    static constexpr int limit=10;
    struct Pair {
        int a,b;
        float initial,quality;
    };
    struct Door {
        int first,second,pair;
        float value=0;
        float future[16]{};
    };
    struct Room {
        int first,pair;
        float value=0;
        float part[5]{};
    };
    struct Tree {
        std::vector<Door> doors;
        std::vector<Room> rooms;
        Pair edge{};
        float door(const Routes& r,int a,int b) {
            const auto& x=r.actions[a];const auto& y=r.actions[b];
            Door d{a,b,0};
            for(int k=0;k<15;++k)if(x.potential[k]>0 && y.potential[k]>0) {
                float u=0;
                if(!x.next[k])u=y.potential[k];
                else if(!y.next[k])u=x.potential[k];
                else u=room(r,x.next[k],y.next[k],types[k],nullptr);
                d.future[k]=u;
                d.value+=.5f*(x.prob[k]+y.prob[k])*u;
            }
            if(d.value>1.e-12f)doors.push_back(d);
            return d.value;
        }
        float room(const Routes& r,int a,int b,T t,const Obs::Node* known) {
            const auto& x=r.stems[a];const auto& y=r.stems[b];
            Room item{a,0};float left=0,right=0;
            for(int k=0;k<5;++k) {
                int u=x.actions[k],v=y.actions[k];
                if(!u && !v)continue;
                float rate=k==0 || t==T::ROOM_CROSSING?1.f:k==4?2.f/3:.5f;
                if(rate<1.f && known && known->branchAttemptLikelihood)
                    rate=float((*known->branchAttemptLikelihood)[k]);
                if(u && v) {
                    item.part[k]=float(Routes::discount)*door(r,u,v);
                    item.value+=rate*item.part[k];
                }
                float l=u?rate*float(Routes::discount)*r.actions[u].average:0;
                float q=v?rate*float(Routes::discount)*r.actions[v].average:0;
                item.value+=l*right+q*left;
                left+=l;right+=q;
            }
            if(item.value>1.e-12f)rooms.push_back(item);
            return std::min(1.f,item.value);
        }
        void build(const Layout& l,const Routes& r,const Obs& obs,int g,int h) {
            float value=0;
            for(int i=2;i<int(l.slots.size());++i)if(r.entries[i].size()>=2) {
                int a=0,b=0;auto& s=l.slots[i];
                for(int k:r.entries[i]) {
                    int goal=s.regular?r.stems[k].goal:r.actions[k].goal;
                    if(goal==g)a=k;
                    if(goal==h)b=k;
                }
                if(!a || !b)continue;
                if(s.regular)value+=room(r,a,b,s.type,&obs.nodes[i]);
                else value+=float(Routes::discount)*door(r,a,b);
            }
            float q=value/((r.initial[g]+.0004f)*(r.initial[h]+.0004f));
            edge={g,h,value,q};
        }
    };
    std::vector<Pair> pairs;
    std::vector<std::vector<Door>> byDoor;
    std::vector<std::vector<Room>> byRoom;
    std::array<float,limit> start{};
    unsigned disjoint[limit]{};
    void build(const Layout& l,const Routes& r,const Obs& obs,int closer) {
        if(r.goals<2)return;
        std::vector<Tree> trees;
        for(int g=0;g<r.goals;++g) {
            auto& s=l.slots[r.target[g]];
            if(s.code>=3 || r.initial[g]<=0)continue;
            for(int h=g+1;h<r.goals;++h) {
                auto& t=l.slots[r.target[h]];
                if(r.initial[h]<=0 || l.jobs[t.parent].timed || t.parent==closer)continue;
                Tree x;x.build(l,r,obs,g,h);
                if(x.edge.quality>.32f && x.edge.initial>1.e-9f)trees.push_back(std::move(x));
            }
        }
        if(trees.empty())return;
        std::stable_sort(trees.begin(),trees.end(),[](auto& a,auto& b){return a.edge.quality>b.edge.quality;});
        byDoor.resize(r.actions.size());byRoom.resize(r.stems.size());
        for(auto& tree:trees) {
            int i=int(pairs.size());
            auto& p=tree.edge;
            for(int j=0;j<i;++j) {
                auto& q=pairs[j];
                if(p.a!=q.a && p.a!=q.b && p.b!=q.a && p.b!=q.b)disjoint[i]|=1u<<j;
            }
            start[i]=p.initial;pairs.push_back(p);
            for(auto& d:tree.doors){d.pair=i;byDoor[d.first].push_back(d);}
            for(auto& m:tree.rooms){m.pair=i;byRoom[m.first].push_back(m);}
            if(pairs.size()==limit)break;
        }
    }
    template<class P>
    double bonus(const P& p)const {
        auto& l=p.plan();
        auto& r=*p.routes;
        double values[limit]{},sum=0;
        for(int i=0;i<int(pairs.size());++i) {
            auto& q=pairs[i];
            if(p.jointMass[i]<=1.e-11f)continue;
            int a=r.target[q.a],b=r.target[q.b];
            if(p.status[l.slots[a].parent]==2 || p.status[l.slots[b].parent]==2 ||
               p.matched(a) || p.matched(b))continue;
            double joint=p.jointMass[i];
            double base=p.openChance(a)*p.openChance(b);
            double value=.88*joint/(base+1.e-11);
            double other=1;
            for(unsigned m=disjoint[i];m;m&=m-1)other+=values[std::countr_zero(m)];
            sum+=other*value;values[i]=value;
        }
        return sum>0?.81*std::log1p(sum):0.;
    }
};
}
