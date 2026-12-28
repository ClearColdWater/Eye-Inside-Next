#pragma once
#include <memory>
#include "reach.hpp"
namespace EyeBelief::submission::guide {
// A spatial message for a hidden frontier, combined with the exact
// near-field collision forecast. The table is read only when a hard-to-
// supply short corridor or missing room occurs in this observation.
struct Remote {
    static constexpr int limit=3;
    std::array<int,limit> ids{};
    std::array<int,Routes::maxGoals> which{};
    std::array<float,limit> initial{},fraction{},background{};
    std::array<std::array<float,cap>,limit> root{};
    std::shared_ptr<const Reach> grid;
    int count=0;
    bool prepared=false;
    static int outcome(T t) {
        constexpr int code[12]={6,-1,11,3,4,9,-1,-1,10,7,8,5};
        return unsigned(t)<12?code[unsigned(t)]:-1;
    }
    static float contact(const Slot& goal,const Box& b) {
        if(!goal.tests[0].intersectWith(b))return -1;
        int f=goal.blocker(b);
        if(goal.code==none)return f==0 || f==4?1.f:0.f;
        if(!f)return -1;
        return f==goal.code+1?1.f:0.f;
    }
    float offered(const Place& p,int k,const Box& b,const Slot& goal) const {
        float u=contact(goal,b);
        if(u>=0)return u;
        if(k<3 || k>=12)return 0;
        u=0;
        eachConnector(p,k,b,[&](int side,Place next,double prob) {
            u+=float(prob)*Reach::discount*grid->score(next,goal);
        });
        return std::min(1.f,u);
    }
    template<class Piece>
    float left(const Piece& room,const Slot& goal) const {
        auto type=room.getPieceType();int k=outcome(type);
        if(k<0)return 0;
        Place head{};
        head.dir=room.direction;head.depth=room.depth;
        float u=0;
        eachConnector(head,k,room.info.boundingBox,[&](int side,Place next,double) {
            if(!side || type==T::ROOM_CROSSING || room.getAttemptedChild(side))
                u+=Reach::discount*grid->score(next,goal);
        });
        return u;
    }
    void prepare(const Layout& l,const Routes& r,const Obs& obs,int closer) {
        if(prepared)return;
        prepared=true;
        which.fill(-1);
        for(int g=0;g<r.goals && count<limit;++g) {
            auto& target=l.slots[r.target[g]];
            if(l.jobs[target.parent].timed || target.parent==closer)continue;
            if(r.initial[g]<=0.f || (!r.refined[g] && r.initial[g]>(target.code<3?.027f:.011f)))continue;
            if(!grid) {
                auto tab=std::make_shared<Reach>();
                if(!tab->read())return;
                grid=std::move(tab);
            }
            int v=count++;
            which[g]=v;ids[v]=g;
            for(int i=2;i<int(l.slots.size());++i) {
                auto& x=l.slots[i];
                if(l.jobs[i].n || x.terminal || x.type==T::LIBRARY || l.ancestor(target.parent,i))continue;
                if(x.code==masked || x.code==flat)
                    root[v][i]=Reach::discount*grid->score(x.place,target);
                else if(x.regular && observation::maxChildCount(O(x.code))) {
                    eachConnector(x.place,x.code,x.box,[&](int side,Place p,double prob) {
                        if(prob<1 && obs.nodes[i].branchAttemptLikelihood)
                            prob=(*obs.nodes[i].branchAttemptLikelihood)[side];
                        root[v][i]+=Reach::discount*float(prob)*grid->score(p,target);
                    });
                }
                initial[v]+=root[v][i];
            }
            fraction[v]=r.initial[g]<.0005f?.74f:.46f;
            background[v]=target.code<3?.0008f+.06f*std::min(.02f,initial[v]):.0048f;
            if(r.refined[g]) {
                fraction[v]=.16f;
                background[v]=.00014f+.065f*std::min(.008f,r.initial[g]);
            }
        }
    }
};
}
