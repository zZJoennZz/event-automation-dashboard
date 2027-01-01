export type Role="owner"|"reviewer"|"member"|"agent";
export type Brand={slug:string;name:string;location:string;timezone:string;role:Role};
export type Me={username:string;brands:Brand[]};
export type EventData={name:string;date:string;start:string;end:string;location:string;price:string;capacity:number;description:string};
export type EventRecord=EventData&{id:string;brand:string;version:number;published_version:number|null;created_at:string;updated_at:string};
export type Approval={id:number;version:number;event_version:number;payload_hash:string;reviewer_username:string;reviewer_role:Role;approved_at:string};
export type Draft={id:string;event:string;event_name:string;brand:string;event_version:number;channel:string;title:string;generation_source:string;email_subject:string;content:string;scheduled_at:string|null;version:number;status:"pending"|"approved"|"revision"|"rejected"|"executed"|"superseded";feedback:string;approval:Approval|null};
export type Audit={id:number;actor_username:string;action:string;object_id:string;created_at:string;details:Record<string,unknown>};
export class ApiError extends Error{constructor(public status:number,message:string){super(message);}}
export async function api<T>(path:string,method="GET",body?:unknown,csrf?:string):Promise<T>{
 const resp=await fetch("/api/"+path.replace(/^\/+|\/+$/g,""),{method,cache:"no-store",credentials:"same-origin",
 headers:{"Accept":"application/json",...(body!==undefined?{"Content-Type":"application/json"}:{}),...(csrf?{"X-CSRFToken":csrf}:{})},
 body:body===undefined?undefined:JSON.stringify(body)});
 const data=resp.status===204?null:await resp.json().catch(()=>null);
 if(!resp.ok)throw new ApiError(resp.status,data?.detail?String(data.detail):data?Object.entries(data).map(([key,val])=>key+": "+JSON.stringify(val)).join("; "):"Request failed.");
 return data as T;
}
type List<T>={count:number;next:string|null;results:T[]};
export async function all<T>(path:string):Promise<T[]>{
 // Backend uses page-number pagination. Never follow absolute URLs returned by Django.
 let page=1;const list:T[]=[];
 while(page<=200){const result=await api<List<T>>(path+"?page="+page);list.push(...result.results);if(!result.next)return list;page++;}
 throw new Error("Too many records for this view. Add pagination before continuing.");
}
