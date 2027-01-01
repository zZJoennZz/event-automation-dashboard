"""Official Sign in with ChatGPT local flow and draft-only Responses client."""
import base64
import hashlib
import json
import os
import re
import secrets
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
import jwt
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from studio.models import ChatGPTConnection, Membership

ISSUER = "https://auth.openai.com"
AUTH = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
JWKS = ISSUER + "/.well-known/jwks.json"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED_SCOPES = {"offline_access", "resource.invoke", "chatgpt.tokens.use.direct"}

class AIError(Exception):
    def __init__(self, code, detail):
        self.code = code
        super().__init__(detail)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def enabled():
    return settings.DEBUG and os.environ.get("STUDIO_CHATGPT_ENABLED","").lower() == "true"

def host_id():
    value = os.environ.get("STUDIO_CHATGPT_HOST_ID","")
    try:
        if not value.startswith("urn:uuid:") or uuid.UUID(value[9:]).version != 4:
            raise ValueError()
    except (ValueError, AttributeError):
        raise AIError("not_configured","Set a stable STUDIO_CHATGPT_HOST_ID (urn:uuid: followed by a UUIDv4).") from None
    return value

def cipher():
    try:
        return Fernet(os.environ.get("STUDIO_AI_CREDENTIAL_KEY","").encode())
    except (ValueError, TypeError):
        raise AIError("not_configured","Set STUDIO_AI_CREDENTIAL_KEY to a private Fernet key.") from None

def encrypt(data):
    return cipher().encrypt(json.dumps(data).encode()).decode()

def decrypt(value):
    try:
        return json.loads(cipher().decrypt(value.encode()))
    except (InvalidToken, ValueError, TypeError):
        raise AIError("credentials_invalid","Saved authorization cannot be read. Reconnect ChatGPT.") from None

def ensure_enabled():
    if not enabled():
        raise AIError("not_configured","ChatGPT plan mode is disabled. Enable it only for eligible local development.")
    host_id()
    cipher()

def _request(req, timeout=8):
    try:
        return build_opener(NoRedirect()).open(req, timeout=timeout)
    except HTTPError as exc:
        status=exc.code
        exc.close()
        if status in (401,403):
            raise AIError("unauthorized","AI authorization is unavailable or expired. Reconnect or check provider access.") from None
        if status==429:
            raise AIError("rate_limited","AI usage limit reached. Try later or explicitly choose template mode.") from None
        if status==400:
            raise AIError("request_rejected","The AI provider rejected the request. Check authorization and model availability.") from None
        raise AIError("provider_error","The AI provider could not complete the request.") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise AIError("unavailable","Unable to reach the AI provider.") from None

def _json(req):
    try:
        with _request(req) as response:
            raw=response.read(1048577)
        if len(raw)>1048576:
            raise ValueError()
        value=json.loads(raw)
        if not isinstance(value,dict):
            raise ValueError()
        return value
    except (ValueError, UnicodeError, OSError):
        raise AIError("invalid_response","The AI provider returned an invalid response.") from None

def _post_form(url, data):
    return _json(Request(url, data=urlencode(data).encode(), headers={"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"}, method="POST"))

