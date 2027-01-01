import {NextRequest,NextResponse} from "next/server";
export const dynamic="force-dynamic";
export const runtime="nodejs";
type Context={params:Promise<{path:string[]}>};
async function relay(req:NextRequest,ctx:Context){
  const {path}=await ctx.params;
  if(!path.length||path.some(p=>!/^[-a-zA-Z0-9_]+$/.test(p)))return NextResponse.json({detail:"Invalid API path."},{status:400});
  let upstream:URL;
  try{
    const base=new URL(process.env.BACKEND_URL||"http://127.0.0.1:8000");
    if(!["http:","https:"].includes(base.protocol)||base.username||base.password||base.pathname!=="/"||base.search||base.hash)throw Error();
    upstream=new URL("/api/"+path.join("/")+"/"+req.nextUrl.search,base);
  }catch{return NextResponse.json({detail:"Backend configuration is invalid."},{status:503});}
  const headers=new Headers({accept:"application/json"});
  for(const key of ["cookie","x-csrftoken","origin","referer","content-type"]){
    const value=req.headers.get(key);
    if(value)headers.set(key,value);
  }
  // Set by the deployment operator ONLY behind an HTTPS ingress with a private Django backend.
  if(process.env.BACKEND_PROXY_HTTPS==="true")headers.set("x-forwarded-proto","https");
  try{
    let body:string|undefined;
    if(req.method!=="GET"){
      if(Number(req.headers.get("content-length")||0)>262144)return NextResponse.json({detail:"Request too large."},{status:413});
      body=await req.text();
      if(new TextEncoder().encode(body).byteLength>262144)return NextResponse.json({detail:"Request too large."},{status:413});
    }
    const result=await fetch(upstream,{method:req.method,headers,body,redirect:"manual",cache:"no-store",signal:AbortSignal.timeout(path.length===3&&path[0]==="events"&&["email-ai","prepare"].includes(path[2])?150000:25000)});
    // Never forward redirects to private addresses.
    if(result.status>=300&&result.status<400)return NextResponse.json({detail:"Backend redirect. Check HTTPS and host configuration."},{status:502});
    const output=new Headers({"Cache-Control":"no-store","Content-Type":result.headers.get("content-type")||"application/json"});
    for(const cookie of result.headers.getSetCookie())output.append("Set-Cookie",cookie);
    const retry=result.headers.get("retry-after");if(retry)output.set("Retry-After",retry);
    // Avoid leaking Django HTML error/debug pages to the browser.
    const isJson=(result.headers.get("content-type")||"").includes("application/json");
    if(result.status===204)return new NextResponse(null,{status:204,headers:output});
    if(!isJson){output.set("Content-Type","application/json");return new NextResponse(JSON.stringify({detail:result.status===403?"Request rejected (authentication or CSRF).":"Backend request failed."}),{status:result.status,headers:output});}
    return new NextResponse(await result.text(),{status:result.status,headers:output});
  }catch{return NextResponse.json({detail:"Backend unavailable. Start Django and PostgreSQL, then retry."},{status:503});}
}
export const GET=relay;
export const POST=relay;
export const PUT=relay;
