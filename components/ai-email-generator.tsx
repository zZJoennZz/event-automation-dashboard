"use client";
import {useEffect,useState} from "react";
import {Sparkles,FileText} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Card} from "@/components/ui/card";
import {api,type Brand,type EventRecord} from "@/lib/backend";
export type AIConfig={chatgpt_enabled:boolean;connected:boolean;account:string|null;api_configured:boolean;api_model:string};
export type Preferences={prompt:string;negative_prompt:string};
export type DraftSettings={version:number;default_provider:"chatgpt"|"template";model:string;brand_voice:string;audience:string;language:string;length:"short"|"standard"|"detailed";additional_prompt:string;negative_prompt:string;channel_prompts:Record<string,Preferences>};
export const marketingChannels=["Flodesk","Facebook","Instagram","Shopify","Google Business Profile"];
export function MarketingGenerator({brand,events,busy,mutate,channels,title}:{brand:Brand;events:EventRecord[];busy:boolean;mutate:(path:string,method:string,payload:unknown)=>Promise<void>;channels:string[];title:string}){
 const [id,setId]=useState(""),[chosen,setChosen]=useState(channels),[settings,setSettings]=useState<DraftSettings|null>(null),[info,setInfo]=useState<AIConfig|null>(null),[error,setError]=useState("");
 const event=events.find(e=>e.id===id),owner=brand.role==="owner";
 useEffect(()=>{let active=true;Promise.all([api<DraftSettings>("brands/"+brand.slug+"/drafting-settings/"),api<AIConfig>("brands/"+brand.slug+"/ai/")]).then(([s,i])=>{if(active){setSettings(s);setInfo(i)}}).catch(e=>{if(active)setError(e instanceof Error?e.message:"Could not load settings.")});return()=>{active=false}},[brand.slug]);
 const mode=settings?.default_provider||"chatgpt";
 const disabled=busy||!event||!chosen.length;
 async function generate(override:"default"|"template"|"api"){if(!event)return;if(override==="api"&&!confirm("Generate using the separately billed OpenAI API?"))return;await mutate("events/"+event.id+"/prepare/","POST",{expected_event_version:event.version,channels:chosen,mode:override})}
 return <Card className="space-y-4 border-0 p-0 shadow-none">
  <div><h3 className="flex items-center gap-2 font-semibold"><Sparkles size={18}/> {title}</h3><p className="subtle">Default: {mode==="chatgpt"?"ChatGPT subscription":"Template"} · Uses saved AI Settings. No platform connection or publication required.</p></div>
  {mode==="chatgpt"&&<p className="text-sm rounded-lg border p-3">{owner?(info?.connected?"Your ChatGPT authorization is connected.": "Connect your personal account in AI Settings before using ChatGPT."):"Only a brand owner can use their personal ChatGPT grant. You can explicitly generate templates."}</p>}
  <label className="field">Experience<select value={id} disabled={busy} onChange={e=>setId(e.target.value)}><option value="">Select an event</option>{events.map(e=><option key={e.id} value={e.id}>{e.name} · {e.date}</option>)}</select></label>
  {channels.length>1&&<div className="flex flex-wrap gap-3">{channels.map(c=><label key={c} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={chosen.includes(c)} disabled={busy} onChange={e=>setChosen(prev=>e.target.checked?[...prev,c]:prev.filter(x=>x!==c))}/>{c}</label>)}</div>}
  {error&&<p role="alert" className="text-sm text-red-800">{error}</p>}
  <div className="flex flex-wrap gap-2"><Button disabled={disabled||!settings} onClick={()=>void generate("default")}><Sparkles size={16}/>{busy?"Working…":"Generate drafts"}</Button><Button disabled={disabled} variant="outline" onClick={()=>void generate("template")}><FileText size={15}/> Templates only</Button>{owner&&info?.api_configured&&<Button disabled={disabled} variant="outline" onClick={()=>void generate("api")}>Paid API instead</Button>}</div>
  <p className="subtle">Drafts are saved for approval. Failures never silently switch providers. Existing active drafts are not overwritten.</p>
 </Card>
}
