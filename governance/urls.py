from django.urls import path

from . import views

app_name = "governance"

urlpatterns = [
    path("audit/", views.audit_list, name="audit_list"),
    path("audit/export/", views.audit_export_csv, name="audit_export_csv"),
]
