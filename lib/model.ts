export type BrandId = "himaya" | "teal" | "living";
export type Brand = {id:BrandId;name:string;short:string;location:string;timezone:string;color:string;initials:string};
export const brands:Brand[]=[
{id:"himaya",name:"Himaya Garden",short:"Himaya",location:"Tucson, AZ",timezone:"America/Phoenix",color:"#52785b",initials:"HG"},
{id:"teal",name:"The Edible Arts Lab",short:"TEAL",location:"Tacoma, WA",timezone:"America/Los_Angeles",color:"#b77949",initials:"TA"},
{id:"living",name:"Living to Create with Odette",short:"Living to Create",location:"Virtual / TBD",timezone:"America/Los_Angeles",color:"#8b719d",initials:"LC"}];
export type Role="Owner"|"Marketing reviewer"|"Team member"|"AI agent";
export type EventInput={brand:BrandId;name:string;date:string;start:string;end:string;location:string;price:number;capacity:number;description:string};
export type Experience=EventInput & {id:string;version:number;sold:number;publishedVersion?:number};
export type Channel="Luma"|"Instagram"|"Facebook"|"Flodesk"|"Omnisend"|"Shopify"|"Google Business Profile";
export type Status="Pending approval"|"Approved"|"Revision requested"|"Rejected"|"Simulated published"|"Superseded";
export type Draft={id:string;eventId:string;eventVersion:number;brand:BrandId;channel:Channel;title:string;content:string;scheduledAt:string;version:number;status:Status;approvedVersion?:number;approvedBy?:Role;approvedAt?:string;feedback?:string;publishedAt?:string};
export type Guest={id:string;eventId:string;name:string;email:string;party:number;status:"Registered"|"Checked in"|"Needs follow-up";notes:string};
export type Agent={id:string;name:string;description:string;instructions:string;enabled:boolean;brand:BrandId};
export type Activity={id:string;at:string;message:string;brand:BrandId};
export type Workspace={events:Experience[];drafts:Draft[];guests:Guest[];agents:Agent[];activity:Activity[];integrationTasks:Record<string,boolean>};
export const channels:Channel[]=["Instagram","Facebook","Flodesk","Shopify","Google Business Profile"];
export const brandOf=(id:BrandId)=>brands.find(b=>b.id===id)!;
export const uid=()=>crypto.randomUUID();
export const now=()=>new Date().toISOString();
export const money=(value:number)=>value.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2});
export const dateLabel=(v:string)=>new Date(v+"T12:00:00").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"});
export const blankEvent=(brand:BrandId):EventInput=>({brand,name:"",date:"",start:"14:00",end:"16:00",location:brandOf(brand).location,price:75,capacity:40,description:""});
export const templates=[{name:"Filipino Heritage High Tea",brand:"himaya",price:75,capacity:40,description:"A curated afternoon celebrating Filipino heritage, connection and the joy of gathering."},{name:"Edible Monet Workshop",brand:"teal",price:89,capacity:20,description:"Explore color and creativity in a guided edible art workshop."},{name:"The Art of Becoming",brand:"living",price:49,capacity:25,description:"A reflective session on creativity and personal growth."}] as const;
export function seed():Workspace{
 const events:Experience[]=[
 {...blankEvent("himaya"),id:"e1",name:"Filipino Heritage High Tea",date:"2027-02-20",description:templates[0].description,version:1,sold:24,publishedVersion:1},
 {...blankEvent("teal"),id:"e2",name:"Edible Monet Workshop",date:"2027-02-27",price:89,capacity:20,description:templates[1].description,version:1,sold:12,publishedVersion:1},
 {...blankEvent("living"),id:"e3",name:"The Art of Becoming",date:"2027-03-06",price:49,capacity:25,description:templates[2].description,version:1,sold:0},
 {...blankEvent("himaya"),id:"e4",name:"Classic Garden High Tea",date:"2027-03-13",capacity:32,description:"An afternoon of tea and conversation in the garden.",version:1,sold:0}];
 const drafts:Draft[]=[
 {id:"d1",eventId:"e3",eventVersion:1,brand:"living",channel:"Luma",title:"The Art of Becoming · Event listing",content:eventContent(events[2]),scheduledAt:"",version:1,status:"Pending approval"},
 {id:"d2",eventId:"e1",eventVersion:1,brand:"himaya",channel:"Instagram",title:"High Tea · Instagram announcement",content:"Gather with us for a celebration of Filipino heritage over tea and delightful bites. Join us in Tucson on February 20. Tickets are $75. Reserve through the approved event listing.",scheduledAt:"",version:1,status:"Pending approval"},
 {id:"d3",eventId:"e2",eventVersion:1,brand:"teal",channel:"Flodesk",title:"Edible Monet · Email announcement",content:"Discover the joy of painting with buttercream! Join our Edible Monet experience on February 27 in Tacoma. Tickets are $89. Reserve through the approved event listing.",scheduledAt:"",version:1,status:"Pending approval"}];
 const profiles=[["planner","Event Planner","Event concepts and listing drafts"],["social","Social Media Manager","Social announcements and content plans"],["email","Email Marketing Manager","Email campaigns and follow-ups"],["seo","SEO Specialist","Website listings and local discovery"],["creative","Creative Director","Creative briefs and visual direction"],["analysis","Performance Analyst","Ticket sales and recommendations"],["guest","Guest Experience Manager","Guest communication drafts"]];
 return {events,drafts,guests:[{id:"g1",eventId:"e1",name:"Sample Guest A",email:"guest-a@example.invalid",party:3,status:"Registered",notes:""},{id:"g2",eventId:"e1",name:"Sample Guest B",email:"guest-b@example.invalid",party:4,status:"Needs follow-up",notes:"Confirm party details"},{id:"g3",eventId:"e2",name:"Sample Guest C",email:"guest-c@example.invalid",party:2,status:"Registered",notes:""}],agents:brands.flatMap(b=>profiles.map(([id,name,description])=>({id:b.id+"-"+id,brand:b.id,name,description,instructions:"Write clear, warm copy aligned with "+b.name+". Never publish or invent details; submit drafts for human approval.",enabled:true}))),activity:[{id:"a1",at:"2027-01-01T18:00:00Z",brand:"himaya",message:"Demo workspace initialized with sample events."}],integrationTasks:{}};
}
export function retireLegacyEmailDrafts(w:Workspace):Workspace{
 const old=w.drafts.filter(d=>d.channel==="Omnisend"&&["Pending approval","Approved","Revision requested"].includes(d.status));
 const ids=new Set(old.map(d=>d.id));
 const tasks=Object.fromEntries(Object.entries(w.integrationTasks).filter(([key])=>!key.toLowerCase().includes("omnisend")));
 if(!old.length&&Object.keys(tasks).length===Object.keys(w.integrationTasks).length)return w;
 const next:Workspace={...w,integrationTasks:tasks,drafts:w.drafts.map(d=>ids.has(d.id)?{...d,status:"Superseded",approvedVersion:undefined,approvedBy:undefined,approvedAt:undefined,feedback:"Email provider changed; generate a fresh Flodesk draft."}:d)};
 return old.reduce((workspace,d)=>entry(workspace,d.brand,"Retired legacy email draft: "+d.title+"; new Flodesk approval required."),next);
}
export function eventContent(e:EventInput){return [e.name,e.description,e.date+" · "+e.start+"–"+e.end+" ("+brandOf(e.brand).timezone+")",e.location,money(e.price)+" per ticket · "+e.capacity+" seats"].join("\n\n");}
export function validateEvent(e:EventInput){
 if(!brands.some(b=>b.id===e.brand)||!e.name.trim()||!e.location.trim()||!e.description.trim()||!/^\d{4}-\d{2}-\d{2}$/.test(e.date)||Number.isNaN(Date.parse(e.date))||!/^\d{2}:\d{2}$/.test(e.start)||!/^\d{2}:\d{2}$/.test(e.end)||e.end<=e.start||!Number.isFinite(e.price)||e.price<0||!Number.isInteger(e.capacity)||e.capacity<1)throw Error("Enter a name, description, location, valid date, same-day start/end times, non-negative price and positive whole-number capacity.");
}
function entry(w:Workspace,brand:BrandId,message:string):Workspace{return {...w,activity:[{id:uid(),at:now(),brand,message},...w.activity].slice(0,250)}}
export function saveEvent(w:Workspace,input:EventInput,id?:string):Workspace{
 validateEvent(input);const old=w.events.find(e=>e.id===id);
 if(id&&!old)throw Error("Event no longer exists.");
 if(old&&input.brand!==old.brand)throw Error("Cannot move an existing event between brands; duplicate it instead.");
 if(old&&input.capacity<old.sold)throw Error("Capacity cannot be below existing sample ticket sales.");
 const event:Experience={...input,id:old?.id??uid(),version:(old?.version??0)+1,sold:old?.sold??0,publishedVersion:old?.publishedVersion};
 return entry({...w,events:old?w.events.map(e=>e.id===id?event:e):[...w.events,event],drafts:w.drafts.map(d=>d.eventId===id&&d.status!=="Simulated published"?{...d,status:"Superseded",approvedVersion:undefined,approvedBy:undefined,approvedAt:undefined}:d)},event.brand,(old?"Updated ":"Created ")+event.name+"; approval required.");
}
export function removeEvent(w:Workspace,id:string):Workspace{
 const e=w.events.find(x=>x.id===id);if(!e)throw Error("Event not found.");
 if(e.publishedVersion||e.sold>0)throw Error("Published events or events with sales cannot be deleted. Cancellation needs a future approved workflow.");
 return entry({...w,events:w.events.filter(x=>x.id!==id),drafts:w.drafts.filter(x=>x.eventId!==id),guests:w.guests.filter(x=>x.eventId!==id)},e.brand,"Deleted draft event "+e.name);
}
export function generate(w:Workspace,eventId:string,selected:Channel[]):Workspace{
 const e=w.events.find(x=>x.id===eventId);if(!e)throw Error("Event not found.");
 const additions:Draft[]=[];
 for(const channel of new Set(selected)){
 if(channel!=="Luma"&&!channels.includes(channel))throw Error("Unknown channel.");
 if(channel==="Luma"&&e.publishedVersion===e.version)continue;
 if(w.drafts.some(d=>d.eventId===e.id&&d.eventVersion===e.version&&d.channel===channel&&!["Rejected","Superseded"].includes(d.status)))continue;
 const body=channel==="Luma"?eventContent(e):[channel==="Flodesk"?"Subject: Join us for "+e.name:e.name+" · "+brandOf(e.brand).name,e.description,dateLabel(e.date)+" at "+e.start+" · "+e.location,money(e.price)+" per ticket.","Reserve through the event listing. (Demo — registration URL added only by a future live integration.)"].join("\n\n");
 additions.push({id:uid(),eventId:e.id,eventVersion:e.version,brand:e.brand,channel,title:e.name+" · "+channel,content:body,scheduledAt:"",version:1,status:"Pending approval"});
 }
 if(!additions.length)throw Error("No new drafts needed for these channels. Review existing drafts.");
 return entry({...w,drafts:[...additions,...w.drafts]},e.brand,"Prepared "+additions.length+" simulated draft(s) for "+e.name);
}
export function revise(w:Workspace,id:string,content:string,scheduledAt:string):Workspace{
 const d=w.drafts.find(x=>x.id===id);if(!d||d.channel==="Omnisend"||["Simulated published","Superseded"].includes(d.status))throw Error("This draft is read-only.");
 if(!content.trim()||Boolean(scheduledAt)&&Number.isNaN(Date.parse(scheduledAt)))throw Error("Enter content and a valid schedule.");
 if(d.channel==="Luma"&&content!==d.content)throw Error("Edit event details in Events, then generate a new Luma draft.");
 const next:Draft={...d,content,scheduledAt,version:d.version+1,status:"Pending approval",approvedVersion:undefined,approvedBy:undefined,approvedAt:undefined,feedback:undefined};
 return entry({...w,drafts:w.drafts.map(x=>x.id===id?next:x)},d.brand,"Revised "+d.title+"; previous approval revoked.");
}
export function canReview(role:Role,channel:Channel){return channel!=="Omnisend"&&(role==="Owner"||(role==="Marketing reviewer"&&channel!=="Luma"));}
export function review(w:Workspace,id:string,role:Role,decision:"Approved"|"Revision requested"|"Rejected",feedback="",expectedVersion?:number):Workspace{
 const d=w.drafts.find(x=>x.id===id);const e=w.events.find(x=>x.id===d?.eventId);
 if(!d||!e||d.eventVersion!==e.version||!["Pending approval","Approved"].includes(d.status)||d.version!==expectedVersion)throw Error("Draft changed or is no longer reviewable.");
 if(!canReview(role,d.channel))throw Error("This simulated role cannot review this channel.");
 if(decision==="Revision requested"&&!feedback.trim())throw Error("Provide revision instructions.");
 const next:Draft={...d,status:decision,feedback,approvedVersion:decision==="Approved"?d.version:undefined,approvedBy:decision==="Approved"?role:undefined,approvedAt:decision==="Approved"?now():undefined};
 return entry({...w,drafts:w.drafts.map(x=>x.id===id?next:x)},d.brand,role+": "+decision+" — "+d.title);
}
export function publish(w:Workspace,id:string,expectedVersion:number,at=now()):Workspace{
 const d=w.drafts.find(x=>x.id===id);const e=w.events.find(x=>x.id===d?.eventId);
 if(!d||!e||d.status!=="Approved"||d.version!==expectedVersion||d.approvedVersion!==d.version||!d.approvedBy||!canReview(d.approvedBy,d.channel)||d.eventVersion!==e.version)throw Error("Execution blocked: current human approval is required.");
 if(d.scheduledAt&&Date.parse(d.scheduledAt)>Date.parse(at))throw Error("Scheduled time has not arrived.");
 if(d.channel==="Flodesk")throw Error("Flodesk is draft-only. No email execution is enabled.");
 if(d.channel!=="Luma"&&e.publishedVersion!==e.version)throw Error("Simulate approved Luma publication for the current event version first.");
 return entry({...w,drafts:w.drafts.map(x=>x.id===id?{...x,status:"Simulated published",publishedAt:at}:x),events:w.events.map(x=>x.id===e.id&&d.channel==="Luma"?{...x,publishedVersion:x.version}:x)},d.brand,"Simulated "+d.channel+" execution: "+d.title+" (no network request)");
}
export function eventStatus(e:Experience,w:Workspace){return e.publishedVersion===e.version?"Simulated live":w.drafts.some(d=>d.eventId===e.id&&d.eventVersion===e.version&&d.channel==="Luma"&&d.status==="Approved")?"Approved":w.drafts.some(d=>d.eventId===e.id&&d.eventVersion===e.version&&d.channel==="Luma"&&d.status==="Pending approval")?"Pending approval":"Draft";}
export function saveGuest(w:Workspace,g:Guest):Workspace{
 const e=w.events.find(x=>x.id===g.eventId);if(!e||!g.name.trim()||!/^\S+@\S+\.\S+$/.test(g.email)||!Number.isInteger(g.party)||g.party<1)throw Error("Enter a guest name, valid email and positive whole party size.");
 const used=w.guests.filter(x=>x.eventId===e.id&&x.id!==g.id).reduce((s,x)=>s+x.party,0);
 if(used+g.party>e.capacity)throw Error("Party would exceed event capacity.");
 return entry({...w,guests:[...w.guests.filter(x=>x.id!==g.id),g]},e.brand,"Updated sample guest record for "+e.name);
}
