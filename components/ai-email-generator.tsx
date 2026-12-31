"use client";
import {useCallback,useEffect,useState} from "react";
import {Mail,Sparkles,RefreshCw,ShieldCheck} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Card} from "@/components/ui/card";
import {api,type Brand,type EventRecord} from "@/lib/backend";
type Config={chatgpt_enabled:boolean;connected:boolean;account:string|null;api_configured:boolean;api_model:string};
type Model={slug:string;name:string};
type Provider="template"|"chatgpt"|"api";
export function AIEmailGenerator({brand,username,csrf,events,busy,mutate}:{brand:Brand;username:string;csrf:string;events:EventRecord[];busy:boolean;mutate:(path:string,method:string,payload:unknown)=>Promise<void>}){
 const [info,setInfo]=useState<Config|null>(null),[provider,setProvider]=useState<Provider>("template"),[models,setModels]=useState<Model[]>([]),[model,setModel]=useState(""),[id,setId]=useState(""),[checking,setChecking]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const path="brands/"+brand.slug+"/ai/";
 const owner=brand.role==="owner";const event=events.find(e=>e.id===id);
 const refresh=useCallback(async()=>{setError("");try{const value=await api<Config>(path);setInfo(value);if(!value.connected){setModels([]);setModel("");setProvider(p=>p==="chatgpt"?"template":p)}}catch(e){setError(e instanceof Error?e.message:"Unable to load AI configuration.")}},[path]);
 useEffect(()=>{void refresh()},[refresh]);
 async function loadModels(){setChecking(true);setError("");setModels([]);setModel("");try{const r=await api<{models:Model[]}>(path+"models/","POST",{},csrf);setModels(r.models);setModel(r.models[0]?.slug||"")}catch(e){setError(e instanceof Error?e.message:"Unable to load models.")}finally{setChecking(false)}}
 async function disconnect(){if(!confirm("Disconnect your ChatGPT authorization for this brand?"))return;setChecking(true);setError("");try{const r=await api<{message:string}>(path+"disconnect/","POST",{},csrf);setNotice(r.message);setProvider("template");await refresh()}catch(e){setError(e instanceof Error?e.message:"Disconnect failed.")}finally{setChecking(false)}}
 async function generate(){if(!event)return;
  if(provider==="template"){await mutate("events/"+event.id+"/generate/","POST",{expected_event_version:event.version,channels:["Flodesk"]});return}
  const selected=provider==="chatgpt"?model:info?.api_model;
  if(!selected)return;
  if(provider==="api"&&!confirm("Generate using the separately billed OpenAI API?"))return;
  await mutate("events/"+event.id+"/email-ai/","POST",{expected_event_version:event.version,provider,model:selected})
 }
 const disabled=busy||checking||!event||(provider==="chatgpt"&&(!info?.connected||!model))||(provider==="api"&&!info?.api_configured);
 return <Card className="space-y-4 p-5">
  <div className="flex items-center justify-between gap-2"><h3 className="flex items-center gap-2 font-semibold"><Sparkles size={18}/> Email composer</h3><Button size="sm" variant="ghost" disabled={checking||busy} onClick={()=>void refresh()}><RefreshCw size={14}/> Refresh connection</Button></div>
  {owner&&<div className="rounded-lg border p-3 space-y-2"><p className="text-sm font-semibold">ChatGPT subscription · {info?.connected?"Connected":info?.chatgpt_enabled?"Not connected":"Local pilot disabled"}</p>{info?.connected?<><p className="subtle break-all">{info.account||"Authorized account"} · your brand-scoped grant</p><Button size="sm" variant="outline" disabled={checking||busy} onClick={()=>void disconnect()}>Disconnect</Button></>:<><p className="subtle">Enable local mode and authorize once from the project terminal. The command opens the official Continue with ChatGPT flow; no API key is pasted into this dashboard.</p><code className="block break-all rounded bg-muted p-2 text-xs">python backend/manage.py connect_chatgpt {username} {brand.slug}</code><p className="subtle">Use the project virtual environment and refresh this card after signing in. See the setup guide.</p></>}<a href="https://chatgpt.com/" target="_blank" rel="noreferrer" className="text-xs underline">Manage plan usage and app access in ChatGPT Settings</a></div>}
  <label className="field">Composer provider<select value={provider} onChange={e=>{setProvider(e.target.value as Provider);setError("");if(e.target.value==="chatgpt")void loadModels()}} disabled={busy||checking}>
     <option value="template">Template — no AI usage</option>
     {owner&&<option value="chatgpt" disabled={!info?.connected}>ChatGPT subscription — uses your allowance</option>}
     {owner&&<option value="api" disabled={!info?.api_configured}>OpenAI API — separately billed</option>}
  </select></label>
  {provider==="chatgpt"&&<><label className="field">ChatGPT model<select disabled={checking||busy} value={model} onChange={e=>setModel(e.target.value)}><option value="">Select an available model</option>{models.map(m=><option key={m.slug} value={m.slug}>{m.name}</option>)}</select></label><Button size="sm" variant="outline" disabled={checking||busy} onClick={()=>void loadModels()}>Refresh model list</Button></>}
  {provider==="api"&&<p className="text-sm">Configured API model: {info?.api_model} · separate API usage charges apply.</p>}
  <label className="field">Experience<select value={id} disabled={busy} onChange={e=>setId(e.target.value)}><option value="">Select an event</option>{events.map(e=><option key={e.id} value={e.id}>{e.name} · {e.date}</option>)}</select></label>
  {error&&<p role="alert" className="text-sm text-red-800">{error}</p>}{notice&&<p role="status" className="text-sm">{notice}</p>}
  <Button disabled={disabled} onClick={()=>void generate()}><Mail size={16}/>{busy?"Working…":"Generate email draft"}</Button>
  <p className="subtle"><ShieldCheck size={14} className="inline mr-1"/>Subject and body are saved for review only. AI failures never switch automatically to a billed provider. No email is sent.</p>
 </Card>
}
