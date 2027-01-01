"use client";
import {useEffect,useRef,type ReactNode} from "react";
import {CalendarDays,Facebook,Instagram,Mail,MapPin,ShoppingBag,Ticket,Search,X,Inbox,LoaderCircle,type LucideIcon} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Card} from "@/components/ui/card";
import {statusNames} from "@/lib/workspace";
import type {Draft} from "@/lib/backend";

export const channelIcons:Record<string,LucideIcon>={Luma:Ticket,Instagram,Facebook,Flodesk:Mail,Shopify:ShoppingBag,"Google Business Profile":MapPin};
export function ChannelIcon({channel,size=18}:{channel:string;size?:number}){const Icon=channelIcons[channel]||CalendarDays;return <span className="channel-icon"><Icon size={size} aria-hidden="true"/></span>}
export function Status({draft}:{draft:Draft}){
 const color=draft.status==="approved"||draft.status==="executed"?"status-good":draft.status==="pending"||draft.status==="revision"?"status-wait":"status-neutral";
 return <span className={"status-pill "+color}><span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true"/>{statusNames[draft.status]}</span>
}
export function SearchField({value,onChange,placeholder}:{value:string;onChange:(value:string)=>void;placeholder:string}){
 return <div className="relative min-w-0 flex-1"><Search className="pointer-events-none absolute left-3 top-3 text-muted-foreground" size={16}/><Input className="pl-9 pr-9" type="search" aria-label={placeholder} placeholder={placeholder} value={value} onChange={e=>onChange(e.target.value)}/></div>
}
export function Empty({title,description,action}:{title:string;description:string;action?:ReactNode}){
 return <Card className="flex min-h-48 flex-col items-center justify-center gap-2 p-8 text-center shadow-none"><span className="rounded-2xl bg-muted p-3 text-primary"><Inbox size={24}/></span><h3 className="font-semibold">{title}</h3><p className="max-w-sm text-sm text-muted-foreground">{description}</p>{action&&<div className="mt-2">{action}</div>}</Card>
}
export function Loading(){return <div role="status" className="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="animate-spin" size={18}/> Loading workspace…</div>}
export function Dialog({title,busy,onClose,children}:{title:string;busy:boolean;onClose:()=>void;children:ReactNode}){
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const dialog=ref.current;if(!dialog)return;dialog.showModal();return()=>{if(dialog.open)dialog.close()}},[]);
 return <dialog ref={ref} aria-label={title} onCancel={e=>{e.preventDefault();if(!busy)onClose()}} className="studio-dialog"><div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b bg-white px-5 py-3"><h2 className="font-semibold">{title}</h2><Button type="button" size="icon" variant="ghost" aria-label="Close dialog" disabled={busy} onClick={onClose}><X size={19}/></Button></div><div className="p-4 sm:p-6">{children}</div></dialog>
}
