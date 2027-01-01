import os
from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import status, generics
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import UserRateThrottle
from rest_framework.exceptions import PermissionDenied
from .integrations.flodesk import connection_info, verify_connection, FlodeskError
from .integrations import meta, chatgpt
from .drafting import prepare_drafts, get_settings, settings_data, save_settings
from .permissions import membership, require_role
from .models import Membership
from .models import Brand, AuditEntry
from .serializers import (BrandSerializer,EventInput,EventEdit,EventSerializer,DraftSerializer,GenerateInput,
                          RevisionInput,ReviewInput,VersionInput,ExecutionSerializer,AuditSerializer,AIEmailInput,PrepareInput,DraftingSettingsInput)
from .services import (event_queryset,draft_queryset,create_event,edit_event,archive_event,generate,revise,review,execute,generate_ai_email)

class NoStoreMixin:
    def finalize_response(self,*args,**kwargs):
        response=super().finalize_response(*args,**kwargs)
        response["Cache-Control"]="no-store"
        return response

class Me(NoStoreMixin,APIView):
    def get(self,request):
        brands=Brand.objects.filter(memberships__user=request.user).annotate(role=F("memberships__role")).order_by("name")
        return Response({"username":request.user.get_username(),"brands":BrandSerializer(brands,many=True).data})

