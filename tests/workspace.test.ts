import test from "node:test";
import assert from "node:assert/strict";
import {brandToday,filterDrafts,filterEvents,summarize} from "../lib/workspace.ts";
import type {Draft,EventRecord} from "../lib/backend.ts";
const event=(id:string,date:string,overrides:Partial<EventRecord>={}):EventRecord=>({id,brand:"himaya",name:id,date,start:"14:00",end:"16:00",location:"Tucson",price:"75.00",capacity:40,description:"Garden gathering",version:1,published_version:null,created_at:"",updated_at:"",...overrides});
const draft=(id:string,event:string,status:Draft["status"],overrides:Partial<Draft>={}):Draft=>({id,event,event_name:event,brand:"himaya",event_version:1,channel:"Flodesk",title:id,generation_source:"chatgpt",email_subject:"Invitation",content:"Copy",scheduled_at:null,version:1,status,feedback:"",approval:null,...overrides});
test("calendar day respects the brand time zone",()=>{
 const now=new Date("2027-01-02T02:00:00Z");
 assert.equal(brandToday("America/Phoenix",now),"2027-01-01");
 assert.equal(brandToday("Asia/Manila",now),"2027-01-02");
});
test("events search, status filter and chronological ordering do not mutate inputs",()=>{
 const rows=[event("Late","2027-03-02"),event("Early","2027-01-02",{published_version:1}),event("Updated","2027-02-01",{version:2,published_version:1})];
 assert.deepEqual(filterEvents(rows,"tucson","all").map(e=>e.id),["Early","Updated","Late"]);
 assert.deepEqual(filterEvents(rows,"","published").map(e=>e.id),["Early"]);
 assert.deepEqual(filterEvents(rows,"","draft").map(e=>e.id),["Updated","Late"]);
 assert.deepEqual(rows.map(e=>e.id),["Late","Early","Updated"]);
});
test("draft search and filters combine and prioritize pending reviews",()=>{
 const rows=[draft("approved","Tea","approved"),draft("pending","Tea","pending"),draft("revision","Cake","revision",{channel:"Instagram"}),draft("rejected","Tea","rejected")];
 assert.deepEqual(filterDrafts(rows,"","all").map(d=>d.id),["pending","revision","approved","rejected"]);
 assert.deepEqual(filterDrafts(rows,"invitation","all","Flodesk","Tea").map(d=>d.id),["pending","approved","rejected"]);
 assert.deepEqual(filterDrafts(rows,"tea","revision"),[]);
 assert.deepEqual(filterDrafts(rows,"","pending").map(d=>d.id),["pending"]);
});
test("overview metrics count current event versions and calendar dates only",()=>{
 const events=[event("Tea","2027-01-04",{version:2}),event("Past","2026-12-31")];
 const drafts=[draft("old","Tea","approved"),draft("current","Tea","pending",{event_version:2}),draft("revise","Tea","revision",{event_version:2}),draft("approve","Past","approved"),draft("orphan","Gone","pending")];
 assert.deepEqual(summarize(events,drafts,"2027-01-01"),{upcoming:1,pending:1,revision:1,approved:1});
});
