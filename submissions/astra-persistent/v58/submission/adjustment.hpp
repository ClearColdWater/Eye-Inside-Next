#pragma once
#include "layout.hpp"

namespace EyeBelief::submission::guide {
// State-dependent part of a fitted look-ahead likelihood. Parameters are
// derived only from this bootstrap's pilot. Centering at the midpoint of
// the two populations removes an unneeded time-dependent multiplicative
// constant from the auxiliary weights.
struct Adjustment {
    static constexpr unsigned dim=28;
    using Features=std::array<float,dim>;
    struct Example {
        Features x{};
        Bits unpaid{};
    };
    struct Row {
        int step=0;
        double offset=0;
        std::array<double,dim> w{};
        double apply(const Features& x) const {
            double v=offset;
            for(unsigned j=0;j<dim;++j)v+=x[j]*w[j];
            return std::clamp(v,-2.8,2.8);
        }
        static Row interpolate(const Row& a,const Row& b,int t) {
            double x=double(t-a.step)/std::max(1,b.step-a.step);
            Row r;
            r.step=t;r.offset=a.offset+(b.offset-a.offset)*x;
            for(unsigned j=0;j<dim;++j)r.w[j]=a.w[j]+(b.w[j]-a.w[j])*x;
            return r;
        }
    };
    std::vector<Row> knots;
    Row current;
    bool setTime(int t) {
        if(knots.empty() || t>=knots.back().step)return false;
        auto b=std::upper_bound(knots.begin(),knots.end(),t,
              [](int t,const Row& r){return t<r.step;});
        current=Row::interpolate(*(b-1),*b,t);
        return true;
    }
    // Estimate a linear log density ratio from the difference of the
    // filtered and smoothed means and their pooled within-class covariance.
    static Row estimate(int t,double ess,const std::vector<Example>& samples,
                        const std::vector<double>& p,const std::vector<double>& q) {
        Row r;
        r.step=t;
        double a[dim]{},b[dim]{};
        alignas(64) double gram[dim][dim]{};
        for(unsigned i=0;i<samples.size();++i) {
            if(p[i]+q[i]<1e-12)continue;
            const auto& x=samples[i].x;
            for(unsigned j=0;j<dim;++j) {
                a[j]+=x[j]*p[i];
                b[j]+=x[j]*q[i];
                if(x[j]==0)continue;
                double mass=.5*(p[i]+q[i])*x[j];
                for(unsigned k=0;k<dim;++k)gram[j][k]+=mass*x[k];
            }
        }
        double ridge=.038+9./std::max(ess,1.);
        for(unsigned j=0;j<dim;++j) {
            for(unsigned k=0;k<dim;++k)gram[j][k]-=.5*(a[j]*a[k]+b[j]*b[k]);
            gram[j][j]+=ridge;
            r.w[j]=b[j]-a[j];
        }
        for(unsigned j=0;j<dim;++j) {
            double s=1./std::max(ridge*.5,gram[j][j]);
            for(unsigned k=j+1;k<dim;++k) {
                double c=gram[k][j]*s;
                for(unsigned h=j+1;h<dim;++h)gram[k][h]-=c*gram[j][h];
                r.w[k]-=c*r.w[j];
            }
        }
        double fitted=0;
        for(int j=dim-1;j>=0;--j) {
            for(unsigned k=j+1;k<dim;++k)r.w[j]-=gram[j][k]*r.w[k];
            r.w[j]/=std::max(ridge*.5,gram[j][j]);
            fitted+=r.w[j]*(b[j]-a[j]);
        }
        double strength=.80*ess/(ess+18.)/std::sqrt(1.+.22*std::max(0.,fitted));
        for(unsigned j=0;j<dim;++j) {
            r.w[j]*=strength;
            r.offset-=r.w[j]*.5*(a[j]+b[j]);
        }
        return r;
    }
    template<class Frames>
    void fit(const Frames& frames,const std::array<double,cap>& shift) {
        if(frames.size()<=1)return;
        unsigned n=unsigned(frames.size()),m=unsigned(frames[0].weights.size());
        std::vector<std::vector<double>> normalized;
        for(auto& f:frames) {
            auto& p=normalized.emplace_back(f.weights);
            double s=0;
            for(unsigned i=0;i<m;++i)if(p[i]>0.) {
                Bits u=f.samples[i].unpaid;
                double y=0;
                for(uint64_t k=u.a;k;k&=k-1)y+=shift[std::countr_zero(k)];
                for(uint64_t k=u.b;k;k&=k-1)y+=shift[64+std::countr_zero(k)];
                s+=(p[i]*=std::exp(y));
            }
            for(auto& a:p)a/=s;
        }
        knots.emplace_back();
        std::vector<double> q(m),tmp(m);
        for(unsigned h=0;h+1<n;++h) {
            double ess=0;
            for(unsigned end=std::min(n-1,h+6);end>h;--end) {
                q=normalized[end];
                for(unsigned k=end;k>h;--k){
                    auto& parent=frames[k].parent;
                    std::fill(tmp.begin(),tmp.end(),0.);
                    for(unsigned i=0;i<m;++i)tmp[parent[i]]+=q[i];
                    q.swap(tmp);
                }
                double v=0;
                for(double a:q)v+=a*a;
                ess=1./v;
                if(ess>=std::max(36.,.07*m))break;
            }
            auto& f=frames[h];
            knots.push_back(estimate(f.step,ess,f.samples,normalized[h],q));
        }
        int t=knots.back().step;
        knots.emplace_back().step=t+16;
    }
};
}
