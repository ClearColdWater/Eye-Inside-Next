#pragma once
#include "adjustment.hpp"

namespace EyeBelief::submission::guide {
// Pilot-only fixed-lag smoothing. Each row contains cumulative differences
// between predicted and realized expansion counts. Copying a particle only
// copies its index into the most recent slice. All storage dies with the pilot.
struct Pilot {
    struct Slice {
        std::vector<double> weights;
        std::vector<uint32_t> parent;
        std::vector<float> score;
        std::vector<Adjustment::Example> samples;
        int step=0;
    };
    std::vector<Slice> frames;
    unsigned next=4;
    template<class Population,class Weights>
    void sample(unsigned m,Population pop,const Weights& weights,int step=10000) {
        auto& f=frames.emplace_back();
        f.weights.assign(weights.begin(),weights.begin()+pop.size());
        f.step=step;
        f.samples.resize(pop.size());
        f.parent.resize(pop.size());
        f.score.resize(pop.size()*m);
        for(unsigned i=0;i<pop.size();++i) {
            auto& p=pop[i];f.parent[i]=p.cursor;
            p.cursor=i;
            if(!f.weights[i])continue;
            if(step!=10000 && p.remaining)f.samples[i].x=p.features();
            for(unsigned j=2;j<m;++j) {
                f.score[i*m+j]=p.exposure[j]-float(p.status[j]==2);
                if(p.status[j]!=2)f.samples[i].unpaid.set(j);
            }
        }
    }
    // Choose the longest lookahead with enough independent lineages.
    // A collapse in a late batch should not erase an informative prefix.
    void smooth(unsigned m,std::array<double,cap>& result) const {
        result.fill(1.);
        if(frames.empty())return;
        int n=int(frames.size()),count=int(frames[0].parent.size());
        std::vector<double> w(count),tmp(count);
        for(int b=0;b<n;++b) {
            double ess=0;
            for(int end=std::min(n-1,b+5);end>=b;--end) {
                w=frames[end].weights;
                for(int k=end;k>b;--k) {
                    auto& parent=frames[k].parent;
                    std::fill(tmp.begin(),tmp.end(),0.);
                    for(int i=0;i<count;++i)tmp[parent[i]]+=w[i];
                    swap(tmp,w);
                }
                double sum2=0;
                for(double v:w)sum2+=v*v;
                ess=1./sum2;
                if(ess>=std::max(25.,.055*count))break;
            }
            auto& f=frames[b];
            double shrink=ess/(ess+15.);
            for(int i=0;i<count;++i)if(w[i]>0) {
                auto* p=f.score.data()+i*m;
                double q=shrink*w[i];
                if(b) {
                    auto* old=frames[b-1].score.data()+f.parent[i]*m;
                    for(unsigned j=2;j<m;++j)result[j]+=q*(p[j]-old[j]);
                } else {
                    for(unsigned j=2;j<m;++j)result[j]+=q*p[j];
                }
            }
        }
    }
};
}
