#pragma once
#include "remote.hpp"
namespace EyeBelief::submission::guide {
// Condition the observable part of a supply route on the race to produce
// the blocker before the target. Every route has one common prefix with
// the target. Only independent clocks after their fork contribute.
struct Arrival {
    struct Source {
        int actor;
        bool regular;
        Routes::Lengths lengths;
        std::vector<uint8_t> src,dst;
    };
    struct Goal {
        int g,c;
        float mix,floor;
        std::vector<Source> roots;
    };
    std::vector<Goal> list;
    void prepare(const Layout& l,const Routes& r,const Remote& remote,int closer) {
        for(int g=0;g<r.goals;++g) {
            int c=r.target[g];auto& t=l.slots[c];
            if(l.jobs[t.parent].timed || t.parent==closer || r.initial[g]<=0)continue;
            int v=remote.which[g];
            if(v<0 && r.initial[g]<.0005f)continue;
            Goal q{g,c,v<0?1.f:1.f-remote.fraction[v],
                v<0?(t.code==none?(t.place.depth<=5?.020f:.010f):.008f):remote.background[v]};
            for(int i=2;i<int(l.slots.size());++i) {
                auto& s=l.slots[i];
                for(int k:r.entries[i]) {
                    if((s.regular?r.stems[k].goal:r.actions[k].goal)!=g)continue;
                    int a=s.regular?i:s.parent;
                    int b=t.parent;
                    Source root{a,s.regular,s.regular?r.stems[k].depths:r.actions[k].depths};
                    while(a!=b && a>0 && b>0) {
                        if(a>b){root.src.push_back(uint8_t(a));a=l.slots[a].parent;}
                        else {root.dst.push_back(uint8_t(b));b=l.slots[b].parent;}
                    }
                    if(!root.src.empty() && !root.dst.empty())q.roots.push_back(std::move(root));
                }
            }
            if(!q.roots.empty())list.push_back(std::move(q));
        }
    }
    template<class P,class Pending>
    double race(const P& p,const Pending& pending,const int* pos,double* weights) const {
        auto& l=p.plan();
        double add=0;
        for(auto& goal:list) {
            int c=goal.c,g=goal.g;
            auto& s=l.slots[c];int target=s.parent;
            if(p.status[target]==2 || p.matched(c))continue;
            int dest=target,d=1;
            while(dest>0 && p.status[dest]==0){dest=l.slots[dest].parent;++d;}
            struct Term {int src,dst;float diff;};
            Term terms[40];
            int used=0;
            float raw=0;
            auto apply=[&](const Routes::Lengths& a,int u,int v,int i,int j) {
                float arrival=0,delta=0;
                for(int k=0;k<int(a.mass.size());++k)if(a.mass[k]>0) {
                    int h=std::min(cap,u+k);
                    float x=wins[h][v];
                    arrival+=x*a.mass[k];
                    delta+=(wins[h-1][v]-x)*a.mass[k];
                }
                raw+=arrival;
                if(weights && i>=0 && used<40)terms[used++]={i,j,delta};
            };
            for(auto& r:goal.roots) {
                if(p.status[r.actor]==2 || (r.regular && p.status[r.actor]==1))continue;
                int a=int(r.src.size()),b=int(r.dst.size());
                while(a && p.status[r.src[a-1]]==2)--a;
                while(b && p.status[r.dst[b-1]]==2)--b;
                if(!a || !b)continue;
                int i=r.src[a-1],j=r.dst[b-1];
                bool ready=weights && p.status[i]==1 && p.status[j]==1;
                apply(r.lengths,a,b,ready?pos[i]:-1,ready && b>1?pos[j]:-1);
            }
            for(auto& cursor:p.paths) {
                auto& stem=p.routes->stems[cursor.stem];
                if(stem.goal!=g)continue;
                int i=-1;
                if(weights) {
                    auto found=std::find(pending.begin(),pending.end(),cursor.piece);
                    if(found!=pending.end())i=int(found-pending.begin());
                }
                Routes::Lengths active{};
                for(int k=0;k<5;++k)if(int a=stem.actions[k]) {
                    if(k && !p.branchActive(cursor.piece,k))continue;
                    active.merge(p.routes->actions[a].depths,1.f);
                }
                apply(active,1,d,i,weights && d>1 && p.status[dest]==1?pos[dest]:-1);
            }
            double old=p.openChance(c);
            float rest=std::max(goal.floor,float(old)-goal.mix*std::max(0.f,p.support[g]));
            double h=.25*old+.75*std::min(.98f,rest+goal.mix*raw);
            if(!weights) {
                add+=.86*std::log(h/old);
                continue;
            }
            double scale=.68*goal.mix/h;
            for(int a=0;a<used;++a) {
                auto z=terms[a];
                double w=std::min(scale*z.diff,.82);
                weights[z.src]*=1+w;
                if(z.dst>=0)weights[z.dst]*=1-w;
            }
            if(s.code==none && p.status[target]==1)
                weights[pos[target]]*=std::clamp(.15+.85*old/h,.48,3.);
        }
        return add;
    }
};
}
