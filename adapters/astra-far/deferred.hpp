#pragma once
#include "routes.hpp"
#include <memory>

namespace EyeBelief::submission::guide {

// The observation is shared. A connector below an ambiguous room acquires
// coordinates only in a particle that has actually chosen that room.
// Descendants with determined shapes can then be located in the same pass.
struct Deferred {
    struct Bound {
        int id;
        std::shared_ptr<const Slot> geometry;
    };
    std::vector<Bound> pending;

    // Static guidance and live expansion estimates use the same scoring
    // function. Only the latter can see particle-specific connector shapes.
    struct View {
        const Layout& layout;
        const Deferred& state;
        const Slot& operator[](int id) const {
            const auto& s=layout.slots[id];
            if(!s.located)for(const auto& b:state.pending)
                if(b.id==id)return *b.geometry;
            return s;
        }
    };
    View view(const Layout& layout) const { return {layout,*this}; }

    void release(int id) {
        for(auto& b:pending)if(b.id==id) {
            b=std::move(pending.back());
            pending.pop_back();
            return;
        }
    }

    void mark(const Box& placed,std::vector<Mask>& masks) const {
        for(auto& b:pending)
            masks[b.id]=combine(masks[b.id],b.geometry->intersects(placed));
    }

    bool obstructs(const Box& candidate) const {
        for(auto& b:pending)
            if(b.geometry->requiresBox() && b.geometry->box.intersectWith(candidate))return true;
        return false;
    }

    // Only the first ambiguous parent starts each pass. When a determined
    // descendant is generated its own children are already in pending.
    template<class Pieces>
    void bind(const Layout& l,const Obs& obs,int id,Place at,int outcome,const Box& box,
              const Pieces& pieces,std::vector<Mask>& masks) {
        eachConnector(at,outcome,box,[&](int side,Place child,double) {
            int c=obs.nodes[id].ch[side];
            if(c<0)return;
            const auto& s=l.slots[c];
            if(s.located || s.code==flat)return;
            auto shape=std::make_shared<Slot>(s);
            shape->prepareGeometry(child);
            if(s.requiresBox())shape->box=s.guaranteed(child);
            else if(s.code<3)shape->box=child.actual(s.code);
            // Connectors are visited in generator order. Earlier siblings
            // are already bound, even if their actual rooms are still pending.
            for(int k=0;k<side;++k) {
                int prev=obs.nodes[id].ch[k];
                if(prev<0)continue;
                const Slot& q=view(l)[prev];
                if(q.requiresBox() || q.code<3)
                    shape->siblings=combine(shape->siblings,shape->intersects(q.box));
            }
            // Fallback corridor length depends on the FIRST blocker.
            Mask value=shape->initial;
            for(auto& existing:pieces)
                value=combine(value,shape->intersects(existing.info.boundingBox));
            masks[c]=value;
            pending.push_back({c,shape});
            if(l.jobs[c].n && s.regular)
                bind(l,obs,c,child,s.code,shape->box,pieces,masks);
        });
    }

    // Look ahead before choosing an ambiguous parent. An obstructed child
    // is a bad forecast. Never turn a forecast into a zero in the proposal.
    bool obstructedChild(const Layout& l,const Obs& obs,int id,Place at,int outcome,
                         const SoABoundingBox& placed) const {
        bool conflict=false;
        eachConnector(at,outcome,at.actual(outcome),[&](int side,Place child,double) {
            int c=obs.nodes[id].ch[side];
            if(c<0 || !l.slots[c].requiresBox())return;
            Box b=l.slots[c].guaranteed(child);
            conflict|=child.doomed() || !canStrongholdGoDeeper(b) || obstructs(b) ||
                      find_intersecting(placed,b)!=-1 || find_intersecting(l.boxes,b)!=-1;
        });
        return conflict;
    }
};
}
