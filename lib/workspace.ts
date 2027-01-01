import type {Draft,EventRecord} from "./backend";

export type DraftFilter = "all" | Draft["status"];
export const statusNames:Record<Draft["status"],string> = {
  pending:"Pending approval", approved:"Approved", revision:"Needs revision",
  rejected:"Rejected", executed:"Simulated published", superseded:"Superseded",
};
const order:Record<Draft["status"],number>={pending:0,revision:1,approved:2,executed:3,rejected:4,superseded:5};

export function filterDrafts(drafts:Draft[],query:string,status:DraftFilter,channel="all",event="all"){
  const search=query.trim().toLowerCase();
  return drafts.filter(d=>(status==="all"||d.status===status)
    &&(channel==="all"||channel===d.channel)&&(event==="all"||event===d.event)
    &&(!search||[d.title,d.event_name,d.email_subject,d.channel].join(" ").toLowerCase().includes(search)))
    .sort((a,b)=>order[a.status]-order[b.status]||a.event_name.localeCompare(b.event_name)||a.channel.localeCompare(b.channel));
}
export function filterEvents(events:EventRecord[],query:string,status:"all"|"draft"|"published"){
  const search=query.trim().toLowerCase();
  return events.filter(e=>(status==="all"||(status==="published")===(e.published_version===e.version))
    &&(!search||[e.name,e.location,e.description].join(" ").toLowerCase().includes(search)))
    .sort((a,b)=>(a.date+a.start).localeCompare(b.date+b.start)||a.name.localeCompare(b.name));
}
export function brandToday(timezone:string,now=new Date()){
  // Date-only strings compare lexically; use the brand's calendar day, not the browser's.
  const parts=new Intl.DateTimeFormat("en-CA",{timeZone:timezone,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(now);
  const get=(key:string)=>parts.find(p=>p.type===key)?.value;
  return [get("year"),get("month"),get("day")].join("-");
}
export function summarize(events:EventRecord[],drafts:Draft[],today:string){
  const versions=new Map(events.map(e=>[e.id,e.version]));
  const current=drafts.filter(d=>versions.get(d.event)===d.event_version);
  return {upcoming:events.filter(e=>e.date>=today).length,pending:current.filter(d=>d.status==="pending").length,
    revision:current.filter(d=>d.status==="revision").length,approved:current.filter(d=>d.status==="approved").length};
}
