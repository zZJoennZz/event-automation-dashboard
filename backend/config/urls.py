from django.urls import path
from studio import auth_views, views

urlpatterns=[
    path("api/session/csrf/",auth_views.csrf),
    path("api/session/login/",auth_views.sign_in),
    path("api/session/logout/",auth_views.sign_out),
    path("api/me/",views.Me.as_view()),
    path("api/brands/<slug:brand>/events/",views.Events.as_view()),
    path("api/events/<uuid:event_id>/",views.EventDetail.as_view()),
    path("api/events/<uuid:event_id>/archive/",views.EventArchive.as_view()),
    path("api/events/<uuid:event_id>/email-ai/",views.AIEmail.as_view()),
    path("api/brands/<slug:brand>/ai/",views.AIConfiguration.as_view()),
    path("api/brands/<slug:brand>/ai/models/",views.AIModels.as_view()),
    path("api/brands/<slug:brand>/ai/disconnect/",views.AIDisconnect.as_view()),
    path("api/events/<uuid:event_id>/prepare/",views.PrepareDrafts.as_view()),
    path("api/brands/<slug:brand>/drafting-settings/",views.BrandDraftingSettings.as_view()),
    path("api/events/<uuid:event_id>/generate/",views.Generate.as_view()),
    path("api/brands/<slug:brand>/drafts/",views.Drafts.as_view()),
    path("api/drafts/<uuid:draft_id>/",views.DraftDetail.as_view()),
    path("api/drafts/<uuid:draft_id>/review/",views.Review.as_view()),
    path("api/drafts/<uuid:draft_id>/execute/",views.Execute.as_view()),
    path("api/brands/<slug:brand>/audit/",views.Audit.as_view()),
    path("api/brands/<slug:brand>/meta/",views.MetaConnection.as_view()),
    path("api/brands/<slug:brand>/meta/check/",views.MetaCheck.as_view()),
    path("api/brands/<slug:brand>/flodesk/",views.FlodeskConnection.as_view()),
    path("api/brands/<slug:brand>/flodesk/check/",views.FlodeskCheck.as_view()),
]
