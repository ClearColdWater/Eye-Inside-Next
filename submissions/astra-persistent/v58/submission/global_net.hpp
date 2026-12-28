#pragma once
#include <array>
#include <algorithm>
namespace EyeBelief::submission::guide {
struct GlobalNet {
    static constexpr unsigned D=144,H=32,J=16;
    static constexpr unsigned b1=0,a1=H,b2=a1+H*D,a2=b2+J,a3=a2+J*H,K=a3+J;
    using Vec=std::array<float,D>;
    using Middle=std::array<float,H>;
    using Feature=std::array<float,J>;
    alignas(32) std::array<float,K> w;
    static float act(float x) {
        float r=std::clamp(x+.5f,0.f,1.f);
        return .04f*x+.96f*(std::max(0.f,x-.5f)+.5f*r*r);
    }
    static float slope(float x) {return .04f+.96f*std::clamp(x+.5f,0.f,1.f);}
    template<bool train=false>
    float evaluate(const Vec& x,Middle* r1=nullptr,Feature* r2=nullptr) const {
        alignas(32) Middle t;
        alignas(32) Feature y;
        for(unsigned j=0;j<H;++j)t[j]=w[b1+j];
        for(unsigned i=0;i<D;++i) {
            if(x[i]==0)continue;
            for(unsigned j=0;j<H;++j)t[j]+=w[a1+i*H+j]*x[i];
        }
        if constexpr(train)*r1=t;
        for(unsigned k=0;k<J;++k)y[k]=w[b2+k];
        for(unsigned j=0;j<H;++j) {
            float a=act(t[j]);
            for(unsigned k=0;k<J;++k)y[k]+=w[a2+j*J+k]*a;
        }
        if constexpr(train)*r2=y;
        alignas(32) float z[J];
        for(unsigned k=0;k<J;++k)z[k]=act(y[k])*w[a3+k];
        for(unsigned step=J/2;step;step/=2)
            for(unsigned k=0;k<step;++k)z[k]+=z[k+step];
        return z[0];
    }
};
}
