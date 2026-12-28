#pragma once
#include "remote.hpp"
#include <queue>

namespace EyeBelief::submission::guide {
// Best-first search for observed short-corridor contacts. Unlike the
// free-space heuristic, every expanded prefix retains its own collision trail.
// The search only supplies approximate masses to proposals and potentials.
struct DeepSearch {
    Routes& r;
    const Layout& l;
    const Obs& obs;
    const Reach& grid;
    int g;
    const Slot& target;
    static constexpr int depthLimit=10;
    struct Node {
        Place p;
        int parent,owner;
        int type,side,depth;
        float attempt,reach,importance;
        unsigned serial;
        bool operator<(const Node& b)const {
            return importance==b.importance ? serial>b.serial : importance<b.importance;
        }
    };
    struct Detail {
        Node node;
        Routes::Action a;
        float prob[16]{};
    };
    std::priority_queue<Node> queue;
    std::vector<Detail> done;
    unsigned orderId=0;
    int budget;
    DeepSearch(Routes& r,const Layout& l,const Obs& o,const Reach& h,int g,int n)
          :r(r),l(l),obs(o),grid(h),g(g),target(l.slots[r.target[g]]),budget(n){
        done.reserve(n+1);
    }
    bool hit(const Box& b)const {
        if(!target.tests[0].intersectWith(b))return false;
        int f=target.blocker(b);
        return target.code==none?(f==0 || f==4):f==target.code+1;
    }
    void push(Place p,int parent,int owner,int type,int side,int depth,float attempt,float reach) {
        if(reach<1.e-9f || p.doomed())return;
        float u=grid.score(p,target);
        // The table assumes empty space. A small corridor on contact
        // with an existing room can itself be the required obstruction.
        if(target.tests[14].intersectWith(p.test(13)) &&
            (target.code==none || p.y==target.place.y))
            u=std::max(u,.125f);
        if(depth>1 && u*reach<4.e-10f)return;
        queue.push(Node{p,parent,owner,type,side,depth,attempt,reach,std::max(u,.00000005f)*reach,++orderId});
    }
    void seed() {
        for(int i=2;i<int(l.slots.size());++i) {
            auto& x=l.slots[i];
            if(l.jobs[i].n || x.terminal || x.type==T::LIBRARY || l.ancestor(target.parent,i))continue;
            if(x.code==masked || x.code==flat) {
                push(x.place,-1,i,-1,-1,1,1.f,1.f);
            } else if(x.regular && observation::maxChildCount(O(x.code))) {
                eachConnector(x.place,x.code,x.box,[&](int k,Place p,double rate) {
                    if(rate<1 && obs.nodes[i].branchAttemptLikelihood)rate=(*obs.nodes[i].branchAttemptLikelihood)[k];
                    if(rate>0)push(p,-1,i,-1,k,1,float(rate),float(rate));
                });
            }
        }
    }
    void expand(const Node& n) {
        const auto& p=n.p;
        int id=int(done.size());
        int observed=n.parent<0 && n.side<0?n.owner:0;
        Box trail[depthLimit];
        int len=0;
        for(auto* cur=&n;cur->parent>=0;) {
            auto& q=done[cur->parent].node;
            trail[len++]=q.p.actual(cur->type);
            cur=&q;
        }
        auto collide=[&](const Box& b){
            if(!canStrongholdGoDeeper(b))return true;
            for(int j=0;j<len;++j)if(trail[j].intersectWith(b))return true;
            if(!observed)return find_intersecting(l.boxes,b)!=-1;
            for(int j=0;j<int(l.slots.size());++j)
                if(j!=observed && l.slots[j].reserved && l.slots[j].box.intersectWith(b))return true;
            return false;
        };
        if(collide(p.test(0))) {
            if(observed && !(l.slots[observed].visible&7))return;
            if(!target.tests[0].intersectWith(p.test(13)))return;
            auto other=p.test(14);
            if(other.minY<=1)return;
            float success[3]{};
            auto qualify=[&](const Box& box,float strength) {
                if(box.minY!=other.minY || !other.intersectWith(box))return;
                for(int k=2;k>=0;--k)if(!box.intersectWith(p.test(10+k))) {
                    if(hit(p.actual(k)))success[k]=std::max(success[k],strength);
                    break;
                }
            };
            for(int j=0;j<len;++j)qualify(trail[j],.97f);
            for(int j=0;j<int(l.slots.size());++j)if(j!=observed && j!=r.target[g]) {
                auto& x=l.slots[j];
                if(x.reserved || x.code<3)qualify(x.box,x.exact?.81f:.50f);
            }
            float z=std::max({success[0],success[1],success[2]});
            if(z>0) {
                auto& v=done.emplace_back();v.node=n;auto& a=v.a;
                a.at=p;a.goal=g;a.average=z;a.depths.mass[0]=z;
                for(int k=0;k<3;++k)if(success[k]>0){a.potential[k]=1;a.prob[k]=z;}
            }
            return;
        }
        unsigned mask=0;
        for(int j=1;j<10;++j)if(collide(p.test(j)))mask|=1u<<j;
        auto m=IS::assignedCollisionMaskIdx[mask&511];
        if(m>=IS::MAX_COLLISION_MASK_IDX)return;
        auto w=IS::getPieceTypeProbabilityByAttemptOrder<double>(IS::getLandingWeight(IS::getTamedDepth(p.depth),noLast,m,0));
        auto w2=IS::getPieceTypeProbabilityByAttemptOrder<double>(IS::getLandingWeight(IS::getTamedDepth(p.depth),noLast,m,192));
        auto& v=done.emplace_back();v.node=n;
        auto& a=v.a;a.at=p;a.goal=g;
        float z=0;
        for(int k=3;k<15;++k) {
            if(observed && !(l.slots[observed].visible&(1u<<k)))continue;
            if((k==12 && !(mask&512)) || (k==13 && (mask&512)))continue;
            int t=int(types[k]);auto lim=PieceTypeSelection::instanceLimit(types[k]);
            if(lim && l.reserved[t]>=lim)continue;
            double prob=.58*w[order[t]]+.42*w2[order[t]];
            if(lim && !observed)prob*=.86;
            z+=v.prob[k]=float(prob);
        }
        if(z<=0)return;
        for(int k=3;k<15;++k)if(v.prob[k]>0) {
            float prob=(v.prob[k]/=z);a.prob[k]=prob;
            auto b=p.actual(k);
            if(target.tests[0].intersectWith(b)) {
                if(hit(b)) {
                    a.potential[k]=1;
                    a.average+=prob;
                    a.depths.mass[0]+=prob;
                    continue;
                }
                if(target.blocker(b))continue;
            }
            if(k>=12 || n.depth>=depthLimit)continue;
            eachConnector(p,k,b,[&](int side,Place q,double rate){
                push(q,id,0,k,side,n.depth+1,float(rate),n.reach*prob*float(rate)*.72f);
            });
        }
    }
    void run() {
        seed();
        for(int j=0;j<budget && !queue.empty();++j) {
            Node current=queue.top();queue.pop();
            expand(current);
        }
        // Fold child messages into their parent, retaining only productive paths.
        auto actionBase=r.actions.size(),stemBase=r.stems.size();
        std::array<int,cap> roots{};
        float mass=0;
        auto connect=[&](int& index,int side,int action,float rate){
            if(!index) {
                index=int(r.stems.size());
                r.stems.emplace_back().goal=g;
            }
            auto& s=r.stems[index];auto& a=r.actions[action];
            s.actions[side]=action;
            s.average+=rate*float(Routes::discount)*a.average;
            s.depths.merge(a.depths,rate);
        };
        for(int j=int(done.size())-1;j>=0;--j) {
            auto& d=done[j];auto& a=d.a;auto& node=d.node;
            for(int k=3;k<12;++k)if(a.next[k]) {
                auto& s=r.stems[a.next[k]];
                if(s.average>1.f){s.depths.divide(s.average);s.average=1;}
                a.potential[k]=s.average;
                a.average+=s.average*d.prob[k];
                a.depths.merge(s.depths,d.prob[k],1);
            }
            if(a.average<.00000001f)continue;
            int h=int(r.actions.size());r.actions.push_back(a);
            if(node.parent>=0)connect(done[node.parent].a.next[node.type],node.side,h,node.attempt);
            else {
                if(node.side<0)roots[node.owner]=h;
                else connect(roots[node.owner],node.side,h,node.attempt);
                mass+=float(Routes::discount)*a.average*node.attempt;
            }
        }
        if(mass<std::max(1.e-9f,.24f*r.initial[g])) {
            r.actions.resize(actionBase);r.stems.resize(stemBase);return;
        }
        for(int i=2;i<int(l.slots.size());++i) {
            std::erase_if(r.entries[i],[&](int k){return (l.slots[i].regular?r.stems[k].goal:r.actions[k].goal)==g;});
            if(roots[i])r.entries[i].push_back(roots[i]);
        }
        r.initial[g]=mass;r.refined[g]=true;
    }
    static void refine(Routes& r,const Layout& l,const Obs& obs,Remote& remote) {
        int left=4;
        for(int g=0;g<r.goals && left;++g) {
            auto& s=l.slots[r.target[g]];
            if(s.code>=3 || r.initial[g]>.025f)continue;
            if(!remote.grid) {
                auto tab=std::make_shared<Reach>();
                if(!tab->read())return;
                remote.grid=std::move(tab);
            }
            DeepSearch q(r,l,obs,*remote.grid,g,r.initial[g]<.002f?7700:3400);
            q.run();
            --left;
        }
    }
};
}
