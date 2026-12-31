"use client";
import {useEffect,useState} from "react";
import {Facebook,Instagram,Plug,RefreshCw} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Card} from "@/components/ui/card";
import {api,type Brand} from "@/lib/backend";

type Configuration={configured:boolean;instagram_configured:boolean;instagram_requested:boolean;credential_prefix:string|null;version:string;mode:"read_only"};
type Verification={verified:boolean;facebook:{id:string;name:string};instagram:{id:string;username:string}|null;message:string};
export function MetaConnectionCard({brand,csrf}:{brand:Brand;csrf:string}){
 const [info,setInfo]=useState<Configuration|null>(null),[verification,setVerification]=useState<Verification|null>(null),[checking,setChecking]=useState(false),[error,setError]=useState("");
 const path="brands/"+brand.slug+"/meta/";
 useEffect(()=>{let active=true;api<Configuration>(path).then(value=>{if(active)setInfo(value)}).catch(e=>{if(active)setError(e instanceof Error?e.message:"Unable to load configuration.")});return()=>{active=false}},[path]);
 async function check(){setChecking(true);setVerification(null);setError("");try{setVerification(await api<Verification>(path+"check/","POST",{},csrf))}catch(e){setError(e instanceof Error?e.message:"Unable to verify Meta.")}finally{setChecking(false)}}
 return <Card className="space-y-4 p-5">
  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="flex items-center gap-2 font-semibold"><Plug size={18}/> Meta connection</h3><span className="rounded-full bg-muted px-3 py-1 text-xs font-semibold">{verification?.verified?"Identity verified this session":info?.configured?"Configured · unverified":info?"Not configured":"Loading configuration"}</span></div>
  <p className="subtle">Read-only account identity check for {brand.name}. Access tokens stay on the Django server. No posts or media are sent.</p>
  <div className="grid gap-3 sm:grid-cols-2">
   <div className="rounded-lg border p-3"><h4 className="flex items-center gap-2 text-sm font-semibold"><Facebook size={17}/> Facebook Page</h4><p className="mt-1 break-words text-sm">{verification?.facebook.name||(info?.configured?"Configured · not verified":"Not configured")}</p>{verification&&<p className="subtle break-all">Page ID: {verification.facebook.id}</p>}</div>
   <div className="rounded-lg border p-3"><h4 className="flex items-center gap-2 text-sm font-semibold"><Instagram size={17}/> Instagram professional</h4><p className="mt-1 break-words text-sm">{verification?.instagram?"@"+verification.instagram.username:info?.instagram_configured?"Configured · not verified":info?.instagram_requested?"Incomplete configuration":"Not configured (optional)"}</p>{verification?.instagram&&<p className="subtle break-all">Account ID: {verification.instagram.id}</p>}</div>
  </div>
  {info&&(!info.configured||!info.instagram_configured)&&<div className="space-y-1 text-sm"><p>Set the appropriate variables in the private root <code>.env</code>, then restart Django.</p><ul className="list-inside list-disc break-all">{!info.configured&&<><li><code>{info.credential_prefix}_PAGE_ID</code></li><li><code>{info.credential_prefix}_PAGE_ACCESS_TOKEN</code></li></>}{!info.instagram_configured&&<><li><code>{info.credential_prefix}_INSTAGRAM_ACCOUNT_ID</code> (optional)</li><li><code>{info.credential_prefix}_USER_ACCESS_TOKEN</code> (required with Instagram)</li></>}</ul></div>}
  {brand.role==="owner"?<Button variant="outline" disabled={checking||!info?.configured||(info.instagram_requested&&!info.instagram_configured)} onClick={()=>void check()}><RefreshCw size={15}/>{checking?"Testing…":"Test Meta connection"}</Button>:<p className="subtle">A brand owner can test this connection.</p>}
  {verification&&<p role="status" className="text-sm text-emerald-800">{verification.message}</p>}{error&&<p role="alert" className="text-sm text-red-800">{error}</p>}
  <p className="subtle">Graph API {info?.version||"·"} · <a href="https://developers.facebook.com/tools/explorer/" target="_blank" rel="noreferrer" className="underline">Graph API Explorer</a></p>
 </Card>
}
