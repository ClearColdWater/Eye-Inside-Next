#pragma once
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
namespace EyeBelief::submission::guide {
struct RichDescriptors {
    static constexpr unsigned d=144;
    using Vec=std::array<float,d>;
    // Aggregates of the current population state. All observations, runs
    // and streams use the same functions, including during data collection.
    static Vec initial(const Layout& l,unsigned time) {
        Vec x{};
        x[0]=float(l.slots.size())*.014f;
        x[1]=l.count*.028f;
        x[2]=l.required*.018f;
        x[3]=float(l.timed.size())*.16f;
        x[4]=float(l.loose.size())*.17f;
        x[5]=float(l.gates.size())*.24f;
        x[6]=time*.012f;
        x[7]=std::min(6.f,float(time)/std::max(10,l.count*2));
        return x;
    }
    template<class P,class State,class Map>
    static Vec extract(const P& p,const State& ctx,const Map& ids,unsigned time) {
        auto& l=p.plan();auto x=initial(l,time);
        if(!p.remaining || !p.available || p.isFinished())return x;
        int previous=IS::getTamedPieceType(ctx.lastPlaced);
        x[8]=1;
        x[9]=p.remaining*.06f;
        x[10]=p.need*.04f;
        x[11]=p.available*.045f;
        x[12]=p.remaining/float(std::max(1,l.count));
        x[13]=p.need/float(std::max(1,l.required));
        x[14]=float(p.debt)*.025f;
        x[15]=float(p.future)*.22f;
        x[16]=float(p.debt+2.1*p.need)*.12f;
        x[17]=float(p.fitted);
        x[18]=std::min(p.remaining,6)*.30f;
        x[19]=std::min(p.need,6)*.30f;
        x[20]=std::min(p.available,6)*.30f;
        x[21]=.10f*ctx.pendingChildren.size();
        x[22]=.012f*ctx.pieces.size();
        x[23]=.12f*(int(ctx.pieces.size())-int(time));
        x[24]=previous==int(T::BRANCHABLE_CORRIDOR);
        x[25]=previous==int(T::LEFT_TURN) || previous==int(T::RIGHT_TURN);
        x[26]=previous==int(T::ROOM_CROSSING);
        x[27]=previous==int(T::FIVE_WAY_CROSSING);
        int index=0;
        int totalReserved=0,active=0;
        float longest=0;
        unsigned limits=0,lastUnit=0;
        for(int k:{0,2,5,6,7,8,9,10}) {
            int r=int(PieceTypeSelection::instanceLimit(T(k)))-int(ctx.spawnedCounter.instancesSpawned[k]);
            int need=p.reserved[k];
            x[28+index]=float(r)*.5f;
            x[36+index]=float(need)*.7f;
            ++index;
            if(r==0){limits|=bitFor[k];continue;}
            if(r==1)lastUnit|=bitFor[k];
            x[96]+=float(need && r==1);
            x[97]+=float(need==r && r>1);
            x[98]+=float(r==1 && !need);
            x[99]+=float(r>1)*float(r-1)/float(Deadline::rate(k))*.12f;
            ++active;totalReserved+=need;
            if(need) {
                x[44]+=float(need==r);
                x[45]+=float(need+1==r);
                x[46]+=float(need>=2);
                if(need==r)x[47]+=float(Deadline::rate(k)*.65);
            }
            if(r==1)x[48]+=.5f;
            if(r==2)x[49]+=.5f;
            longest=std::max(longest,float(r/Deadline::rate(k)));
        }
        x[50]=active*.25f;
        x[51]=longest*.4f;
        x[52]=totalReserved*.2f;
        x[53]=(p.available-totalReserved)*.071f;
        int constrained=0,known=0,denied=0,late=0;
        int free=0,exits=0,branch=0,terminal=0,risky=0;
        for(int k:ctx.pendingChildren) {
            int id=ids[k];
            if(id>=1 && l.jobs[id].n) {
                auto& j=l.jobs[id];
                ++constrained;
                if(j.endCandidate) {
                    if(j.timed)++late;
                    else x[54]+=.65f;
                } else {
                    known+=j.firstType>=0;
                    denied+=int(bool(j.first&(1u<<previous)));
                    x[55]+=.40f*j.limited;
                    x[56]+=.24f*j.need;
                    x[57]+=.5f*(j.n>1);
                    risky+=j.hasRare;
                    x[58]+=float(.09*j.logMass);
                    int first=j.firstType;
                    if(first==int(T::BRANCHABLE_CORRIDOR))x[100]+=.60f;
                    else if(first==int(T::LEFT_TURN)||first==int(T::RIGHT_TURN))x[101]+=.55f;
                    else if(first>=0)x[102]+=.45f;
                    if(j.choice>=0)x[103]+=.58f;
                    if(j.limited==0)x[104]+=.48f;
                    int minFit=0;
                    for(int a=0;a<j.n;++a) {
                        int h=j.child[a];auto& q=l.slots[h];
                        if(q.code==masked)x[105]+=.58f;
                        if(q.code==flat)x[106]+=.58f;
                        x[107]+=float((q.limitBit&lastUnit)!=0);
                        if(q.limitBit) {
                            unsigned k=unsigned(q.type);
                            auto left=PieceTypeSelection::instanceLimit(q.type)-ctx.spawnedCounter.instancesSpawned[k];
                            x[108]+=float(left==p.reserved[k]);
                        }
                        if(q.code==14)x[109]+=1.f;
                        if(q.code==12||q.code==13||q.code==libraries)x[110]+=1.f;
                        if(q.terminal)continue;
                        minFit+=std::popcount(unsigned(combine(p.masks[h],q.siblings)&511));
                    }
                    x[111]+=.071f*minFit;
                    if(!j.hasRare && j.choice<0) {
                        float u=float(l.estimate(id,p.masks,noLast,limits,false,lastUnit)/std::max(1e-12,j.mass));
                        float d=std::clamp(u-1.f,-1.f,2.f);
                        x[112]+=.69f*d;
                        x[113]=std::max(x[113],d);
                        x[114]=std::min(x[114],d);
                        x[115]+=float(u<.5f);
                    }
                }
            } else {
                auto& b=ctx.pieces[k];auto t=b.getPieceType();
                if(t==T::LIBRARY || t==T::SMALL_CORRIDOR || t==T::PORTAL_ROOM){++terminal;continue;}
                ++free;
                ++exits;
                if(t==T::ROOM_CROSSING)exits+=2,++branch;
                else if(t==T::BRANCHABLE_CORRIDOR || t==T::FIVE_WAY_CROSSING) {
                    for(bool a:b.info.attemptChild_offset_1)if(a)++exits;
                    ++branch;
                }
            }
        }
        int productive=std::max(1,constrained-late+free);
        x[59]=.25f*constrained;
        x[60]=.36f*known;
        x[61]=.85f*denied;
        x[62]=.50f*late;
        x[63]=.15f*free;
        x[64]=.09f*exits;
        x[65]=.23f*branch;
        x[66]=.42f*terminal;
        x[67]=.5f*risky;
        x[68]=float(known)/productive;
        x[69]=float(denied)*3.f/productive;
        x[70]=float(constrained)/std::max(1,p.remaining);
        x[71]=float(exits)/std::max(1,free);
        x[72]=float(p.need)/std::max(1,productive)*.44f;
        x[73]=std::min(6.f,float(p.available)/productive)*.4f;
        x[74]=float(exits)/std::max(2,p.available)*.38f;
        int waiting=0,pending=0;
        for(int c:l.loose) {
            auto& s=l.slots[c];auto& j=l.jobs[s.parent];
            if(p.status[s.parent]==2)continue;
            bool reached=p.status[s.parent]==1;
            int g=p.routes->number[c];
            float prior=g>=0?p.routes->initial[g]:0.f;
            if(p.matched(c)) {
                x[75]+=.5f;
                x[116]+=s.code<3;
                x[117]+=j.timed;
                x[118]+=reached;
                x[119]+=float(prior<.01f);
                continue;
            }
            bool sh=s.code<3;
            if(sh)x[76]+=.8f;
            else if(!j.timed)x[77]+=.8f;
            else {++waiting;pending+=reached;}
            x[78]+=.5f*reached;
            float supp=g>=0?std::max(0.f,p.support[g]):0.f;
            float u=std::min(2.f,supp/(.009f+prior));
            if(j.timed) {
                x[120]+=u;
                x[121]+=reached && prior>.045f;
                x[122]+=j.open>1;
                x[123]+=prior;
            } else {
                x[124]+=u;
                x[125]+=float(supp>.10f);
                x[126]+=float(!supp && prior>.0001f);
                x[127]+=float(prior<.01f);
                x[128]+=.09f*s.place.depth;
                x[129]+=j.open>1;
                x[130]+=float(!sh && reached);
                x[131]+=.65f*j.limited;
                Mask m=combine(p.masks[c],s.siblings);
                x[132]+=.12f*std::popcount(unsigned(m&511));
                x[133]+=float(bool(m>>10));
                if(!sh) {
                    double fail=s.probability(m,noLast,limits);
                    x[134]+=float(std::min(1.,fail*24.));
                    x[135]+=float(fail<.0002);
                }
            }
            if(!j.timed) {
                float v=float(p.openChance(c));
                x[79]+=.34f*std::log(v);
                x[80]+=float(reached && sh);
                if(v<.075f)x[81]+=.7f;
            } else x[82]+=float(p.openChance(c));
        }
        for(auto& g:l.gates) {
            auto& s=l.slots[g.connector];
            if(p.status[s.parent]==2 || p.matched(g.connector))continue;
            if(l.slots[g.connector].code<3)x[136]+=.66f;
            if(p.status[g.src.front()]==1)x[137]+=.66f;
            if(p.status[s.parent]==1 && p.status[g.src.front()]!=1)x[138]+=.76f;
            if(!p.status[s.parent] && !p.status[g.src.front()])x[139]+=.46f;
            x[83]+=.6f;
            x[84]+=p.status[s.parent]==1;
        }
        for(int id:l.timed)if(p.status[id]!=2)x[85]+=.35f;
        x[86]=.28f*waiting;
        x[87]=.33f*pending;
        x[88]=float(std::min(4,waiting))*.6f;
        x[89]=float(p.deadline->closer>0 && p.status[p.deadline->closer]!=2);
        x[90]=float(p.deadline->closer>0 && p.status[p.deadline->closer]==1);
        x[91]=float(p.need==0);
        x[92]=std::min(4.f,float(totalReserved)/p.available*2.5f);
        x[93]=std::min(4.f,float(p.need)/p.available);
        x[94]=std::min(4.f,20.f*longest/float(productive+3)*.4f);
        x[95]=std::min(4.f,float(1+exits)*.3f/(known+1));
        x[140]=.25f*std::max(0,p.remaining-late);
        x[141]=.60f*float(active==1);
        x[142]=float(std::min(p.available,8))/(totalReserved+1);
        x[143]=float(p.need-std::max(0,totalReserved))*.09f;
        for(float& v:x)v=std::clamp(v,-6.f,6.f);
        return x;
    }
};
}
