#pragma once
#include "routes.hpp"

namespace EyeBelief::submission::guide {
// Approximate the joint event that the observed subtrees finish by the time
// the last limited room has appeared, allowing late empty exits after it.
// The same random deadline is shared by the different pending branches.
struct Deadline {
    static constexpr int knots=12, bins=241, fronts=64;
    static constexpr double width=.125;
    struct Law {
        std::array<double,knots> p;
        int active=0;
        std::array<uint8_t,knots> ix;
    };
    struct Tab { float survival, speed; };
    std::vector<std::array<Tab,bins>> functions;
    // If the last available limited room is placed in mid-expansion,
    // all subsequent exits are necessarily empty. This is a common
    // cause for several empty siblings that have no geometric source.
    int closer=-1,closingType=-1,tail=0;
    std::array<bool,cap> onPath{};
    std::vector<std::array<Tab,bins>> closing;
    std::array<double,knots> hazard[12][7];
    std::array<float,bins> expired;
    std::array<double,knots> cdf[12][7];
    std::array<uint8_t,knots> clock[9][fronts+1];
    bool useful=false;
    double reference[cap]{};
    static double rate(int type) {
        constexpr double estimate[12]={1.13,1,.69,1,1,1.20,1.28,2.5,.89,1.11,1.12,1};
        return estimate[type];
    }
    static double cdfGamma(double x,int r) {
        if(!r)return 1.;
        double a=1,sum=1;
        for(int i=1;i<r;++i)sum+=(a*=x/i);
        return std::max(0.,1.-std::exp(-x)*sum);
    }
    void selectCloser(const Layout& l,const Routes& routes) {
        double best=.09;
        for(int i=1;i<int(l.jobs.size());++i) {
            auto& job=l.jobs[i];
            if(!job.need || !job.open || !job.limited)continue;
            bool ok=true;
            for(int a=0;a<job.n;++a) {
                auto& next=l.jobs[job.child[a]];
                if(next.n && !next.endCandidate)ok=false;
            }
            if(!ok)continue;
            double alt=1.;
            for(int a=job.n-1;a>=0;--a) {
                int c=job.child[a];
                auto& s=l.slots[c];
                if(s.code==none) {
                    if(!s.forcedNone && !s.hasSource) {
                        int g=routes.number[c];
                        alt*=g<0?s.delay:std::min(.95,.012+routes.initial[g]);
                    }
                    continue;
                }
                if(s.limitBit && alt<best) {
                    closer=i;closingType=int(s.type);tail=a+1;best=alt;
                }
                break;
            }
        }
        if(closer>=0) {
            closing.resize(l.jobs.size());
            for(int a=closer;a>0;a=l.slots[a].parent)onPath[a]=true;
        }
    }
    void build(const Layout& l,const Routes& routes) {
        if(!l.enabled)return;
        selectCloser(l,routes);
        if(closer<0 && l.timed.empty())return;
        useful=true;
        constexpr double t[knots]={.045,.16,.355,.65,1.,1.45,2.03,2.81,3.91,5.4,7.5,11.};
        for(int k=0;k<12;++k)for(int r=0;r<=6;++r)for(int j=0;j<knots;++j) {
            double z=j==knots-1?100.:.5*(t[j]+t[j+1]);
            cdf[k][r][j]=cdfGamma(z*rate(k),r);
            if(closer>=0 && r) {
                // Density of the final arrival in this class divided by
                // the class CDF, giving its share of the maximum density.
                double a=t[j]*rate(k),v=std::exp(-a)*rate(k);
                for(int i=1;i<r;++i)v*=a/i;
                hazard[k][r][j]=v/std::max(1e-20,cdfGamma(a,r));
            }
        }
        for(int k=0;k<bins;++k)expired[k]=std::exp(-k*width);
        for(int h=0;h<=8;++h)for(int i=0;i<=fronts;++i)for(int j=0;j<knots;++j) {
            double work=t[j]*(17.4+1.1*h);
            double growth=.017*h+.028;
            double u=std::log1p(growth*work/std::max(i,1))/growth;
            clock[h][i][j]=uint8_t(std::clamp(int(.5+u/width),1,bins-1));
        }
        functions.resize(l.jobs.size());
        for(int i=int(l.jobs.size())-1;i>=1;--i){
            const auto& job=l.jobs[i];
            if(!job.n)continue;
            if(job.endCandidate) {
                double p=1;
                if(job.timed)for(int a=0;a<job.n;++a) {
                    int c=job.child[a];auto& s=l.slots[c];int g=routes.number[c];
                    if(s.code==none && !s.forcedNone) {
                        if(s.hasSource)p*=s.delay;
                        else p*=g<0?s.delay:std::clamp(.018+routes.initial[g],.012,.85);
                    }
                }
                reference[i]=p;
                for(int m=0;m<bins;++m) {
                    double v=p+(1-p)*expired[m];
                    functions[i][m]={float(v),float(1./v)};
                }
            } else {
                // With u units remaining, f'(u) + f(u) = product of the
                // child messages. Integrate a linear interpolant on each cell.
                double e=std::exp(-width);
                double b=1-(1-e)/width;
                double a=1-e-b;
                double last=0,cur=0,wait=0,old=0;
                for(int m=0;m<bins;++m) {
                    double rhs=1;
                    for(int k=0;k<job.n;++k) {
                        int c=job.child[k];
                        if(l.jobs[c].n)rhs*=functions[c][m].survival;
                    }
                    if(m)cur=e*cur+a*last+b*rhs;
                    double f=std::max(cur,1e-24);
                    functions[i][m]={float(f),float(std::min(20.,rhs/f))};
                    last=rhs;
                    if(i==closer)closing[i][m]={expired[m],0.f};
                    else if(onPath[i]) {
                        double w=1;
                        for(int k=0;k<job.n;++k) {
                            int c=job.child[k];
                            if(l.jobs[c].n)w*=onPath[c]?closing[c][m].survival:functions[c][m].survival;
                        }
                        if(m)wait=e*wait+a*old+b*w;
                        double q=std::max(wait,1e-24);
                        closing[i][m]={float(q),float(std::min(20.,w/q))};
                        old=w;
                    }
                }
            }
        }
    }
    template<class State>
    auto lastShare(const State& ctx) const {
        std::array<double,knots> total{},target{};
        for(int k:{0,2,5,6,7,8,9,10}){
            auto rem=PieceTypeSelection::instanceLimit(T(k))-ctx.spawnedCounter.instancesSpawned[k];
            if(!rem || rem>6)continue;
            if(k==closingType)target=hazard[k][rem];
            for(int j=0;j<knots;++j)total[j]+=hazard[k][rem][j];
        }
        for(int j=0;j<knots;++j)target[j]/=std::max(1e-28,total[j]);
        return target;
    }
    template<class State>
    Law predict(const State& ctx,int front) const {
        Law v;
        v.p.fill(1);
        int n=0;
        for(int k:{0,2,5,6,7,8,9,10}){
            auto rem=PieceTypeSelection::instanceLimit(T(k))-ctx.spawnedCounter.instancesSpawned[k];
            if(rem && rem<=6){
                ++n;
                for(int j=0;j<knots;++j)v.p[j]*=cdf[k][rem][j];
            }
        }
        v.active=n;
        if(n==0) {
            v.ix.fill(0);
            v.p.fill(0.);v.p[0]=1.;
            return v;
        }
        v.ix=clock[n][std::clamp(front,1,fronts)];
        for(int j=knots-1;j>0;--j)v.p[j]-=v.p[j-1];
        return v;
    }
};
}
