#pragma once
#include "layout.hpp"
#include "deadline.hpp"
#include "routes.hpp"
#include "remote.hpp"
#include "arrival.hpp"
#include "deep.hpp"
#include "joint.hpp"
#include "anchor_signal.hpp"
#include "anchor_learned.hpp"
#include "local_signal.hpp"
#include "local_learned.hpp"
#include "smoothing.hpp"
#include "state.hpp"
#include "learned.hpp"
#include "rich.hpp"
#include "global_learned.hpp"
#include "../sampler/assemble/MixinBundle.hpp"

namespace EyeBelief::submission::guide {
namespace ma = IS::stronghold::mixinAssembly;
template<class B> struct Context : B {
    friend auto adl_direct_bases(std::type_identity<Context>)->std::type_identity<std::tuple<B>>{return {};}
    Layout layout;
    Pilot pilot;
    Adjustment adjust;
    bool applyAdjustment=false,applyNet=false,hasAuxiliary=false;
    Deadline deadline;
    Routes routes;
    Remote remote;
    Arrival arrival;
    LocalSignal signals;
    Joint joint;
    std::array<double,cap> anchorRate{};
    uint32_t batch=2;
    void hooked(IS::stronghold::OnObservationSetHook) {
        layout.build(this->getObservation(),this->getDeterminedType());
        if(routes.actions.empty()) {
            routes.build(layout,this->getObservation());
            DeepSearch::refine(routes,layout,this->getObservation(),remote);
        }
        deadline.build(layout,routes);
        remote.prepare(layout,routes,this->getObservation(),deadline.closer);
        arrival.prepare(layout,routes,remote,deadline.closer);
        signals.build(layout,routes,remote,this->getObservation());
        joint.build(layout,routes,this->getObservation(),deadline.closer);
        anchorRate.fill(1.);
        if(layout.enabled && layout.slots.size()>=64)
            for(int i=2;i<int(layout.slots.size());++i)if(AnchorSignal::useful(layout,i)) {
                auto values=AnchorSignal::get(*this,i);
                double z=std::clamp(double(anchorNet.evaluate(values)),-2.5,2.5)*0.83;
                auto& job=layout.jobs[i];
                if(job.n) {
                    job.logMass-=z;
                    layout.initialDebt-=z;
                }
                anchorRate[i]=std::exp(z);
            }
    }
    // In the continuous time representation, each compulsory expansion
    // fires once. Under its posterior its integrated intensity therefore
    // has expectation one. Estimate multiplicative corrections on a pilot.
    std::array<double,cap> pressure{};
    double trust=0;
    template<class Population>
    void hookedTemplate(IS::stronghold::OnPopulationDeduction,const Population& pop) {
        if(!layout.training)return;
        if(pop.succeeded)pilot.sample(layout.jobs.size(),pop.particles,pop.posteriorWeights);
        std::array<double,cap> smoothed{};
        pilot.smooth(layout.jobs.size(),smoothed);
        if(!pop.succeeded){
            pressure=smoothed;trust=.78;return;
        }
        std::vector<double> lineages(pop.targetParticleCount);
        for(unsigned i=0;i<pop.particles.size();++i) {
            auto& p=pop.particles[i];double w=pop.posteriorWeights[i];
            if(w<=0)continue;
            lineages[p.ancestorId]+=w;
            for(unsigned j=2;j<layout.jobs.size();++j)
                pressure[j]+=w*(p.exposure[j]+(p.status[j]!=2));
        }
        double v=0;
        for(double z:lineages)v+=z*z;
        trust=1/(1+9*v);
        for(unsigned j=2;j<layout.jobs.size();++j) {
            double portion=.35*trust;
            pressure[j]=portion*pressure[j]+(1-portion)*smoothed[j];
        }
        trust=1.;
    }
    void fit(const Context& prior) {
        std::array<double,cap> shift{};
        for(unsigned j=2;j<layout.jobs.size();++j) {
            auto& job=layout.jobs[j];auto& s=layout.slots[j];
            double q=std::clamp(prior.pressure[j],.25,4.);
            if(job.n) {
                double delta=.74*prior.trust*std::log(q);
                shift[j]=delta;
                job.logMass+=delta;
                layout.initialDebt+=delta;
                job.inv*=std::exp(-delta);
            } else if(!s.terminal && s.code!=flat) {
                job.rate=std::exp(-.55*prior.trust*std::log(q));
            }
        }
        if(layout.enabled && layout.slots.size()>=64)adjust.fit(prior.pilot.frames,shift);
    }
};
template<class B> struct Thread : B {
    friend auto adl_direct_bases(std::type_identity<Thread>)->std::type_identity<std::tuple<B>>{return {};}
    std::vector<double> weights;
    std::array<double,16> demand;
    std::array<int,cap> pos;
    std::vector<int> pendingActions,activeActions,newStems;
    uint32_t multiSteps() const { return this->proposalCtx->batch; }
};
template<class B> struct Schedule : B {
    friend auto adl_direct_bases(std::type_identity<Schedule>)->std::type_identity<std::tuple<B>>{return {};}
    uint32_t steps=0;
    void hooked(SMC::OnFilterInitHook){ steps=0; }
    void hooked(SMC::AfterESSCalculatedHook,uint32_t,double,bool,bool final) {
        auto& c=*this->proposalCtx;
        if(!c.layout.training || steps<c.pilot.next || final || steps>176 || !c.layout.enabled)return;
        c.pilot.sample(c.layout.jobs.size(),this->getParticles(),this->normalizedWeights,steps);
        c.pilot.next=steps+(steps<32?5u:steps<80?8u:12u);
    }
    void hooked(SMC::AfterStepHook,uint32_t,bool final) {
        auto& c=*this->proposalCtx;
        c.applyAdjustment=!final && c.adjust.setTime(steps+c.batch);
        unsigned time=steps+c.batch;
        c.applyNet=!final && !c.layout.training && c.layout.enabled && c.layout.slots.size()>=18 && time>=4 && time<236;
        bool expanded=c.layout.slots.size()<64;
        float offset=0;
        if(c.applyNet)offset=expanded?augmentedNet.evaluate(RichDescriptors::initial(c.layout,time)):
                                  fittedNet.evaluate(Descriptors::initial(c.layout,time));
        float gain=.82f*std::clamp((236.f-time)*.025f,0.f,1.f);
        c.hasAuxiliary=!final && (c.deadline.useful || !c.layout.gates.empty() || !c.arrival.list.empty() || c.applyAdjustment || c.applyNet);
        if(c.hasAuxiliary) {
            // This hook runs between the worker barrier and normalization.
            // Compute expensive predictions on separate particle records.
            auto pop=this->getParticles();
            auto threads=this->threadPool->getThreadCount();
            this->threadPool->execute([&](uint32_t t) {
                for(unsigned k=unsigned(t*pop.size()/threads);k<(t+1)*pop.size()/threads;++k) {
                    const auto& p=pop[k];
                    if(!std::isfinite(p.logWeight())){p.auxiliary=0;continue;}
                    if(p.remaining && !p.isFinished()) {
                        p.future=p.timing(nullptr)+p.ordering(nullptr)+p.arriving(nullptr);
                        if(c.applyAdjustment)p.fitted=c.adjust.current.apply(p.features());
                        if(c.applyNet) {
                            float adjustment=expanded?1.16f*std::clamp(p.augmented(time)-offset,-4.5f,4.5f):
                                std::clamp(p.network(time)-offset,-4.f,4.f);
                            p.learned=gain*(adjustment+p.residual(time));
                        }
                    } else {
                        if(c.applyAdjustment)p.fitted=std::clamp(c.adjust.current.offset,-2.8,2.8);
                        p.learned=0;
                    }
                    p.auxiliary=p.evaluateAuxiliary(false);
                }
            });
        }
        steps+=c.batch;
        unsigned m=c.layout.count;
        if(c.layout.slots.size()>=64) {
            c.batch=steps<m ? 3 : steps<2*m+6 ? 5:steps<4*m+10 ? 8:steps<8*m+20?14:40;
            if(!c.layout.timed.empty() && steps<140)c.batch=std::min(c.batch,9u);
        } else {
            c.batch=steps<m ? 2 : steps<2*m+6 ? 3:steps<4*m+10 ? 5:steps<8*m+20?9:32;
            if(!c.layout.timed.empty() && steps<140)c.batch=std::min(c.batch,6u);
        }
    }
};

template<class B> struct Particle : B {
    friend auto adl_direct_bases(std::type_identity<Particle>)->std::type_identity<std::tuple<B>>{return {};}
    using B::ctx;
    using B::tlCtx;
    using B::continueWithProposal;
    using Expand=typename B::NextExpandIndexDecisionTag;
    using Outcome=typename B::NextPieceOutcomeDecisionTag;
    using Branch=typename B::IfChildrenOfBranchableCorridorGenerateDecisionTag;
    using Five=typename B::IfChildrenOfFiveWayCrossingGenerateDecisionTag;
    using Doomed=typename B::DoomedPieceOutcomeTag;
    template<class X> using Result=typename B::template Result<X>;
    template<class X> using Prior=typename B::template FinalizedPrior<X>;
    template<class X> using Next=typename B::template Continuation<X>;
    // Last-placed affects the next nonempty room even across pending
    // terminal nodes. Average the one-step likelihood ratio over the
    // productive subset of the frontier.
    struct Race {
        int known=0,productive=0;
        std::array<int,16> count{};
        void visit(const Layout& l,int id,T type,int sign) {
            if(id==0 || l.slots.size()<64)return;
            if(id>0 && l.jobs[id].n) {
                auto& j=l.jobs[id];
                if(j.endCandidate || !j.first)return;
                if(j.firstType>=0) {
                    count[j.firstType]+=sign;
                    known+=sign;
                }
            } else if(type==T::SMALL_CORRIDOR || type==T::LIBRARY || type==T::PORTAL_ROOM)return;
            productive+=sign;
        }
        static double value(int t,int n,int m,int k) {
            if(n<=0 || m<=0 || t==int(noLast))return 1;
            auto w=PieceTypeSelection::weight(T(t));
            double p=w/124.;
            return std::clamp(1.+.905*(p*m-k)/((1.-p)*n),.072,1.52);
        }
        double current(int t) const {return value(t,productive,known,count[t]);}
        double after(const Job& j) const {
            int t=j.finalType;
            return value(t,productive+j.addProductive,known+j.addKnown,count[t]+j.addSame);
        }
    };
    mutable Race race;
    mutable int remaining=0,need=0,available=0;
    mutable uint32_t cursor=0;
    mutable double debt=0,future=0,fitted=0;
    const bool* applyAdjustment=nullptr;
    const bool* applyNet=nullptr;
    const bool* hasAuxiliary=nullptr;
    mutable double auxiliary=0;
    mutable float learned=0;
    float augmented(unsigned t) const {
        return augmentedNet.evaluate(RichDescriptors::extract(*this,ctx,this->pieceIdxToObsIdx,t));
    }
    float network(unsigned t) const {
        return fittedNet.evaluate(Descriptors::extract(*this,ctx,this->pieceIdxToObsIdx,t));
    }
    mutable std::array<uint8_t,16> reserved{};
    mutable Bits held;
    std::array<Mask,cap> masks{};
    mutable std::array<uint8_t,cap> status{};
    const Layout* layout=nullptr;
    const Deadline* deadline=nullptr;
    const Routes* routes=nullptr;
    const Remote* remote=nullptr;
    const Arrival* arrival=nullptr;
    const LocalSignal* signals=nullptr;
    const Joint* joint=nullptr;
    mutable std::array<float,Joint::limit> jointMass{};
    void addContacts(int stem,int piece,bool observed)const {
        if(joint->pairs.empty())return;
        for(auto& x:joint->byRoom[stem]) {
            float m=observed?-x.value:0;
            for(int k=0;k<5;++k)if(x.part[k]>0 && (!k || branchActive(piece,k)))m+=x.part[k];
            jointMass[x.pair]+=m;
        }
    }
    float residual(unsigned t) const {
        if(!available || signals->focuses.empty())return 0;
        float z=0;
        for(auto& f:signals->focuses) {
            auto& s=plan().slots[f.c];
            if(status[s.parent]==2 || matched(f.c))continue;
            auto x=LocalSignal::get(f,*this,ctx,this->pieceIdxToObsIdx,int(t));
            z+=std::clamp(localNet.evaluate(x),-2.7f,2.7f);
        }
        return std::clamp(z,-4.f,4.f);
    }
    mutable std::array<float,Remote::limit> farMass{};
    mutable std::array<float,Routes::maxGoals> support{};
    mutable std::vector<Routes::Cursor> paths;
    mutable std::vector<float> exposure;
    const Layout& plan() const { return *layout; }

    void hooked(OnGenerationStartHook) {
        applyAdjustment=&tlCtx->proposalCtx->applyAdjustment;
        applyNet=&tlCtx->proposalCtx->applyNet;learned=0;
        hasAuxiliary=&tlCtx->proposalCtx->hasAuxiliary;
        auxiliary=0;
        layout=&tlCtx->proposalCtx->layout;
        future=fitted=0;
        deadline=&tlCtx->proposalCtx->deadline;
        routes=&tlCtx->proposalCtx->routes;
        support=routes->initial;
        remote=&tlCtx->proposalCtx->remote;
        arrival=&tlCtx->proposalCtx->arrival;
        signals=&tlCtx->proposalCtx->signals;
        joint=&tlCtx->proposalCtx->joint;
        jointMass=joint->start;
        farMass=remote->initial;
        paths.clear();cursor=0;
        tlCtx->pendingActions.clear();tlCtx->activeActions.clear();tlCtx->newStems.clear();
        status.fill(0);race={};
        auto& l=plan();
        if(l.training)exposure.assign(l.jobs.size(),0.f);
        remaining=l.enabled ? l.count:0;
        need=l.required;
        available=0;
        for(T t:PieceTypeSelection::attemptOrder)available+=PieceTypeSelection::instanceLimit(t);
        debt=l.initialDebt;
        reserved=l.reserved;
        held=l.held;
        masks=l.initMask;
    }

    void hooked(AfterPieceAddedHook,uint32_t piece,ObservationIndex id) {
        if(!remaining)return;
        if(id.obsIdx>=0)status[id.obsIdx]=1;
        race.visit(plan(),id.obsIdx,ctx.pieces[piece].getPieceType(),1);
        auto& l=plan();
        if(remote->count && (id.obsIdx<0 || (id.obsIdx>=2 && l.slots[id.obsIdx].type==T::UNKNOWN))) {
            for(int v=0;v<remote->count;++v) {
                int c=routes->target[remote->ids[v]];
                if(status[l.slots[c].parent]!=2 && !matched(c))
                    farMass[v]+=remote->left(ctx.pieces[piece],l.slots[c]);
            }
        }
        if(routes->goals) {
            if(id.obsIdx>=2 && l.slots[id.obsIdx].regular) {
                // Replace the expected flags on an observed frontier room
                // by the flags that were actually sampled for this particle.
                for(int st:routes->entries[id.obsIdx]) {
                    auto& q=routes->stems[st];
                    float z=0;
                    for(int k=0;k<5;++k)if(int a=q.actions[k]) {
                        if(!k || branchActive(piece,k))z+=float(Routes::discount)*routes->actions[a].average;
                    }
                    support[q.goal]+=z-q.average;
                    addContacts(st,piece,true);
                    if(z>0)paths.push_back({int(piece),st});
                }
                for(int v=0;v<remote->count;++v)if(remote->root[v][id.obsIdx]>0) {
                    int c=routes->target[remote->ids[v]];
                    if(status[l.slots[c].parent]!=2 && !matched(c))
                        farMass[v]+=remote->left(ctx.pieces[piece],l.slots[c])-remote->root[v][id.obsIdx];
                }
            } else if(id.obsIdx<0 || (id.obsIdx>=2 && l.slots[id.obsIdx].type==T::UNKNOWN)) {
                for(int st:tlCtx->newStems) {
                    addContacts(st,piece,false);
                    auto& stem=routes->stems[st];
                    auto& b=ctx.pieces[piece];
                    bool any=false;
                    for(int k=0;k<5;++k)if(int a=stem.actions[k]) {
                        if(k && b.getPieceType()!=T::ROOM_CROSSING && !b.getAttemptedChild(k))continue;
                        support[stem.goal]+=float(Routes::discount)*routes->actions[a].average;
                        any=true;
                    }
                    if(any)paths.push_back({int(piece),st});
                }
            }
        }
        if(id.obsIdx>=0 && l.slots[id.obsIdx].exact) {
            for(auto [i,m]:l.slots[id.obsIdx].changes)masks[i]=combine(masks[i],m);
        } else {
            auto& box=ctx.pieces[piece].info.boundingBox;
            auto& cell=l.index.get((box.minX+box.maxX)/2,(box.minY+box.maxY)/2,(box.minZ+box.maxZ)/2);
            for(int i:cell.observers) {
                auto& s=l.slots[i];
                if(status[s.parent]!=2 && s.region.intersectWith(box))masks[i]=combine(masks[i],s.intersects(box));
            }
        }
    }

    bool matched(int c) const {
        auto& s=plan().slots[c];
        Mask m=combine(masks[c],s.siblings);
        int f=m>>10;
        return s.code==none ? ((m&1) && (f==0 || f==4)) : f==s.code+1;
    }
    double openChance(int c) const {
        auto& s=plan().slots[c];int g=routes->number[c];
        double p=s.code==none?(s.place.depth<=5?.020:.010):.008;
        if(g<0)return s.delay;
        if(int v=remote->which[g];v>=0) {
            double a=remote->fraction[v];
            return std::min(.90,remote->background[v]+(1-a)*std::max(0.f,support[g])+a*std::max(0.f,farMass[v]));
        }
        if(routes->initial[g]<.0005f)return s.delay;
        return std::min(.85,p+std::max(0.f,support[g]));
    }
    bool branchActive(int piece,int k) const {
        auto& b=ctx.pieces[piece];
        return b.getPieceType()==T::ROOM_CROSSING || b.getAttemptedChild(k);
    }
    double arriving(double* weights) const {
        if(arrival->list.empty())return 0.;
        return arrival->race(*this,ctx.pendingChildren,weights?tlCtx->pos.data():nullptr,weights);
    }
    double alternative(const Job& j) const {
        double p=1;
        for(int a=0;a<j.n;++a) {
            int c=j.child[a];auto& s=plan().slots[c];
            if(s.code==none && !s.forcedNone && !matched(c))p*=s.hasSource?.55:openChance(c);
        }
        return p;
    }
    // Each source chain and its target have a common prefix. Only the
    // residual independent clocks after that fork enter the race.
    double ordering(double* weights) const {
        auto& l=plan();
        double add=0;
        for(auto& g:l.gates) {
            auto& s=l.slots[g.connector];
            if(status[s.parent]==2)continue;
            if(matched(g.connector)) {
                if(!weights)add-=std::log(s.delay);
                continue;
            }
            int a=int(g.src.size()),b=int(g.dst.size());
            while(a && status[g.src[a-1]]==2)--a;
            while(b && status[g.dst[b-1]]==2)--b;
            if(!a || !b)continue;
            double h=g.alt+(1-g.alt)*wins[a][b];
            if(weights) {
                if(status[g.src[a-1]]!=1 || status[g.dst[b-1]]!=1)continue;
                double delta=.63*(1-g.alt)*(wins[a-1][b]-wins[a][b])/h;
                weights[tlCtx->pos[g.src[a-1]]]*=1+delta;
                auto& v=weights[tlCtx->pos[g.dst[b-1]]];
                if(b>1)v*=1-delta;
                else v*=std::min(5.,1./h);
            } else {
                add+=.72*std::log(h)-std::log(s.delay);
            }
        }
        return add;
    }
    // Mean of the joint likelihood across the common residual lifetime.
    // Derivatives w.r.t. each exponential clock also give expansion rates.
    double timing(double* weights) const {
        if(!deadline->useful)return 0;
        auto& l=plan();
        int closing=deadline->closer;
        bool wait=closing>0 && status[closing]!=2 && available;
        bool needed=wait;
        for(int id:l.timed)needed |= status[id]!=2;
        if(!needed)return 0;
        auto& pending=ctx.pendingChildren;
        struct Term { const Deadline::Tab* row; int index; double alt; };
        Term terms[cap];
        int n=0,must=0,front=int(pending.size());
        int path=-1;const Deadline::Tab* ending=nullptr;
        for(int k=0;k<int(pending.size());++k) {
            int id=this->pieceIdxToObsIdx[pending[k]];
            if(id<=0)continue;
            auto& j=l.jobs[id];
            if(!j.n)continue;
            if(j.endCandidate) {
                --front;
                if(!j.timed)continue;
                terms[n++]={nullptr,k,alternative(j)};
            } else {
                ++must;
                if(wait && deadline->onPath[id]) {
                    path=n;
                    ending=deadline->closing[id].data();
                }
                terms[n++]={deadline->functions[id].data(),k,0.};
            }
        }
        if(!n)return 0;
        auto law=deadline->predict(ctx,front);
        constexpr int K=Deadline::knots;
        auto joint=law.p;
        joint.fill(1.);
        for(int i=0;i<n;++i) {
            auto t=terms[i];
            if(t.row)for(int j=0;j<K;++j)joint[j]*=t.row[law.ix[j]].survival;
            else for(int j=0;j<K;++j)joint[j]*=t.alt+(1-t.alt)*deadline->expired[law.ix[j]];
        }
        double regular=0;
        std::array<double,K> speed{};
        if(path>=0) {
            auto share=deadline->lastShare(ctx);
            auto& job=l.jobs[closing];
            double alt=1.;
            for(int i=deadline->tail;i<job.n;++i) {
                int c=job.child[i];auto& s=l.slots[c];
                if(!s.hasSource && !s.forcedNone && !matched(c))alt*=openChance(c);
            }
            auto row=terms[path].row;
            double odds=.75*(1./std::max(alt,1e-7)-1.);
            for(int j=0;j<K;++j) {
                regular+=joint[j]*law.p[j];
                int m=law.ix[j];
                double ratio=odds*share[j]*ending[m].survival/row[m].survival;
                speed[j]=(row[m].speed+ratio*ending[m].speed)/(1.+ratio);
                joint[j]*=1.+ratio;
            }
        }
        double z=0;
        auto values=joint;
        for(int j=0;j<K;++j)z+=(joint[j]*=law.p[j]);
        if(weights && law.active && law.active<=3 && z>1e-30) {
            // Predict the gain of consuming one remaining unit. Replacing
            // one gamma CDF accounts for all the other competing clocks.
            for(int k:{0,2,5,6,7,8,9,10}) {
                int rem=PieceTypeSelection::instanceLimit(T(k))-ctx.spawnedCounter.instancesSpawned[k];
                if(rem<=0 || rem>6)continue;
                double mass=0,cum=0;
                if(law.active==1 && rem==1)mass=must?0:1;
                else {
                    for(int j=0;j<K-1;++j) {
                        cum+=law.p[j];
                        double denom=deadline->cdf[k][rem][j];
                        if(denom>1e-22)mass+=(values[j]-values[j+1])*cum*deadline->cdf[k][rem-1][j]/denom;
                    }
                    mass+=values[K-1];
                }
                tlCtx->demand[k]=std::clamp(.22+.78*mass/z,.2,8.);
            }
        }
        if(weights && z>1e-40)for(int i=0;i<n;++i) {
            auto t=terms[i];
            auto& w=weights[t.index];
            if(w==0)continue;
            double y=0;
            if(t.row) {
                if(i==path) {
                    for(int j=0;j<K;++j)y+=joint[j]*speed[j];
                } else for(int j=0;j<K;++j)y+=joint[j]*t.row[law.ix[j]].speed;
                w*=std::clamp(.35+.65*(y/z),.45,2.4);
            } else {
                for(int j=0;j<K;++j)y+=joint[j]/(t.alt+(1-t.alt)*deadline->expired[law.ix[j]]);
                w=std::clamp(w*(y/z),.001,4.);
            }
        }
        auto value=.70*std::log(std::max(1e-40,z));
        if(path>=0 && z>regular)value+=.16*std::log(z/std::max(1e-280,regular));
        return value;
    }
    Adjustment::Features features() const {
        Adjustment::Features x{};
        if(!remaining || !available)return x;
        auto& l=plan();
        x[0]=.45f*remaining;x[1]=.42f*need;x[2]=.38f*available;
        x[3]=.18f*float(debt);x[4]=float(future)*.55f;
        x[5]=ctx.lastPlaced==T::BRANCHABLE_CORRIDOR;
        x[6]=ctx.lastPlaced==T::LEFT_TURN || ctx.lastPlaced==T::RIGHT_TURN;
        for(unsigned k:{0,2,5,6,7,8,9,10}) {
            int rem=PieceTypeSelection::instanceLimit(T(k))-ctx.spawnedCounter.instancesSpawned[k];
            if(!rem)continue;
            x[7]+=1;x[8]=std::max(float(rem),x[8]);
            if(reserved[k]) {
                x[9]+=.7f*reserved[k];
                x[10]+=int(reserved[k]==rem);
                x[11]+=int(reserved[k]+1==rem);
            }
            if(k==6)x[12]=float(rem);
            if(k==7)x[13]=float(rem);
            if(k==2)x[14]=float(rem);
        }
        for(int k:ctx.pendingChildren){
            int id=this->pieceIdxToObsIdx[k];
            auto& b=ctx.pieces[k];auto t=b.getPieceType();
            if(id>=0 && l.jobs[id].n) {
                auto& j=l.jobs[id];
                x[15]+=.65f;
                if(j.first & (1u<<unsigned(ctx.lastPlaced)))x[16]+=1;
                if(j.timed)x[17]+=1;
                else if(j.hasRare)x[18]+=1;
                if(j.limited)x[19]+=1;
            } else {
                if(t==T::LIBRARY || t==T::SMALL_CORRIDOR || t==T::PORTAL_ROOM)continue;
                x[20]+=.48f;
                if(t==T::ROOM_CROSSING)x[21]+=1;
                else for(bool a:b.info.attemptChild_offset_1)if(a)x[21]+=.5f;
            }
        }
        for(int c:l.loose)if(status[l.slots[c].parent]!=2 && !matched(c)) {
            auto& s=l.slots[c];
            x[22]+=1;
            if(s.code<3)x[23]+=1;
            else if(!l.jobs[s.parent].timed)x[24]+=1;
            x[25]+=.34f*float(std::log(openChance(c)));
        }
        for(auto& g:l.gates)if(status[l.slots[g.connector].parent]!=2 && !matched(g.connector))x[26]+=1;
        for(int id:l.timed)if(status[id]!=2)x[27]+=1;
        return x;
    }

    double logAuxWeight_(bool final) const override {
        if(!final && hasAuxiliary && *hasAuxiliary)return auxiliary;
        return evaluateAuxiliary(final);
    }
    double evaluateAuxiliary(bool final) const {
        double base=B::logAuxWeight_(final);
        if(!final && applyAdjustment && *applyAdjustment)base+=fitted;
        if(!final && applyNet && *applyNet)base+=learned;
        if(this->isFinished() || !remaining || !std::isfinite(this->logWeight()))return base;
        // After exhaustion every further connector is deterministically
        // empty. Keep the penalty even when no timed endpoint is left.
        if(!available && need>0)return base+debt-150.;
        if(!available && deadline->closer>=0)return base;
        auto& l=plan();double bonus=0;
        for(int c:l.loose) {
            auto& s=l.slots[c];auto& j=l.jobs[s.parent];
            if(status[s.parent]!=2 && !j.timed)
                bonus+=std::log((matched(c)?1.:openChance(c))/s.delay);
        }
        if(deadline->useful || !l.gates.empty() || !arrival->list.empty())bonus+=future;
        for(int c:l.shorts)if(status[l.slots[c].parent]!=2 && (masks[c]>>10) && (masks[c]>>10)!=l.slots[c].code+1) {
            bonus-=18.;break;
        }
        if(race.known)bonus+=std::log(race.current(IS::getTamedPieceType(ctx.lastPlaced)));
        if(!joint->pairs.empty())bonus+=joint->bonus(*this);
        return base+debt+bonus;
    }

    Result<Expand> registerProposalsOfNextExpandIndex(Prior<Expand>& prior,Next<Expand> next) const override {
        auto& pending=ctx.pendingChildren;
        if(remaining && deadline->useful)tlCtx->demand.fill(1.);
        if(!remaining || !available || pending.size()==1 || !prior.isLive())
            return B::registerProposalsOfNextExpandIndex(prior,next);
        auto& l=plan();auto& weights=tlCtx->weights;
        weights.assign(pending.size(),1);
        unsigned last=IS::getTamedPieceType(ctx.lastPlaced);
        unsigned limits=IS::getAssignedInstanceLimitCheckMask(this->getInstanceLimitCheckResults());
        unsigned willFill=0,banned=0;
        for(int b=0;b<8;++b){
            auto type=PieceTypeSelection::attemptOrder[IS::hasLimitPieceTypesByAttemptOrder[b]];
            auto n=ctx.spawnedCounter.instancesSpawned[unsigned(type)];
            if(n+1==PieceTypeSelection::instanceLimit(type))willFill|=1u<<b;
            if(n+reserved[unsigned(type)]>=PieceTypeSelection::instanceLimit(type))banned|=1u<<unsigned(type);
        }
        for(int i=0;i<int(pending.size());++i) {
            int id=this->pieceIdxToObsIdx[pending[i]];
            if(id<0)continue;
            tlCtx->pos[id]=i;
            auto& job=l.jobs[id];
            if(!job.n){weights[i]=job.rate;continue;}
            if((job.first & (1u<<last)) || (job.limited>=available && need>job.need)) {
                weights[i]=0;
                continue;
            }
            double v=(job.choice>=0?l.mixed(job,masks,last,limits,willFill,banned):
                l.estimate(id,masks,last,limits,false,willFill))*job.inv;
            if(!job.timed && job.hasRare && v>0 && limits!=255) {
                for(int a=0;a<job.n;++a) {
                    int c=job.child[a];
                    auto& s=l.slots[c];
                    if(s.code==none && !s.forcedNone && !(combine(masks[c],s.siblings)&1))
                        v*=1./(s.hasSource?s.delay:openChance(c));
                }
            }
            if(l.slots.size()>=64 && job.finalType>=0)v*=race.after(job);
            weights[i]=std::clamp(v,job.timed?1e-8:.001,3.);
        }
        timing(weights.data());
        ordering(weights.data());
        arriving(weights.data());
        if(l.slots.size()>=64)for(unsigned i=0;i<pending.size();++i) {
            int id=this->pieceIdxToObsIdx[pending[i]];
            if(id>=2)weights[i]*=tlCtx->proposalCtx->anchorRate[id];
        }
        if(l.training) {
            double total=0;
            for(double w:weights)total+=w;
            double dt=1./std::max(.1,total);
            for(int i=0;i<int(pending.size());++i){
                int id=this->pieceIdxToObsIdx[pending[i]];
                if(id>=2)exposure[id]+=float(weights[i]*dt);
            }
        }
        auto cont=[&](Prior<Expand>& p){return B::registerProposalsOfNextExpandIndex(p,next);};
        return continueWithProposal(prior,weights,Next<Expand>{cont});
    }
    void onNextExpandIndexCommitted(const Result<Expand>& result) const override {
        B::onNextExpandIndexCommitted(result);
        tlCtx->pendingActions.clear();
        if(!remaining || !result.isValid())return;
        int piece=ctx.pendingChildren[result.getChosen()];
        for(int k=int(paths.size())-1;k>=0;--k)if(paths[k].piece==piece){
            auto& stem=routes->stems[paths[k].stem];
            int c=routes->target[stem.goal];
            if(status[plan().slots[c].parent]!=2 && !matched(c))
                for(int a:stem.actions)if(a)tlCtx->pendingActions.push_back(a);
            paths[k]=paths.back();
            paths.pop_back();
        }
        int id=this->pieceIdxToObsIdx[piece];
        race.visit(plan(),id,ctx.pieces[piece].getPieceType(),-1);
        if(id<0)return;
        auto& j=plan().jobs[id];
        if(plan().training && (ctx.pendingChildren.size()==1 || !available))exposure[id]+=1;
        status[id]=2;
        if(j.n) {
            debt-=j.logMass;
            --remaining;
        }
    }

    // In a Bernoulli decision the factor for "open" is t, and the
    // factor for "closed" is 1-t. Integrate the other doors at their
    // prior rates and keep the ratios strictly inside the support.
    template<class Tag,class Continue>
    Result<Tag> flags(ObservationIndex id,Prior<Tag>& prior,Continue&& go)const {
        if(!remaining || !available || !routes->goals || !prior.isLive())return go(prior);
        auto& l=plan();
        bool exposed=id.obsIdx>=0 && l.slots[id.obsIdx].regular;
        auto& candidates=exposed?routes->entries[id.obsIdx]:tlCtx->newStems;
        if(candidates.empty())return go(prior);
        auto& dist=prior.getDistribution();
        constexpr int n=Tag::boolCount;
        std::array<double,n> odds;
        odds.fill(1.);
        bool change=false;
        for(int k:candidates) {
            auto& stem=routes->stems[k];int g=stem.goal,c=routes->target[g];
            auto& s=l.slots[c];
            if(status[s.parent]==2 || matched(c))continue;
            double q=openChance(c);
            double base=std::max(s.code==none?.006:.0015,q-(exposed?stem.average:0.));
            double mean=base;
            if(int a=stem.actions[0])mean+=Routes::discount*routes->actions[a].average;
            double add[n]{};
            for(int j=0;j<n;++j)if(int a=stem.actions[j+1]){
                add[j]=Routes::discount*routes->actions[a].average;
                mean+=dist[j]*add[j];
            }
            for(int j=0;j<n;++j)if(add[j]>1.e-7 && dist[j]>0 && dist[j]<1) {
                double rest=std::max(base,mean-dist[j]*add[j]);
                double mix=s.code<3?.86:l.jobs[s.parent].timed?.24:.54;
                double ratio=(rest+(1.-.5*(1.-mix))*add[j])/(rest+.5*(1.-mix)*add[j]);
                odds[j]=std::min(14.,odds[j]*ratio);
                change=true;
            }
        }
        if(!change)return go(prior);
        for(double& u:odds)u/=1.+u;
        return continueWithProposal(prior,odds,Next<Tag>{go});
    }
    Result<Branch> registerProposalsOfIfChildrenOfBranchableCorridorGenerate(
        utils::RNG& rng,ObservationIndex id,Prior<Branch>& prior,Next<Branch> next)const override {
        return flags<Branch>(id,prior,[&](Prior<Branch>& p) {
            return B::registerProposalsOfIfChildrenOfBranchableCorridorGenerate(rng,id,p,next);
        });
    }
    Result<Five> registerProposalsOfIfChildrenOfFiveWayCrossingGenerate(
        utils::RNG& rng,ObservationIndex id,Prior<Five>& prior,Next<Five> next)const override {
        return flags<Five>(id,prior,[&](Prior<Five>& p) {
            return B::registerProposalsOfIfChildrenOfFiveWayCrossingGenerate(rng,id,p,next);
        });
    }

    Result<Outcome> registerProposalsOfNextPieceOutcome(
        int x,int y,int z,Direction d,uint32_t depth,ObservationIndex id,Doomed doomed,
        Prior<Outcome>& prior,Next<Outcome> next) const override {
        auto cont=[&](Prior<Outcome>& p){return B::registerProposalsOfNextPieceOutcome(x,y,z,d,depth,id,doomed,p,next);};
        tlCtx->activeActions.clear();tlCtx->newStems.clear();
        if(!prior.isLive() || doomed.doomed() || (!remaining && id.obsIdx<0))return cont(prior);
        auto& l=plan(); if(!l.enabled)return cont(prior);
        const Slot* s=id.obsIdx>=0? &l.slots[id.obsIdx]:nullptr;
        if(s){
            held.reset(id.obsIdx);
            if(!(s->visible&(1u<<none)))--need;
        }
        if(s && s->type!=T::UNKNOWN) {
            if(PieceTypeSelection::instanceLimit(s->type)>0)--reserved[unsigned(s->type)];
            if(s->code!=libraries)return cont(prior);
        }
        std::array<double,16> w;
        w.fill(1.);
        const auto& cell=l.index.get(x,y,z);
        bool checkBoxes=held.overlaps(cell.reserved);
        auto& p=prior.getDistribution();
        Place door{x,y,z,d,depth};
        bool changed=false;
        if(routes->goals) {
            auto& candidates=s?routes->entries[id.obsIdx]:tlCtx->pendingActions;
            for(int a:candidates) {
                auto& op=routes->actions[a];
                if(op.at.x!=x || op.at.y!=y || op.at.z!=z || op.at.dir!=d)continue;
                int g=op.goal,c=routes->target[g];
                if(status[l.slots[c].parent]==2 || matched(c))continue;
                tlCtx->activeActions.push_back(a);
                if(remote->which[g]>=0)continue;
                double alt=std::max(.006,openChance(c)-Routes::discount*op.average);
                double middle=alt+op.average;
                double mix=l.slots[c].code<3?.87:l.jobs[l.slots[c].parent].timed?.42:.7;
                for(int k=0;k<16;++k)if(p[k]>0)
                    w[k]*=1.+mix*(std::min((alt+op.potential[k])/middle,15.)-1.);
                changed=true;
            }
        }
        for(unsigned k=3;k<15;++k)if(p[k]>0) {
            unsigned t=unsigned(types[k]);
            if((available==1 && need>0 && PieceTypeSelection::instanceLimit(types[k])) ||
               (reserved[t] && ctx.spawnedCounter.instancesSpawned[t]+reserved[t]>=PieceTypeSelection::instanceLimit(types[k]))) {
                w[k]=0;changed=true;
                continue;
            }
            if(race.known && (!s || id.obsIdx==l.jobs[s->parent].child[l.jobs[s->parent].n-1])) {
                w[k]*=.28+.72*race.current(t);
                changed=true;
            }
            if(remaining && deadline->useful && tlCtx->demand[t]!=1.) {
                w[k]*=tlCtx->demand[t];
                changed=true;
            }
            bool bad;
            if(s && s->code==masked)bad=!(s->allowed & (1<<order[t]));
            else if(s && s->code==libraries){
                bad=false;
                if(k==13)for(int i=2;i<int(l.slots.size());++i)if(i!=id.obsIdx && l.slots[i].reserved &&
                    l.slots[i].box.intersectWith(s->tests[9])){bad=true;break;}
            } else bad=checkBoxes && find_intersecting(l.boxes,door.actual(k))!=-1;
            if(bad)w[k]=0,changed=true;
            else if(cell.nearTarget){
                auto b=door.actual(k);
                for(int c:l.shorts) {
                    auto& target=l.slots[c];
                    if(status[target.parent]==2 || (masks[c]>>10))continue;
                    int f=target.blocker(b);
                    if(f && f!=target.code+1) { w[k]*=.002;changed=true;break; }
                }
                if(!tlCtx->activeActions.empty())continue;
                for(int c:l.loose){
                    if(routes->number[c]>=0 && remote->which[routes->number[c]]>=0)continue;
                    auto& target=l.slots[c];
                    if(status[target.parent]==2 || (masks[c] & 0x1c00) || !target.tests[0].intersectWith(b))continue;
                    int hit=target.blocker(b);
                    if(target.code==none ? (hit==4 || hit==0) : (hit==target.code+1)){
                        w[k]=std::min(20.,w[k]*(target.code==none?4.:10.));changed=true;
                    }
                }
            }
        }
        if(s && s->choice>=0) {
            auto& j=l.jobs[s->parent];
            auto& ch=l.choices[s->choice];
            unsigned last=IS::getTamedPieceType(ctx.lastPlaced);
            unsigned limits=IS::getAssignedInstanceLimitCheckMask(this->getInstanceLimitCheckResults());
            unsigned willFill=0;
            for(int t:{0,2,5,6,7,8,9,10})
                if(ctx.spawnedCounter.instancesSpawned[t]+1==PieceTypeSelection::instanceLimit(T(t)))willFill|=bitFor[t];
            double suffix[16]{},best=0;
            for(int k=0;k<16;++k)if(p[k]>0 && w[k]>0) {
                suffix[k]=l.later(j,ch,k,masks,last,limits,willFill);
                best=std::max(best,suffix[k]);
            }
            if(best>1e-24) {
                for(int k=0;k<16;++k)w[k]*=.045+.955*suffix[k]/best;
                changed=true;
            }
        }
        for(int v=0;v<remote->count;++v) {
            int g=remote->ids[v],c=routes->target[g];
            auto& target=l.slots[c];
            if(status[target.parent]==2 || matched(c))continue;
            float rem=s?remote->root[v][id.obsIdx]:
                Reach::discount*remote->grid->score(door,target);
            const Routes::Action* fixed=nullptr;
            for(int a:tlCtx->activeActions)if(routes->actions[a].goal==g)fixed=&routes->actions[a];
            if(!fixed && rem<1e-9f && !cell.nearTarget)continue;
            double a=remote->fraction[v];
            double rest=std::max(double(remote->background[v]),openChance(c)-a*rem-
                (1.-a)*Routes::discount*(fixed?fixed->average:0.));
            farMass[v]-=rem;
            double val[16]{},z=0,norm=0;
            for(int k=0;k<16;++k)if(p[k]>0 && w[k]>0) {
                double future=k==none?0:remote->offered(door,k,door.actual(k),target);
                double u=fixed?fixed->potential[k]:0;
                if(future>=.9999)u=1.;
                val[k]=rest+a*future+(1.-a)*u;
                z+=val[k]*p[k]*w[k];
                norm+=p[k]*w[k];
            }
            if(z<=0 || norm<=0)continue;
            double mix=target.code<3?.87:.61;
            for(int k=0;k<16;++k)if(p[k]>0)w[k]*=1.+mix*(std::min(38.,val[k]*norm/z)-1.);
            changed=true;
        }
        if(!changed)return cont(prior);
        return continueWithProposal(prior,w,Next<Outcome>{cont});
    }
    void onNextPieceOutcomeCommitted(int x,int y,int z,Direction d,uint32_t depth,ObservationIndex id,Doomed doomed,
        const Result<Outcome>& result) const override {
        B::onNextPieceOutcomeCommitted(x,y,z,d,depth,id,doomed,result);
        if(result.isValid() && PieceTypeSelection::instanceLimit(types[result.getChosen()]))--available;
        for(int a:tlCtx->activeActions) {
            auto& op=routes->actions[a];
            support[op.goal]-=float(Routes::discount)*op.average;
            if(!joint->pairs.empty())for(auto& x:joint->byDoor[a])
                jointMass[x.pair]-=float(Routes::discount)*x.value;
            if(int st=op.next[result.getChosen()])tlCtx->newStems.push_back(st);
        }
    }
};

struct Forecast : ma::MixinBundle {
    struct Id {};
    template<class B> using ProposalContextMixin=Context<B>;
    template<class B> using ThreadLocalContextMixin=Thread<B>;
    template<class B> using ParticleMixin=Particle<B>;
    template<class B> using FilterMixin=Schedule<B>;
};
}
