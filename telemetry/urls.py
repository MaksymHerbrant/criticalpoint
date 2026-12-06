from django.urls import path

from . import views

app_name = "telemetry"

urlpatterns = [
    path("api/v1/telemetry/", views.ingest_telemetry, name="ingest_telemetry"),
    path("station/", views.station_dashboard, name="station_dashboard"),
]
