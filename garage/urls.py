from django.urls import path

from . import views

app_name = "garage"

urlpatterns = [
    path("", views.vehicle_list, name="vehicle_list"),
    path("report/<int:session_id>/", views.report, name="report"),
    path("<str:vin>/", views.vehicle_detail, name="vehicle_detail"),
    path("<str:vin>/consents/", views.consents, name="consents"),
]
