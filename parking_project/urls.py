from django.contrib import admin
from django.urls import path
from parking import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.dashboard),
    path("api/update", views.api_update),
    path("api/state", views.api_state),

]
