from django.urls import path

from . import views

app_name = "exchange"

urlpatterns = [
    path("request/", views.request_create, name="request_create"),
    path("requests/", views.request_list, name="request_list"),
    path("view/<int:request_id>/", views.request_view, name="request_view"),
]
