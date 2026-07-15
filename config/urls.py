from django.urls import path

from jobs import views

handler500 = "jobs.errors.server_error"

urlpatterns = [
    path("", views.index, name="index"),
    path("share", views.ShareView.as_view(), name="share"),
    path("healthz", views.healthz, name="healthz"),
    path("api/jobs/", views.JobCreateView.as_view(), name="job-create"),
    path("api/jobs/<uuid:pk>/", views.JobDetailView.as_view(), name="job-detail"),
    path("api/stats/", views.StatsView.as_view(), name="stats"),
    path("api/presence/", views.PresenceView.as_view(), name="presence"),
]
