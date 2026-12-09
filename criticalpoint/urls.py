from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),  # вхід, вихід, домашня сторінка за роллю
    path("", include("telemetry.urls")),
    path("garage/", include("garage.urls")),
    path("exchange/", include("exchange.urls")),
    path("governance/", include("governance.urls")),
]
