import test from "node:test";
import assert from "node:assert/strict";
import {seed,generate,review,publish,revise,saveEvent,removeEvent,saveGuest,retireLegacyEmailDrafts} from "../lib/model.ts";
test("unapproved publishing and AI approvals are blocked",()=>{
 const w=seed();assert.throws(()=>publish(w,"d1",1),/approval/);assert.throws(()=>review(w,"d1","AI agent","Approved","",1),/role/);assert.throws(()=>review(w,"d1","Marketing reviewer","Approved","",1),/role/);
});
test("only exact current human-approved version executes, once",()=>{
 let w=review(seed(),"d1","Owner","Approved","",1);assert.throws(()=>publish(w,"d1",2));w=publish(w,"d1",1);assert.equal(w.events.find(e=>e.id==="e3")?.publishedVersion,1);assert.throws(()=>publish(w,"d1",1));
});
test("editing invalidates approvals and stale review",()=>{
 let w=review(seed(),"d2","Marketing reviewer","Approved","",1);w=revise(w,"d2","Updated copy","");assert.throws(()=>publish(w,"d2",1));assert.throws(()=>review(w,"d2","Owner","Approved","",1));w=review(w,"d2","Owner","Approved","",2);assert.equal(publish(w,"d2",2).drafts.find(d=>d.id==="d2")?.status,"Simulated published");
});
test("marketing waits for approved current Luma publication",()=>{
 let w=generate(seed(),"e3",["Instagram"]);const d=w.drafts[0];w=review(w,d.id,"Owner","Approved","",1);assert.throws(()=>publish(w,d.id,1),/Luma/);w=publish(review(w,"d1","Owner","Approved","",1),"d1",1);assert.equal(publish(w,d.id,1).drafts[0].status,"Simulated published");
});
test("event edits supersede prior approvals and prohibit deletion of published events",()=>{
 let w=review(seed(),"d2","Owner","Approved","",1);w=saveEvent(w,{...w.events[0],price:80},"e1");assert.equal(w.drafts.find(d=>d.id==="d2")?.status,"Superseded");assert.throws(()=>publish(w,"d2",1));assert.throws(()=>removeEvent(w,"e1"));assert.equal(removeEvent(w,"e4").events.length,3);
});
test("scheduled actions wait, rejection and revision cannot execute",()=>{
 let w=revise(seed(),"d2","Schedule copy","2099-01-01T12:00:00Z");w=review(w,"d2","Owner","Approved","",2);assert.throws(()=>publish(w,"d2",2),/Scheduled/);w=review(w,"d2","Owner","Revision requested","Clarify offer",2);assert.throws(()=>publish(w,"d2",2));
});
test("duplicate generation, invalid capacity and overbooked sample guests fail",()=>{
 const w=seed();assert.throws(()=>generate(w,"e3",["Luma"]));assert.throws(()=>saveEvent(w,{...w.events[0],capacity:1},"e1"));assert.throws(()=>saveGuest(w,{id:"x",eventId:"e1",name:"Sample",email:"x@example.invalid",party:40,status:"Registered",notes:""}));
});

test("Flodesk requires new approval and unfinished legacy drafts are retired",()=>{
 let w=seed();
 const initial=w.drafts.find(d=>d.id==="d3")!;
 assert.equal(initial.channel,"Flodesk");
 w={...w,drafts:w.drafts.map(d=>d.id==="d3"?{...d,channel:"Omnisend",status:"Approved",approvedBy:"Owner",approvedVersion:d.version}:d)};
 assert.throws(()=>publish(w,"d3",1),/approval/);
 w=retireLegacyEmailDrafts(w);
 assert.equal(w.drafts.find(d=>d.id==="d3")?.status,"Superseded");
 assert.equal(w.drafts.find(d=>d.id==="d3")?.approvedVersion,undefined);
 assert.throws(()=>generate(w,"e2",["Omnisend"]),/Unknown channel/);
 w=generate(w,"e2",["Flodesk"]);
 assert.equal(w.drafts[0].channel,"Flodesk");
 assert.equal(w.drafts[0].status,"Pending approval");
});

test("Flodesk remains draft-only even after human approval",()=>{
 const w=review(seed(),"d3","Owner","Approved","",1);
 assert.throws(()=>publish(w,"d3",1),/draft-only/);
});