class Events(NoStoreMixin,generics.ListAPIView):
    serializer_class=EventSerializer
    def get_queryset(self):
        return event_queryset(self.request.user).filter(brand_id=self.kwargs["brand"])
    def get(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        return super().get(request,brand=brand)
    def post(self,request,brand):
        b=get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        form=EventInput(data=request.data)
        form.is_valid(raise_exception=True)
        event=create_event(request.user,b,form.validated_data)
        return Response(EventSerializer(event).data,status=status.HTTP_201_CREATED)

class EventDetail(NoStoreMixin,APIView):
    def get(self,request,event_id):
        event=get_object_or_404(event_queryset(request.user),pk=event_id)
        return Response(EventSerializer(event).data)
    def put(self,request,event_id):
        form=EventEdit(data=request.data)
        form.is_valid(raise_exception=True)
        data=dict(form.validated_data)
        expected=data.pop("expected_version")
        event=edit_event(request.user,event_id,data,expected)
        return Response(EventSerializer(event).data)

class EventArchive(NoStoreMixin,APIView):
    def post(self,request,event_id):
        form=VersionInput(data=request.data);form.is_valid(raise_exception=True)
        archive_event(request.user,event_id,form.validated_data["expected_version"])
        return Response(status=status.HTTP_204_NO_CONTENT)

class Generate(NoStoreMixin,APIView):
    def post(self,request,event_id):
        form=GenerateInput(data=request.data);form.is_valid(raise_exception=True)
        data=form.validated_data
        result=generate(request.user,event_id,data["channels"],data["expected_event_version"])
        return Response(DraftSerializer(result,many=True).data,status=status.HTTP_201_CREATED)

class Drafts(NoStoreMixin,generics.ListAPIView):
    serializer_class=DraftSerializer
    def get_queryset(self):
        return draft_queryset(self.request.user).filter(event__brand_id=self.kwargs["brand"]).select_related("event","event__brand")
    def get(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        return super().get(request,brand=brand)

class DraftDetail(NoStoreMixin,APIView):
    def get(self,request,draft_id):
        return Response(DraftSerializer(get_object_or_404(draft_queryset(request.user),pk=draft_id)).data)
    def put(self,request,draft_id):
        form=RevisionInput(data=request.data);form.is_valid(raise_exception=True)
        data=form.validated_data
        d=revise(request.user,draft_id,data["expected_version"],data["content"],data["scheduled_at"],data.get("email_subject"))
        return Response(DraftSerializer(d).data)

class Review(NoStoreMixin,APIView):
    def post(self,request,draft_id):
        form=ReviewInput(data=request.data);form.is_valid(raise_exception=True)
        data=form.validated_data
        d=review(request.user,draft_id,data["expected_version"],data["decision"],data["feedback"])
        return Response(DraftSerializer(d).data)

class Execute(NoStoreMixin,APIView):
    def post(self,request,draft_id):
        form=VersionInput(data=request.data);form.is_valid(raise_exception=True)
        result=execute(request.user,draft_id,form.validated_data["expected_version"])
        return Response(ExecutionSerializer(result).data,status=status.HTTP_201_CREATED)

class Audit(NoStoreMixin,generics.ListAPIView):
    serializer_class=AuditSerializer
    def get_queryset(self):
        return AuditEntry.objects.filter(brand_id=self.kwargs["brand"],brand__memberships__user=self.request.user,
                                         brand__memberships__role__in=["owner","reviewer"])
    def get(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user,memberships__role__in=["owner","reviewer"]),pk=brand)
        return super().get(request,brand=brand)

class FlodeskCheckThrottle(UserRateThrottle):
    rate = "5/min"
    scope = "flodesk_connection_check"

class FlodeskConnection(NoStoreMixin,APIView):
    def get(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        return Response(connection_info(brand))

class FlodeskCheck(NoStoreMixin,APIView):
    throttle_classes = [FlodeskCheckThrottle]

    def post(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        if not Brand.objects.filter(pk=brand,memberships__user=request.user,memberships__role="owner").exists():
            raise PermissionDenied("Only a brand owner can test provider credentials.")
        if request.data:
            return Response({"detail":"No request fields accepted. Set the API key on the server."},status=400)
        try:
            return Response(verify_connection(brand))
        except FlodeskError as error:
            code = {"not_configured":409,"credentials_rejected":422,"rate_limited":429,
                    "provider_error":502,"invalid_response":502,"unavailable":503}.get(error.code,502)
            return Response({"detail":str(error),"code":error.code},status=code)

class MetaCheckThrottle(UserRateThrottle):
    rate = "5/min"
    scope = "meta_connection_check"

class MetaConnection(NoStoreMixin,APIView):
    def get(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        return Response(meta.connection_info(brand))

class MetaCheck(NoStoreMixin,APIView):
    throttle_classes = [MetaCheckThrottle]

    def post(self,request,brand):
        get_object_or_404(Brand.objects.filter(memberships__user=request.user),pk=brand)
        if not Brand.objects.filter(pk=brand,memberships__user=request.user,memberships__role="owner").exists():
            raise PermissionDenied("Only a brand owner can test Meta credentials.")
        if request.data != {}:
            return Response({"detail":"No request fields accepted. Configure credentials on the server."},status=400)
        try:
            return Response(meta.verify_connection(brand))
        except meta.MetaError as error:
            code = {"not_configured":409,"invalid_config":409,"credentials_rejected":422,"account_mismatch":422,
                    "rate_limited":429,"provider_error":502,"invalid_response":502,"unavailable":503}.get(error.code,502)
            return Response({"detail":str(error),"code":error.code},status=code)

def ai_error_response(error):
    code={"not_configured":409,"not_connected":409,"credentials_invalid":409,"consent_required":422,
          "unauthorized":422,"request_rejected":422,"model_unavailable":422,"rate_limited":429,
          "unavailable":503,"invalid_response":502,"provider_error":502}.get(error.code,502)
    return Response({"detail":str(error),"code":error.code},status=code)

class AIThrottle(UserRateThrottle):
    rate = "5/min"
    scope = "ai_email"

class AIConfiguration(NoStoreMixin,APIView):
    def get(self,request,brand):
        member=membership(request.user,brand)
        owner=member.role==Membership.Role.OWNER
        active=chatgpt.active_connection(member) if owner else None
        return Response({"chatgpt_enabled":chatgpt.enabled(),"connected":bool(active and chatgpt.enabled()),
            "account":active.email if active and chatgpt.enabled() else None,
            "api_configured":bool(owner and os.environ.get("OPENAI_API_KEY") and os.environ.get("OPENAI_EMAIL_MODEL")),
            "api_model":os.environ.get("OPENAI_EMAIL_MODEL","") if owner and os.environ.get("OPENAI_API_KEY") else ""})

class AIModels(NoStoreMixin,APIView):
    throttle_classes=[AIThrottle]
    def post(self,request,brand):
        member=membership(request.user,brand)
        require_role(member,{Membership.Role.OWNER})
        if request.data!={}:
            return Response({"detail":"No request fields accepted."},status=400)
        try:
            token,_=chatgpt.access_token(member)
            return Response({"models":chatgpt.models(token)})
        except chatgpt.AIError as error:
            return ai_error_response(error)

class AIDisconnect(NoStoreMixin,APIView):
    throttle_classes=[AIThrottle]
    def post(self,request,brand):
        member=membership(request.user,brand)
        require_role(member,{Membership.Role.OWNER})
        if request.data!={}:
            return Response({"detail":"No request fields accepted."},status=400)
        revoked=chatgpt.disconnect(member)
        return Response({"revoked":revoked,"message":"Disconnected locally." if revoked else
            "Disconnected locally; remote revocation could not be confirmed. Review app access in ChatGPT Settings."})

class AIEmail(NoStoreMixin,APIView):
    throttle_classes=[AIThrottle]
    def post(self,request,event_id):
        form=AIEmailInput(data=request.data)
        form.is_valid(raise_exception=True)
        args=form.validated_data
        try:
            draft=generate_ai_email(request.user,event_id,args["expected_event_version"],args["provider"],args["model"])
            return Response(DraftSerializer(draft).data,status=201)
        except chatgpt.AIError as error:
            return ai_error_response(error)

class BrandDraftingSettings(NoStoreMixin,APIView):
    def get(self,request,brand):
        membership(request.user,brand)
        return Response(settings_data(get_settings(brand)))
    def put(self,request,brand):
        member=membership(request.user,brand)
        require_role(member,{Membership.Role.OWNER})
        form=DraftingSettingsInput(data=request.data)
        form.is_valid(raise_exception=True)
        values=dict(form.validated_data)
        expected=values.pop("expected_version")
        return Response(settings_data(save_settings(request.user,brand,expected,values)))

class PrepareDrafts(NoStoreMixin,APIView):
    throttle_classes=[AIThrottle]
    def post(self,request,event_id):
        form=PrepareInput(data=request.data)
        form.is_valid(raise_exception=True)
        args=form.validated_data
        try:
            drafts=prepare_drafts(request.user,event_id,args["expected_event_version"],args["channels"],args["mode"])
            return Response(DraftSerializer(drafts,many=True).data,status=201)
        except chatgpt.AIError as error:
            return ai_error_response(error)
