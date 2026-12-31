"""Session authentication with CSRF protection on anonymous login as well."""
import hashlib
import json
from datetime import timedelta
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from .models import LoginAttempt

@require_GET
@never_cache
def csrf(request):
    return JsonResponse({"csrf_token":get_token(request)})

def limited(request,username):
    now = timezone.now()
    keys = {hashlib.sha256(("account:"+username.casefold()).encode()).hexdigest():10,
            hashlib.sha256(("ip:"+request.META.get("REMOTE_ADDR","unknown")).encode()).hexdigest():100}
    # Counters are shared in PostgreSQL and updated atomically; no untrusted forwarded IP.
    with transaction.atomic():
        blocked = False
        for key,limit in sorted(keys.items()):
            counter,_ = LoginAttempt.objects.select_for_update().get_or_create(key=key,defaults={"window_start":now})
            if counter.window_start <= now-timedelta(minutes=15):
                counter.window_start = now
                counter.count = 0
            if counter.count >= limit:
                blocked = True
            else:
                counter.count += 1
            counter.save(update_fields=["window_start","count"])
        return blocked

@require_POST
@csrf_protect
@never_cache
def sign_in(request):
    if request.content_type != "application/json":
        return JsonResponse({"detail":"JSON required."},status=415)
    try:
        data=json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"detail":"Invalid JSON."},status=400)
    if not isinstance(data,dict) or set(data)!={"username","password"} or not isinstance(data["username"],str) or not isinstance(data["password"],str):
        return JsonResponse({"detail":"Username and password required."},status=400)
    username=data["username"].strip()
    password=data["password"]
    if not username or len(username)>150 or not password or len(password)>1024:
        return JsonResponse({"detail":"Invalid credentials."},status=400)
    if limited(request,username):
        response=JsonResponse({"detail":"Too many sign-in attempts. Try again later."},status=429)
        response["Retry-After"]="900"
        return response
    user=authenticate(request,username=username,password=password)
    if user is None:
        return JsonResponse({"detail":"Invalid credentials."},status=401)
    login(request,user)
    return JsonResponse({"username":user.get_username(),"csrf_token":get_token(request)})

@require_POST
@csrf_protect
@never_cache
def sign_out(request):
    logout(request)
    return JsonResponse({"detail":"Signed out."})
