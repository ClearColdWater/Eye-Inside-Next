#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <vector>
#include "../sampler/proposal/ConstrainedStrongholdSkeleton.hpp"

namespace EyeBelief::submission::guide {
using namespace EyeBelief::gen;
using IS::ObservationIndex;
using O = observation::PieceTypeOutcome;
using T = PieceType;
using Box = MutableBoundingBox;
using Obs = observation::Observation<double>;
constexpr int cap = 112; // the last exploration reveals at most five nodes
constexpr int none = 15;
constexpr int masked = 16;
constexpr int flat = 17;
constexpr int libraries = 18;
constexpr int other = 19;
constexpr unsigned noLast = 1;
constexpr auto types = [] {
    std::array<T,16> a{};
    for(int i=0;i<16;++i) a[i]=observation::pieceTypeOutcomeToTrueType(O(i));
    return a;
}();
constexpr auto order = [] {
    std::array<unsigned,16> a{};
    a.fill(11);
    for(unsigned i=0;i<11;++i)a[unsigned(PieceTypeSelection::attemptOrder[i])] = i;
    return a;
}();

struct Place {
    int x=0, y=0, z=0;
    Direction dir{};
    uint32_t depth=0;
    Box test(unsigned k) const {
        if(k<9)return IS::getCollisionCheckBox(IS::CollisionCheckBoxType(k),x,y,z,dir);
        if(k==9)return Box::getComponentToAddBoundingBox(x,y,z,-4,-1,0,14,11,15,dir);
        return Box::getComponentToAddBoundingBox(x,y,z,-1,-1,0,5,5,int(k)-10,dir);
    }
    Box actual(unsigned o) const {
        if(o<3)return test(11+o);
        if(o==13)return test(9);
        return test(unsigned(IS::getAssignedCollisionCheckBoxType(types[o])));
    }
    bool doomed() const { return depth>51 || std::abs(x-2)>112 || std::abs(z-2)>112; }
};

// Reuse the same placement functions as the benchmark to capture attachment
// points, including those where the required outcome is no room.
struct Survey : IS::stronghold::ConstrainedStrongholdSkeleton<double> {
    std::array<Place,cap> slots{};
    std::optional<StrongholdPieceInfo> decideNextPieceInfo(
        int x,int y,int z,Direction d,uint32_t depth,ObservationIndex id) override {
        if(id.obsIdx>=0)slots[id.obsIdx]={x,y,z,d,depth};
        return ConstrainedStrongholdSkeleton::decideNextPieceInfo(x,y,z,d,depth,id);
    }
    void onPieceDoomed(int x,int y,int z,Direction d,uint32_t depth,ObservationIndex id) const override {
        if(id.obsIdx>=0)doomed[id.obsIdx]={x,y,z,d,depth};
    }
    mutable std::array<Place,cap> doomed{};
};

// Low 10 bits indicate collision. The fallback short corridor depends on
// the FIRST intersecting room, so keep this code separately, in insertion order.
using Mask = uint16_t;
inline Mask combine(Mask a,Mask b) {
    return (a&0x1c00) ? Mask(a|(b&1023)) : Mask(a|b);
}
struct Change { uint16_t index; Mask mask; };

struct Slot {
    int code=other;
    T type=T::UNKNOWN;
    unsigned depth=0;
    int parent=-1;
    int last=noLast;
    unsigned attempt=11, limitBit=0;
    uint32_t visible=0;
    bool regular=false, reserved=false, exact=false, updates=false, forcedNone=false;
    bool terminal=false, hasSource=false;
    int source=-1,choice=-1;
    double delay=1;
    double branch=1;
    Place place;
    Box box;
    std::array<Box,15> tests;
    Box region;
    Mask siblings=0, initial=0;
    std::vector<Change> changes;
    uint16_t allowed=0xffff;
    int blocker(const Box& b) const {
        if(!tests[14].intersectWith(b))return 0;
        if(b.minY==tests[14].minY && b.minY>1)
            for(int j=3;j>=1;--j)
                if(!tests[9+j].intersectWith(b))return j;
        return 4;
    }
    Mask intersects(const Box& b) const {
        if(!region.intersectWith(b))return 0;
        Mask m=blocker(b)<<10;
        for(int i=0;i<10;i++)m|=int(tests[i].intersectWith(b))<<i;
        return m;
    }
    // Cheap conditional probability of the observation at this connector.
    // Used only as a proposal score. The sampler calculates the actual mass.
    double probability(Mask m,unsigned previous,unsigned limits) const {
        if(forcedNone || limits==255)return code==none || code==flat ? 1:0;
        if(code==flat || code==other)return 1;
        if(code<3 && int(m>>10)!=code+1)return 0;
        if(code==none && (m>>10)>0 && (m>>10)<4)return 0;
        if((code==12 && !(m&512)) || (code==13 && (m&512)))return 0;
        if(m&1)return code==none || code<3 ? 1:0;
        const unsigned key=IS::assignedCollisionMaskIdx[m&511];
        if(key>=IS::MAX_COLLISION_MASK_IDX)return .1;
        auto a=IS::getLandingWeight(depth,previous,key,limits);
        double inv=1./a[12], f=a[11]*inv;
        if(attempt==11 && code!=masked)return (f*f)*(f*f)*f;
        double fac=inv*(1+f*(1+f*(1+f*(1+f))));
        if(code==masked) {
            int w=0;
            for(int k:{0,1,2,3,6,8})
                if(allowed&(1u<<k))w+=a[k];
            return fac*w;
        }
        return fac*a[attempt];
    }
};

inline constexpr auto bitFor=[] {
    std::array<unsigned,16> bits{};
    for(int i=0;i<8;++i)bits[unsigned(PieceTypeSelection::attemptOrder[IS::hasLimitPieceTypesByAttemptOrder[i]])]=1u<<i;
    return bits;
}();
struct Choice {
    int pos=0;
    unsigned possible=0;
    Mask rest[16][5]{};
};
struct Job {
    int choice=-1;
    int n=0,need=0,limited=0;
    int child[5]{};
    double branch=1, mass=1, inv=1, logMass=0;
    unsigned first=0;
    int firstType=-1, finalType=-1;
    int addProductive=0, addKnown=0, addSame=0;
    bool hasRare=false;
    bool endCandidate=true;
    int open=0;
    double logDelay=0;
    bool timed=false;
    double rate=1;
    std::vector<uint8_t> path;
};

struct Bits {
    uint64_t a=0,b=0;
    void set(unsigned id) {
        if(id<64)a|=uint64_t{1}<<id;
        else b|=uint64_t{1}<<(id-64);
    }
    void reset(unsigned id) {
        if(id<64)a&=~(uint64_t{1}<<id);
        else b&=~(uint64_t{1}<<(id-64));
    }
    bool overlaps(Bits x) const { return ((a&x.a)|(b&x.b))!=0; }
};
struct Cell {
    std::vector<uint8_t> observers;
    Bits reserved;
    bool nearTarget=false;
};
struct Index {
    static constexpr int width=24,height=9;
    std::vector<Cell> cells;
    static int xz(int x){return std::clamp((x+144)/12,0,width-1);}
    static int y(int x){return std::clamp(x/12,0,height-1);}
    const Cell& get(int a,int b,int c) const {return cells[(y(b)*width+xz(c))*width+xz(a)];}
    template<class Fn> void cover(Box b,int dr,int dy,Fn visit) {
        for(int h=y(b.minY-dy);h<=y(b.maxY+dy);++h)
            for(int z=xz(b.minZ-dr);z<=xz(b.maxZ+dr);++z)
                for(int x=xz(b.minX-dr);x<=xz(b.maxX+dr);++x)
                    visit(cells[(h*width+z)*width+x]);
    }
};

// Probability that a chain with a remaining unit-rate expansions
// fires before an independent chain with b remaining expansions.
inline constexpr auto wins=[]{
    std::array<std::array<float,cap+1>,cap+1> w{};
    w[0].fill(1.f);
    for(int i=1;i<=cap;++i)
        for(int j=1;j<=cap;++j)w[i][j]=.5f*(w[i-1][j]+w[i][j-1]);
    return w;
}();
struct Gate {
    int connector;
    std::vector<uint8_t> src,dst;
    double alt;
};
struct Layout {
    std::vector<Slot> slots;
    std::vector<Job> jobs;
    std::vector<int> loose, timed, shorts;
    std::vector<Gate> gates;
    std::vector<Choice> choices;
    std::array<uint8_t,16> reserved{};
    std::array<Mask,cap> initMask{};
    SoABoundingBox boxes;
    Index index;
    Bits held;
    int count=0, demands=0,required=0;
    bool training=false;
    double initialDebt=0;
    bool enabled=false;
    static double branches(const Obs::Node& node,T t) {
        if(!node.branchAttemptLikelihood)return 1;
        double p=1;
        for(unsigned k=1;k<=(t==T::FIVE_WAY_CROSSING?4u:2u);++k) {
            double l=(*node.branchAttemptLikelihood)[k];
            p*=k==4?(1+l)/3:.5;
        }
        return p;
    }
    bool ancestor(int a,int b) const {
        while(b>a)b=slots[b].parent;
        return b==a;
    }
    void build(const Obs& obs,const std::vector<T>& determined) {
        int n=int(obs.nodes.size());
        if(n<2 || n>cap || !obs.starterDirection || obs.nodes[0].ch[0]!=1)return;
        Survey survey;
        survey.build(obs,determined);
        slots.resize(n);jobs.resize(n);
        for(int i=0;i<n;++i) {
            Slot& s=slots[i];const auto& node=obs.nodes[i];Job& j=jobs[i];
            s.type=determined[i];
            s.place=survey.slots[i];
            if(survey.doomed[i].depth)s.place=survey.doomed[i];
            if(i>0 && !s.place.depth)return;
            s.depth=IS::getTamedDepth(s.place.depth);
            s.forcedNone=s.place.doomed();
            s.branch=branches(node,s.type);
            for(int k=0;k<16;++k)if(node.outcomeLikelihood[k]>0)s.visible|=1u<<k;
            if(std::popcount(s.visible)==1)s.code=std::countr_zero(s.visible);
            if(s.visible==0xffff)s.code=flat;
            if(s.visible==0x3000)s.code=libraries;
            if(s.visible==((1u<<3)|(1u<<4)|(1u<<5)|(1u<<6)|(1u<<7)|(1u<<10)))s.code=masked;
            if(i==0)s.code=7;
            if(i==1)s.code=11;

            for(int k:node.ch)if(k>=0){
                slots[k].parent=i;
                j.child[j.n++]=k;
            }
            if(i>0 && j.n)++count;
            if(i>=2 && PieceTypeSelection::instanceLimit(s.type)>0)++reserved[unsigned(s.type)];
            if(i>=2 && s.code!=flat)++demands;
        }
        for(int i=0;i<n;++i) {
            auto& s=slots[i];
            s.regular=s.code>=3 && s.code<=14;
            s.reserved=s.regular || s.code==masked || s.code==libraries;
            s.exact=s.regular || s.code<3;
            s.updates=s.regular || s.code==libraries;
            if(s.updates) {
                s.last=IS::getTamedPieceType(s.type);
                s.attempt=order[unsigned(s.type)];
                for(int b=0;b<8;++b)
                    if(IS::hasLimitPieceTypesByAttemptOrder[b]==s.attempt)s.limitBit=1u<<b;
            }
            for(int k=0;k<15;++k)s.tests[k]=s.place.test(k);
            s.region=s.tests[0];
            for(int k=0;k<10;++k) {
                s.region.expandTo(s.tests[k]);
                if(!canStrongholdGoDeeper(s.tests[k]))s.initial|=1<<k;
            }
            if(i==0)s.box=Box(2,64,2,6,74,6);
            else if(s.exact)s.box=s.place.actual(s.code);
            else if(s.code==libraries)s.box=s.tests[7];
            else s.box=s.tests[0];
            if(s.reserved)boxes.push_back(s.box);
        }
        for(int i=0;i<n;++i) {
            Slot& s=slots[i];
            if(i>=2 && s.code==masked){
                for(int k:{0,1,2,3,6,8}) {
                    Box test=s.tests[unsigned(IS::getAssignedCollisionCheckBoxType(PieceTypeSelection::attemptOrder[k]))];
                    for(int b=0;b<n;++b)if(b!=i && slots[b].reserved && test.intersectWith(slots[b].box))
                        s.allowed&=~(1<<k);
                }
            }
            if(s.reserved || s.code<3) {
                for(int k=2;k<n;++k)if(k!=i) {
                    Mask m=slots[k].intersects(s.box);
                    if(m)s.changes.push_back({uint16_t(k),m});
                }
            }
            if(i>=2)initMask[i]=s.initial;
        }
        for(int i=1;i<n;++i) {
            Job& j=jobs[i];
            for(int a=0;a<j.n;++a) {
                int k=j.child[a];
                auto& s=slots[k];j.branch*=s.branch;
                if(!(s.visible & (1u<<none)))++j.need,++required;
                if(s.limitBit)++j.limited;
                if(!j.first && s.updates)j.first=1u<<s.last;
                else if(!j.first && (s.code==masked || s.code==flat || s.code==other))j.first=1u<<16;
                j.hasRare|=s.code<3 || s.code==none || s.code==12;
                j.endCandidate &= s.code==none || s.code==flat;
                s.terminal = s.code<3 || s.code==none;
                for(int b=0;b<a;++b) {
                    auto& q=slots[j.child[b]];
                    if(q.reserved || q.code<3)s.siblings=combine(s.siblings,s.intersects(q.box));
                }
            }
            if(j.hasRare)for(int a=0;a<j.n;++a) {
                auto& s=slots[j.child[a]];
                if(!s.terminal || s.forcedNone)continue;
                bool guaranteed=false;
                for(int b=0;b<n;++b) {
                    auto& t=slots[b];
                    if(!(t.reserved || t.code<3) || ancestor(j.child[a],b))continue;
                    Mask m=s.intersects(t.box);
                    if(!(m&1))continue;
                    int v=m>>10;
                    if(s.code==none ? v==0||v==4 : v==s.code+1) {
                        if(t.parent!=i && !ancestor(i,t.parent)) {
                            if(s.source==-1)s.source=t.parent;
                            else if(s.source!=t.parent)s.source=-2;
                        }
                        s.hasSource=true;
                        guaranteed |= ancestor(b,i) || (t.parent==i && b<j.child[a]);
                    }
                }
                if(!s.hasSource) {
                    ++j.open;
                    loose.push_back(j.child[a]);
                }
                s.delay=guaranteed ? 1 : s.hasSource ? .7 : s.code==none?.035:.065;
                j.logDelay+=std::log(s.delay);
            }
            if(j.endCandidate && j.open) {
                j.logDelay=0;
                j.timed=true;
                timed.push_back(i);
                for(int p=i;p>0;p=slots[p].parent)j.path.push_back(p);
            }
        }
        for(int k=2;k<n;++k) {
            auto& s=slots[k];
            if(s.code<3)shorts.push_back(k);
            if(s.source<1 || s.delay==1 || jobs[s.parent].timed)continue;
            int a=s.source,b=s.parent;
            Gate g{k,{},{},s.code<3?.035:jobs[s.parent].endCandidate?.15:.055};
            while(a!=b && a>0 && b>0) {
                if(a>b) { g.src.push_back(a);a=slots[a].parent; }
                else { g.dst.push_back(b);b=slots[b].parent; }
            }
            if(!g.src.empty() && !g.dst.empty())gates.push_back(std::move(g));
        }
        // Approximate how revealing a single expansion changes the
        // competition to be the next successful placement.
        for(auto& j:jobs) {
            if(j.first && j.first<(1u<<16))j.firstType=std::countr_zero(j.first);
            for(int a=0;a<j.n;++a) {
                auto& s=slots[j.child[a]];
                if(s.updates)j.finalType=s.last;
                else if(s.code==flat || s.code==masked || s.code==other)j.finalType=-1;
            }
            if(j.finalType<0)continue;
            j.addProductive=-1;
            j.addKnown=-int(j.firstType>=0);
            j.addSame=-int(j.firstType==j.finalType);
            for(int a=0;a<j.n;++a) {
                int c=j.child[a];auto& s=slots[c];auto& next=jobs[c];
                if(next.n) {
                    j.addKnown+=bool(next.first && next.first<(1u<<16));
                    j.addSame+=next.first==(1u<<j.finalType);
                    j.addProductive+=!next.endCandidate && next.first;
                } else if(!s.terminal && s.type!=T::LIBRARY && s.type!=T::PORTAL_ROOM)++j.addProductive;
            }
        }
        // Broad phase only. Actual tests use the exact inclusive boxes above.
        index.cells.resize(Index::width*Index::width*Index::height);
        for(int i=2;i<n;++i) {
            auto& s=slots[i];
            index.cover(s.region,8,6,[&](Cell& cell){cell.observers.push_back(uint8_t(i));});
            if(s.reserved) {
                held.set(i);
                index.cover(s.box,16,11,[&](Cell& cell){cell.reserved.set(i);});
            }
            if(s.terminal && (!s.hasSource || s.code<3))
                index.cover(s.tests[0],16,11,[&](Cell& cell){cell.nearTarget=true;});
        }
        buildChoices();
        enabled=true;
        anchors();
    }
    // When a sibling may have several different shapes, both the collision
    // mask and the "last placed" rule can change for all later siblings.
    void buildChoices() {
        for(auto& job:jobs)for(int a=0;a+1<job.n;++a) {
            int id=job.child[a];
            auto& s=slots[id];
            if(s.code!=masked && s.code!=flat)continue;
            job.choice=s.choice=int(choices.size());
            auto& choice=choices.emplace_back();
            choice.pos=a;
            for(int k=0;k<16;++k) {
                if(!(s.visible&(1<<k)))continue;
                if(k>=3 && k<15) {
                    if(s.code==masked && !(s.allowed & (1<<order[unsigned(types[k])])))continue;
                    if(s.code==flat && find_intersecting(boxes,s.place.actual(k))!=-1)continue;
                }
                choice.possible|=1u<<k;
                for(int b=a+1;b<job.n;++b){
                    auto& next=slots[job.child[b]];
                    Mask m=0;
                    for(int h=0;h<b;++h) {
                        auto& other=slots[job.child[h]];
                        if(h==a) {
                            if(k!=none)m=combine(m,next.intersects(s.place.actual(k)));
                        } else if(other.reserved || other.code<3)m=combine(m,next.intersects(other.box));
                    }
                    choice.rest[k][b]=m;
                }
            }
            break;
        }
    }
    template<class Masks>
    double later(const Job& job,const Choice& choice,int k,const Masks& masks,unsigned prev,unsigned limits,unsigned willFill) const {
        if(k>=3 && k<15) {
            prev=unsigned(types[k]);
            limits|=willFill & bitFor[prev];
        }
        double prob=1;
        for(int b=choice.pos+1;b<job.n;++b) {
            int c=job.child[b];auto& next=slots[c];
            double r=next.probability(combine(masks[c],choice.rest[k][b]),prev,limits);
            if(r<=0)return 0;
            prob*=r;
            if(next.updates)prev=next.last,limits|=willFill&next.limitBit;
            else if(next.code>=masked)prev=noLast;
        }
        return prob;
    }
    template<class Masks>
    double mixed(const Job& job,const Masks& masks,unsigned prev,unsigned limits,unsigned willFill,unsigned banned) const {
        auto& ch=choices[job.choice];
        double p=1;
        for(int a=0;a<ch.pos;++a) {
            int id=job.child[a];auto& s=slots[id];
            double q=s.probability(combine(masks[id],s.siblings),prev,limits);
            if(q<=0)return 0;
            p*=q;
            if(s.updates)prev=s.last,limits|=willFill&s.limitBit;
        }
        int id=job.child[ch.pos];auto& s=slots[id];
        Mask m=combine(masks[id],s.siblings);
        if(limits==255 || s.forcedNone)
            return s.code==flat?p*later(job,ch,none,masks,prev,limits,willFill):0;
        int f=m>>10;
        int fallback=f>0 && f<4?f-1:none;
        if(m&1)return s.code==flat?p*later(job,ch,fallback,masks,prev,limits,willFill):0.;
        unsigned key=IS::assignedCollisionMaskIdx[m&511];
        if(key>=IS::MAX_COLLISION_MASK_IDX)return p*.05;
        auto dist=IS::getPieceTypeProbabilityByAttemptOrder<double>(IS::getLandingWeight(s.depth,prev,key,limits));
        double sum=0;
        if(s.code==flat && dist[11])sum+=dist[11]*later(job,ch,fallback,masks,prev,limits,willFill);
        for(unsigned mask=ch.possible & 0x7ff8u;mask;mask&=mask-1) {
            int k=std::countr_zero(mask);
            int t=int(types[k]);
            if(((1u<<t)&banned) || (k==12 && !(m&512)) || (k==13 && (m&512)))continue;
            double q=dist[order[t]];
            if(q>0)sum+=q*later(job,ch,k,masks,prev,limits,willFill);
        }
        return p*sum;
    }
    template<class Masks>
    double estimate(int id,const Masks& masks,unsigned prev,unsigned limits,bool anchor=false, unsigned willFill=0) const {
        const auto& j=jobs[id];
        double p=1;
        for(int a=0;a<j.n;++a) {
            int c=j.child[a];auto& s=slots[c];
            double q=(anchor && s.terminal) ? 1:s.probability(combine(masks[c],s.siblings),prev,limits);
            if(q<=0)return 0;
            p*=q;
            if(s.updates) {
                prev=s.last;
                limits |= s.limitBit&willFill;
            }
            else if(s.code>=masked)prev=noLast;
        }
        return p;
    }
    void anchors() {
        // Uniform exponential races on the observable skeleton integrate out
        // unobserved frontier choices when constructing reference masses.
        utils::Xoshiro256pp rng(2718281);
        constexpr int rounds=128;
        std::array<double,cap> sums{};
        for(int r=0;r<rounds;++r) {
            auto state=initMask;
            auto mark=[&](int b) {
                for(auto [i,m]:slots[b].changes)state[i]=combine(state[i],m);
            };
            mark(0);mark(1);
            int queue[cap]{1},len=1;
            while(len) {
                int idx=rng.nextInt(len),i=queue[idx];queue[idx]=queue[--len];
                auto& j=jobs[i];
                unsigned prev=unsigned(PieceTypeSelection::attemptOrder[rng.nextInt(11)]);
                sums[i]+=estimate(i,state,prev,0,true);
                for(int a=0;a<j.n;++a) {
                    int c=j.child[a];mark(c);if(jobs[c].n)queue[len++]=c;
                }
            }
        }
        for(int i=1;i<int(jobs.size());++i)if(jobs[i].n) {
            Job& j=jobs[i];double floor=1;
            for(int a=0;a<j.n;++a) {
                auto& s=slots[j.child[a]];
                floor*=s.terminal?1:s.code==masked?.5:s.code==flat?1:.04;
            }
            j.mass=std::max(sums[i]/rounds,floor*.3);
            j.inv=1/j.mass;
            j.logMass=std::log(j.mass*j.branch)+j.logDelay;
            initialDebt+=j.logMass;
        }
    }
};
}