def authorization_attempt(redirect, previous=None):
    ensure_enabled()
    parsed=urlsplit(redirect)
    if parsed.scheme!="http" or parsed.hostname!="127.0.0.1" or parsed.path!="/auth/callback" or parsed.query or parsed.fragment:
        raise AIError("invalid_callback","Only the local loopback callback is supported.")
    state,nonce,verifier=(secrets.token_urlsafe(48) for _ in range(3))
    params={"client_id":previous.client_id if previous else "dynamic_agent_client",
            "ext_agent_host_id":host_id(),"response_type":"code","redirect_uri":redirect,
            "scope":SCOPES,"resource":RESOURCE,"state":state,"nonce":nonce,
            "code_challenge_method":"S256","code_challenge":base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")}
    if not previous:
        params["agent_name_hint"]="Experience Studio"
    elif previous.email:
        params["login_hint"]=previous.email
    return {"state":state,"nonce":nonce,"verifier":verifier,"redirect":redirect,
            "client_id":previous.client_id if previous else None,"url":AUTH+"?"+urlencode(params)}

def verify_identity(id_token, client_id, nonce):
    try:
        header=jwt.get_unverified_header(id_token)
        if header.get("alg")!="RS256" or not isinstance(header.get("kid"),str) or not header["kid"]:
            raise ValueError()
        keys=_json(Request(JWKS,headers={"Accept":"application/json"})).get("keys",[])
        matching=[k for k in keys if isinstance(k,dict) and k.get("kid")==header["kid"] and k.get("kty")=="RSA"]
        if len(matching)!=1:
            raise ValueError()
        claims=jwt.decode(id_token,jwt.PyJWK.from_dict(matching[0],algorithm="RS256").key,
                          algorithms=["RS256"],issuer=ISSUER,audience=client_id,
                          options={"require":["iss","aud","sub","exp","iat","nonce"]},leeway=5)
        if not isinstance(claims["nonce"],str) or not secrets.compare_digest(claims["nonce"],nonce):
            raise ValueError()
        if not isinstance(claims["sub"],str) or not 0<len(claims["sub"])<=255:
            raise ValueError()
        if ("azp" in claims or isinstance(claims["aud"],list) and len(claims["aud"])>1) and claims.get("azp")!=client_id:
            raise ValueError()
        return claims
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise AIError("invalid_identity","ChatGPT identity validation failed. Start a fresh sign-in.") from None

def token_record(reply, old=None):
    scopes=reply.get("scope","" if not old else old["scope"])
    access=reply.get("access_token")
    refresh=reply.get("refresh_token")
    expiry=reply.get("expires_in")
    if (not isinstance(scopes,str) or not REQUIRED_SCOPES.issubset(scopes.split()) or
        str(reply.get("token_type","")).lower()!="bearer" or not isinstance(access,str) or not access or
        not isinstance(refresh,str) or not refresh or type(expiry)!=int or not 0<expiry<=86400):
        raise AIError("consent_required","ChatGPT plan permission or renewable token was not granted. Reconnect.")
    return {"access_token":access,"refresh_token":refresh,"scope":scopes,"expires_at":time.time()+expiry,
            "id_token":reply.get("id_token") or (old or {}).get("id_token","")}

def exchange(attempt, query, previous=None):
    if not secrets.compare_digest(query.get("state",""),attempt["state"]):
        raise AIError("invalid_state","The sign-in state did not match.")
    if query.get("error"):
        raise AIError("consent_required","ChatGPT authorization was declined or failed.")
    client_id=query.get("client_id") or attempt["client_id"]
    if not isinstance(client_id,str) or not re.fullmatch(r"oaiapp_[A-Za-z0-9_-]{1,180}",client_id):
        raise AIError("invalid_client","ChatGPT did not issue a valid client registration.")
    if attempt["client_id"] and client_id!=attempt["client_id"]:
        raise AIError("invalid_client","The issued client did not match the selected account.")
    if not query.get("code"):
        raise AIError("invalid_callback","The callback did not contain an authorization code.")
    reply=_post_form(TOKEN,{"grant_type":"authorization_code","client_id":client_id,"code":query["code"],
        "code_verifier":attempt["verifier"],"redirect_uri":attempt["redirect"],"resource":RESOURCE})
    data=token_record(reply)
    identity=verify_identity(data["id_token"],client_id,attempt["nonce"])
    if previous and identity["sub"]!=previous.subject:
        raise AIError("invalid_identity","The account did not match the selected registration.")
    return client_id,identity,data

@transaction.atomic
def save_connection(member, client_id, identity, data):
    current=Membership.objects.select_for_update().filter(pk=member.pk,generation=member.generation,role="owner").first()
    if not current:
        raise AIError("unauthorized","Owner access changed during sign-in.")
    existing=ChatGPTConnection.objects.filter(membership=current,client_id=client_id).first()
    if existing and existing.subject!=identity["sub"]:
        raise AIError("invalid_identity","This registration belongs to another identity.")
    ChatGPTConnection.objects.filter(membership=current,active=True).update(active=False)
    email=identity.get("email","")
    return ChatGPTConnection.objects.update_or_create(membership=current,client_id=client_id,defaults={
        "membership_generation":current.generation,"subject":identity["sub"],
        "email":email[:254] if isinstance(email,str) else "","host_id":host_id(),
        "encrypted_credentials":encrypt(data),"active":True})[0]

def active_connection(member):
    return ChatGPTConnection.objects.filter(membership=member,membership_generation=member.generation,active=True).exclude(encrypted_credentials="").first()

@transaction.atomic
def access_token(member):
    ensure_enabled()
    current=Membership.objects.select_for_update().filter(pk=member.pk,generation=member.generation,role="owner").first()
    connection=ChatGPTConnection.objects.select_for_update().filter(membership=current, membership_generation=member.generation,active=True).first() if current else None
    if not connection or not connection.encrypted_credentials or connection.host_id!=host_id():
        raise AIError("not_connected","Connect your own ChatGPT account for this brand first.")
    data=decrypt(connection.encrypted_credentials)
    if data["expires_at"]<=time.time()+60:
        reply=_post_form(TOKEN,{"grant_type":"refresh_token","client_id":connection.client_id,
            "refresh_token":data["refresh_token"],"resource":RESOURCE})
        data=token_record(reply,data)
        connection.encrypted_credentials=encrypt(data)
        connection.save(update_fields=["encrypted_credentials","updated_at"])
    return data["access_token"],connection.pk

@transaction.atomic
def disconnect(member):
    current=Membership.objects.select_for_update().filter(pk=member.pk,generation=member.generation,role="owner").first()
    connection=ChatGPTConnection.objects.select_for_update().filter(membership=current,active=True).first() if current else None
    if not connection:
        return True
    revoked=False
    try:
        if connection.encrypted_credentials:
            data=decrypt(connection.encrypted_credentials)
            url=_json(Request(DISCOVERY)).get("revocation_endpoint","")
            parts=urlsplit(url)
            if parts.scheme!="https" or parts.netloc!="auth.openai.com" or parts.query or parts.fragment:
                raise AIError("invalid_response","Invalid revocation endpoint.")
            req=Request(url,data=urlencode({"token":data["refresh_token"],"token_type_hint":"refresh_token","client_id":connection.client_id}).encode(),
                        headers={"Content-Type":"application/x-www-form-urlencoded"},method="POST")
            with _request(req) as response:
                revoked=response.status==200
    except (AIError, OSError, ValueError):
        pass
    connection.encrypted_credentials=""
    connection.active=False
    connection.save(update_fields=["encrypted_credentials","active","updated_at"])
    return revoked

def models(token):
    result=_json(Request(RESOURCE+"/models",headers={"Authorization":"Bearer "+token,"Accept":"application/json"}))
    options=[]
    for item in (result.get("models") if isinstance(result.get("models"),list) else []):
        if not isinstance(item,dict) or item.get("visibility")!="list":
            continue
        slug=item.get("slug"); name=item.get("display_name")
        if isinstance(slug,str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}",slug) and isinstance(name,str) and 0<len(name)<=200:
            options.append({"slug":slug,"name":name})
    if not options:
        raise AIError("model_unavailable","No eligible ChatGPT models are available.")
    return options

def infer(token, model, instructions, content, *, api_key=False, max_output_tokens=2000):
    payload={"model":model,"instructions":instructions,"input":[{"role":"user","content":content}],
             "store":False,"stream":True}
    if api_key:
        payload["max_output_tokens"]=max_output_tokens
    req=Request(RESOURCE+"/responses",data=json.dumps(payload).encode(),method="POST",
                headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"text/event-stream"})
    parts=[]; total=0; complete=False; deadline=time.monotonic()+90
    try:
        with _request(req,timeout=30) as response:
            while True:
                if time.monotonic()>deadline:
                    raise AIError("unavailable","AI response timed out. Retry or use template mode.")
                line=response.readline(262145)
                if not line:
                    break
                total+=len(line)
                if len(line)>262144 or total>2097152:
                    raise AIError("invalid_response","AI response exceeded the safety limit.")
                if not line.startswith(b"data:"):
                    continue
                raw=line[5:].strip()
                if raw==b"[DONE]":
                    break
                event=json.loads(raw)
                kind=event.get("type")
                if kind=="response.output_text.delta":
                    delta=event.get("delta")
                    if not isinstance(delta,str):
                        raise ValueError()
                    parts.append(delta)
                elif kind=="response.completed":
                    complete=True
                    break
                elif kind in ("response.failed","response.incomplete","error","response.refusal.delta"):
                    raise AIError("provider_error","The AI did not complete the draft.")
    except (OSError, ValueError, UnicodeError, AttributeError):
        raise AIError("invalid_response","The AI response was interrupted or invalid.") from None
    if not complete:
        raise AIError("invalid_response","The AI response did not complete. No draft was saved.")
    return "".join(parts)
