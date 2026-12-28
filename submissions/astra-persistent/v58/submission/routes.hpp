#pragma once
#include "layout.hpp"

namespace EyeBelief::submission::guide {

// Coordinates of the connectors of a hypothetical room. This geometry is used
// only to plan a proposal, never to place a particle's actual rooms.
template<class Visit>
void eachConnector(Place p,int o,Box b,Visit&& visit) {
    auto t=types[o];auto d=p.dir;
    bool ns=d==Direction::NORTH || d==Direction::SOUTH;
    bool invert=d==Direction::NORTH || d==Direction::WEST;
    auto straight=[&](int off) {
        int x=ns?b.minX+off:(invert?b.minX-1:b.maxX+1);
        int z=ns?(invert?b.minZ-1:b.maxZ+1):b.minZ+off;
        visit(0,Place{x,b.minY+1,z,d,p.depth+1},1.);
    };
    auto side=[&](int k,bool pos,int y,int off,double attempt=1.) {
        int x=ns?(pos?b.maxX+1:b.minX-1):b.minX+off;
        int z=ns?b.minZ+off:(pos?b.maxZ+1:b.minZ-1);
        auto dir=ns?(pos?Direction::EAST:Direction::WEST):(pos?Direction::SOUTH:Direction::NORTH);
        visit(k,Place{x,b.minY+y,z,dir,p.depth+1},attempt);
    };
    if(t==T::LEFT_TURN || t==T::RIGHT_TURN) {
        bool pos=(d!=Direction::NORTH && d!=Direction::EAST)==(t==T::LEFT_TURN);
        side(0,pos,1,1);
    } else if(t==T::ROOM_CROSSING) {
        straight(4);side(1,false,1,4);side(2,true,1,4);
    } else if(t==T::FIVE_WAY_CROSSING) {
        straight(5);
        side(1,false,invert?5:3,1,.5);side(2,false,invert?3:5,7,.5);
        side(3,true,invert?5:3,1,.5);side(4,true,invert?3:5,7,2./3);
    } else if(t==T::BRANCHABLE_CORRIDOR) {
        straight(1);side(1,false,1,2,.5);side(2,true,1,2,.5);
    } else if(observation::maxChildCount(O(o)))straight(1);
}

// A sparse tree of ways in which an as-yet-unseen branch could supply the
// obstacle needed at a short corridor or a missing connector. The scores
// approximate a race against expansion at the observed endpoint.
struct Routes {
    static constexpr int maxGoals=24;
    static constexpr double discount=.61;
    struct Lengths {
        // Number of hidden expansions needed after the current door.
        std::array<float,10> mass{};
        void merge(const Lengths& b,float scale,int delay=0) {
            for(int i=0;i<10-delay;++i)mass[i+delay]+=b.mass[i]*scale;
        }
        void divide(float scale) {
            for(float& v:mass)v/=scale;
        }
    };
    struct Action {
        Lengths depths;
        int goal=0;
        Place at;
        int next[16]{};
        float potential[16]{};
        float prob[16]{};
        float average=0;
    };
    struct Stem {
        Lengths depths;
        int goal=0;
        int actions[5]{};
        float average=0;
    };
    struct Cursor { int piece,stem; };
    std::vector<Action> actions;
    std::vector<Stem> stems;
    std::array<std::vector<int>,cap> entries;
    std::array<int,cap> number{};
    std::array<int,maxGoals> target{};
    std::array<float,maxGoals> initial{};
    std::array<bool,maxGoals> refined{};
    int goals=0;
    int visited=0;
    struct Builder {
        Routes& out;
        const Layout& l;
        const Obs& obs;
        const Slot& s;
        int goal;
        Box trail[8];
        bool collision(const Box& b,int depth,int exclude) const {
            if(!canStrongholdGoDeeper(b))return true;
            for(int j=0;j<depth;++j)if(b.intersectWith(trail[j]))return true;
            if(!exclude)return find_intersecting(l.boxes,b)!=-1;
            for(int j=0;j<int(l.slots.size());++j)if(j!=exclude && l.slots[j].reserved && b.intersectWith(l.slots[j].box))return true;
            return false;
        }
        bool plausible(Place p,int steps) const {
            const auto& b=s.tests[0];
            int dx=std::max(0,std::max(p.x-b.maxX,b.minX-p.x));
            int dz=std::max(0,std::max(p.z-b.maxZ,b.minZ-p.z));
            if(dx+dz>21+15*(steps-1))return false;
            if(s.code<3) {
                if(p.y-1-6*steps>b.minY || p.y-1+2*(steps-1)<b.minY)return false;
            } else if(p.y-1-6*steps>b.maxY || p.y+9+2*(steps-1)<b.minY)return false;
            if(steps==1) {
                Box big=p.test(9);
                big.expandTo(p.test(8));big.expandTo(p.test(3));
                if(!big.intersectWith(b))return false;
            }
            return !p.doomed();
        }
        int fromRoom(Place p,int code,const Box& b,int depth,int left,int observed,double reach) {
            if(!left || reach<.000035 || out.visited>170000)return 0;
            Stem stem;stem.goal=goal;
            eachConnector(p,code,b,[&](int k,Place q,double rate){
                if(observed && rate<1 && obs.nodes[observed].branchAttemptLikelihood)
                    rate=(*obs.nodes[observed].branchAttemptLikelihood)[k];
                if(rate<=0 || !plausible(q,left))return;
                int a=fromDoor(q,depth,left,0,reach*rate);
                if(a){stem.actions[k]=a;stem.average+=float(rate*discount)*out.actions[a].average;
                    stem.depths.merge(out.actions[a].depths,float(rate));
                }
            });
            if(stem.average<.00003f)return 0;
            if(stem.average>1)stem.depths.divide(stem.average);
            stem.average=std::min(1.f,stem.average);
            out.stems.push_back(stem);
            return int(out.stems.size())-1;
        }
        int fromDoor(Place p,int depth,int left,int observed,double reach) {
            ++out.visited;
            Action a;a.at=p;a.goal=goal;
            if(collision(p.test(0),depth,observed))return 0;
            uint32_t m=0;
            for(int j=1;j<10;++j)if(collision(p.test(j),depth,observed))m|=1u<<j;
            auto key=IS::assignedCollisionMaskIdx[m&511];
            if(key>=IS::MAX_COLLISION_MASK_IDX)return 0;
            auto w=IS::getPieceTypeProbabilityByAttemptOrder<double>(IS::getLandingWeight(IS::getTamedDepth(p.depth),noLast,key,0));
            double total=0;
            for(int k=3;k<15;++k) {
                if(observed && !(l.slots[observed].visible & (1u<<k)))continue;
                if((k==12 && !(m&512)) || (k==13 && (m&512)))continue;
                int t=int(types[k]);
                auto lim=PieceTypeSelection::instanceLimit(types[k]);
                if(lim && l.reserved[t]>=lim)continue;
                double prob=w[order[t]];
                if(!(prob>0))continue;
                total+=prob;
                a.prob[k]=float(prob);
                Box b=p.actual(k);
                if(s.tests[0].intersectWith(b)) {
                    int f=s.blocker(b);
                    if(s.code==none?(f==0 || f==4):f==s.code+1)a.potential[k]=1;
                    if(f || a.potential[k]) {
                        a.average+=float(prob)*a.potential[k];
                        a.depths.mass[0]+=float(prob)*a.potential[k];
                        continue;
                    }
                }
                if(left>1 && k<12) {
                    trail[depth]=b;
                    int st=fromRoom(p,k,b,depth+1,left-1,0,reach*prob);
                    if(st) {
                        a.next[k]=st;
                        a.potential[k]=out.stems[st].average;
                        a.depths.merge(out.stems[st].depths,float(prob),1);
                        a.average+=float(prob)*a.potential[k];
                    }
                }
            }
            if(a.average<.000015f || total<=0)return 0;
            for(float& v:a.prob)v/=float(total);
            a.average/=float(total);
            a.depths.divide(float(total));
            out.actions.push_back(a);
            return int(out.actions.size())-1;
        }
        void root(int i,int steps) {
            const auto& x=l.slots[i];
            if(l.jobs[i].n || x.terminal || x.code==libraries || x.code>flat)return;
            if(x.code==masked || x.code==flat) {
                if(!plausible(x.place,steps))return;
                int a=fromDoor(x.place,0,steps,i,1);
                if(a){
                    out.entries[i].push_back(a);
                    out.initial[goal]+=discount*out.actions[a].average;
                }
            } else if(x.regular && observation::maxChildCount(O(x.code))) {
                int st=fromRoom(x.place,x.code,x.box,0,steps,i,1);
                if(st){
                    out.entries[i].push_back(st);
                    out.initial[goal]+=out.stems[st].average;
                }
            }
        }
    };
    void build(const Layout& l,const Obs& obs) {
        number.fill(-1);
        actions.emplace_back();stems.emplace_back();
        for(int phase=0;phase<2;++phase)for(int c:l.loose) {
            if(goals>=maxGoals || visited>=170000)return;
            auto& s=l.slots[c];
            if((s.code==none)!=(phase==1))continue;
            int g=goals++;
            number[c]=g;target[g]=c;
            Builder b{*this,l,obs,s,g,{}};
            int steps=s.code==none?3:4;
            for(int i=2;i<int(l.slots.size());++i)b.root(i,steps);
        }
    }
};
}
