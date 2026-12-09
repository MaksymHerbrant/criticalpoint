from django.urls import path

from . import views

app_name = "exchange"

urlpatterns = [
    path("request/", views.request_new, name="request"),
    path("requests/", views.request_list, name="requests"),
    path("view/<int:request_id>/", views.view_data, name="view"),
]
