#pragma once
// Requires the geometry and hidden-route definitions.

namespace EyeBelief::submission::guide {
struct LocalSignal {
    static constexpr int dim=96;
    using Vec=std::array<float,dim>;
    struct Focus {
        int c=0,g=-1;
        float initial=0;
        int pathCount=0;
        struct Origin {int slot,owner;float share,reach;};
        std::vector<Origin> origins;
    };
    static constexpr int capGoals=7;
    std::vector<Focus> focuses;
    static float logp(float x) {return std::log(std::max(1.e-8f,x));}
    void build(const Layout& l,const Routes& r,Remote& remote,const Obs& obs) {
        for(int c:l.loose) {
            auto& t=l.slots[c];
            if(l.jobs[t.parent].timed)continue;
            if(focuses.size()>=capGoals)break;
            if(!remote.grid) {
                auto tab=std::make_shared<Reach>();
                if(!tab->read())break;
                remote.grid=std::move(tab);
            }
            auto& f=focuses.emplace_back();f.c=c;
            f.g=r.number[c];
            for(int i=2;i<int(l.slots.size());++i) {
                auto& x=l.slots[i];
                if(l.jobs[i].n || x.terminal || x.type==T::LIBRARY || l.ancestor(t.parent,i))continue;
                bool known=x.regular;
                float reach=0;
                if(x.code==masked || x.code==flat)
                    reach=Reach::discount*remote.grid->score(x.place,t);
                else if(known && observation::maxChildCount(O(x.code))) {
                    eachConnector(x.place,x.code,x.box,[&](int k,Place q,double prob) {
                        if(prob<1 && obs.nodes[i].branchAttemptLikelihood)prob=(*obs.nodes[i].branchAttemptLikelihood)[k];
                        reach+=float(prob)*Reach::discount*remote.grid->score(q,t);
                    });
                }
                float w=0;
                for(int a:r.entries[i]) {
                    if(known && r.stems[a].goal==f.g)w+=r.stems[a].average;
                    if(!known && r.actions[a].goal==f.g)w+=float(Routes::discount)*r.actions[a].average;
                }
                if(reach<.000004f && w==0)continue;
                f.origins.push_back({i,known?i:x.parent,w,reach});
                f.initial+=reach;
                f.pathCount+=w>0;
            }
        }
    }
    template<class P,class State,class Map>
    static Vec get(const Focus& f,const P& p,const State& ctx,const Map& ids,int time) {
        auto& l=p.plan();auto& r=*p.routes;
        auto& s=l.slots[f.c];auto& j=l.jobs[s.parent];
        int g=f.g;
        Vec x{};
        x[0]=1;
        x[1]=.014f*l.slots.size();
        x[2]=.016f*time;
        x[3]=.073f*p.remaining;
        x[4]=.052f*p.need;
        x[5]=.056f*p.available;
        x[6]=.10f*ctx.pendingChildren.size();
        x[7]=.19f*std::min(p.available,10);
        x[8]=.50f*p.need/std::max(1,p.available);
        x[9]=.6f*l.loose.size();
        x[10]=s.code==0;
        x[11]=s.code==1;
        x[12]=s.code==2;
        x[13]=s.code==none;
        x[14]=.14f*s.place.depth;
        x[15]=.48f*j.n;
        x[16]=.66f*j.open;
        x[17]=.79f*j.need;
        x[18]=.8f*j.limited;
        x[19]=s.parent==p.deadline->closer;
        x[20]=p.status[s.parent]==1;
        int dest=s.parent,d=1;
        while(dest>0 && !p.status[dest]){dest=l.slots[dest].parent;++d;}
        x[21]=.38f*d;
        x[22]=1.f/d;
        x[23]=-.36f*logp(float(p.openChance(f.c)));
        float sup=g<0?0.f:std::max(0.f,p.support[g]);
        float base=g<0?0.f:r.initial[g];
        x[24]=-.33f*logp(.0001f+sup);
        x[25]=-.33f*logp(.0001f+base);
        x[26]=.31f*logp((sup+.001f)/(base+.001f));
        x[27]=sup==0;
        x[28]=base==0;
        x[29]=.5f*f.pathCount;
        x[30]=.25f*f.origins.size();
        x[31]=-.34f*logp(.00005f+f.initial);
        float latent=0,live=0,active=0,nearest=0,shortWait=0;
        for(auto& o:f.origins) {
            if(p.status[o.slot])continue;
            int id=o.owner,w=1;
            while(id>0 && !p.status[id]){id=l.slots[id].parent;++w;}
            int h=std::min(cap,w);
            float a=wins[h][std::min(cap,d)];
            latent+=o.reach;
            active+=o.share;
            nearest+=a*o.reach;
            shortWait+=a*o.share;
        }
        float best=0;
        int count=0;
        for(int k:ctx.pendingChildren) {
            int id=ids[k];
            if(id>=0 && l.jobs[id].n)continue;
            auto& room=ctx.pieces[k];int o=Remote::outcome(room.getPieceType());
            if(o<3 || o>=12)continue;
            ++count;
            float u=p.remote->left(room,s);
            live+=u;best=std::max(best,u);
        }
        x[32]=-.34f*logp(.00005f+latent);
        x[33]=-.34f*logp(.00005f+live);
        x[34]=-.34f*logp(.00005f+live+latent);
        x[35]=-.34f*logp(.00005f+best);
        x[36]=-.34f*logp(.00005f+nearest+live*wins[1][d]);
        x[37]=-.34f*logp(.00005f+active);
        x[38]=-.34f*logp(.00005f+shortWait+std::max(0.f,sup-active)*wins[1][d]);
        x[39]=best/(live+latent+.0003f);
        x[40]=count*.16f;
        x[41]=.32f*logp((live+latent+.0002f)/(f.initial+.0002f));
        x[42]=.32f*logp((live+latent+.0002f)/(sup+.0002f));
        x[43]=live==0;
        x[44]=.08f*s.place.y-4;
        x[45]=.12f*std::popcount(unsigned(s.initial&511));
        Mask m=combine(p.masks[f.c],s.siblings);
        x[46]=.2f*std::popcount(unsigned(m&511));
        x[47]=m&1;
        x[48]=bool(m>>10);
        x[49]=.2f*std::popcount(unsigned(s.siblings&511));
        unsigned limits=0;
        for(int k:{0,2,5,6,7,8,9,10}) {
            unsigned left=PieceTypeSelection::instanceLimit(T(k))-ctx.spawnedCounter.instancesSpawned[k];
            if(!left)limits|=bitFor[k];
            else if(p.reserved[k]==left)x[50]+=.62f;
        }
        x[51]=.29f*std::popcount(limits);
        int prev=noLast;
        for(int a=0;a<j.n;++a) {
            int i=j.child[a];auto& q=l.slots[i];
            if(i==f.c){x[52]=.6f*a;break;}
            if(q.updates)prev=q.last;
            else if(q.code>=masked)prev=noLast;
        }
        if(s.code==none) {
            float now=float(s.probability(m,prev,limits));
            float later=float(s.probability(m,prev,192));
            x[53]=-.30f*logp(.000001f+now);
            x[54]=-.30f*logp(.000001f+later);
            x[55]=.37f*logp((now+.0001f)/(sup+.0001f));
            x[56]=.37f*logp((now+.0001f)/(live+latent+.0001f));
        }
        x[57]=prev!=int(noLast);
        x[58]=ctx.lastPlaced==T::BRANCHABLE_CORRIDOR;
        x[59]=.37f*float(l.timed.size());
        x[60]=.16f*float(p.future);
        x[61]=.024f*float(p.debt);
        x[62]=.015f*ctx.pieces.size();
        x[63]=.35f*p.remaining/std::max(1,count);
// Current viability of a forecast route. A stored prefix can still
        // exist in the cursor list when an unrelated room has cut it off.
        float frontMass=0,ready=0,blocked=0,usable=0,forced=0,slow=0;
        float bestOffer=0,weak=0;
        int sources=0;
        if(g>=0)for(auto& cursor:p.paths) {
            auto& st=r.stems[cursor.stem];if(st.goal!=g)continue;
            for(int k=0;k<5;++k)if(int h=st.actions[k]) {
                if(k && !p.branchActive(cursor.piece,k))continue;
                auto& action=r.actions[h];++sources;frontMass+=action.average;
                bestOffer=std::max(bestOffer,action.average);
                ready+=action.depths.mass[0];
                for(int i=1;i<int(action.depths.mass.size());++i)slow+=action.depths.mass[i]*wins[1+i][d];
                for(int v=0;v<15;++v)if(action.potential[v]>0 && action.prob[v]>0) {
                    float u=action.potential[v]*action.prob[v];
                    if(v>=3) {
                        int type=int(types[v]);
                        int n=PieceTypeSelection::instanceLimit(types[v]);
                        if(n && int(ctx.spawnedCounter.instancesSpawned[type])+p.reserved[type]>=n) {
                            forced+=u;continue;
                        }
                        if(find_intersecting(ctx.existingBoxes,action.at.actual(v))!=-1) {
                            blocked+=u;continue;
                        }
                        if(types[v]==ctx.lastPlaced)weak+=u;
                    }
                    usable+=u;
                }
            }
        }
        float inFlight=0,prior=0,peak=0,companions=0;
        int latentCount=0;
        for(auto& o:f.origins)if(!p.status[o.slot] && p.status[o.owner]!=2 && o.share>0) {
            prior+=o.share;
            if(p.status[o.owner])inFlight+=o.share;
            peak=std::max(peak,o.share);
            ++latentCount;
        }
        float coupled=0,oldJoint=0;
        if(g>=0)for(int i=0;i<int(p.joint->pairs.size());++i) {
            auto& pair=p.joint->pairs[i];
            if(pair.a!=g && pair.b!=g)continue;
            int c=r.target[pair.a==g?pair.b:pair.a];
            oldJoint+=pair.initial;
            if(p.status[l.slots[c].parent]==2 || p.matched(c))continue;
            companions+=1;
            coupled+=std::max(0.f,p.jointMass[i])/std::max(1.e-6f,float(p.openChance(c)));
        }
        constexpr float c0=.00001f;
        x[64]=-.30f*logp(frontMass+c0);
        x[65]=-.30f*logp(ready+c0);
        x[66]=-.30f*logp(usable+c0);
        x[67]=-.30f*logp(slow+ready*wins[1][d]+c0);
        x[68]=-.30f*logp(prior+usable+c0);
        x[69]=-.30f*logp(peak+bestOffer+c0);
        x[70]=.30f*logp((usable+prior+c0)/(frontMass+prior+c0));
        x[71]=.30f*logp((usable+prior+c0)/(sup+c0));
        x[72]=ready/(frontMass+prior+c0);
        x[73]=blocked/(frontMass+prior+c0);
        x[74]=forced/(frontMass+prior+c0);
        x[75]=weak/(frontMass+prior+c0);
        x[76]=inFlight/(prior+frontMass+c0);
        x[77]=bestOffer/(prior+frontMass+c0);
        x[78]=.25f*sources;
        x[79]=.3f*latentCount;
        x[80]=sources==0;
        x[81]=latentCount==0;
        x[82]=prior+usable<c0;
        x[83]=g>=0 && r.refined[g];
        x[84]=g>=0 && p.remote->which[g]>=0;
        x[85]=coupled>0;
        x[86]=.30f*logp(1+coupled/(sup+.0001f));
        x[87]=.3f*logp((oldJoint+c0)/(base+c0));
        x[88]=.55f*companions;
        x[89]=.17f*std::max(0,p.available-p.need);
        x[90]=.3f*std::min(8,p.need);
        x[91]=.28f*std::min(8,p.remaining);
        x[92]=.46f*l.gates.size();
        x[93]=d==1;
        x[94]=.05f*float(d*count);
        x[95]=p.need==0;
        for(float& u:x)u=std::clamp(u,-5.f,5.f);
        return x;
    }
};
}
