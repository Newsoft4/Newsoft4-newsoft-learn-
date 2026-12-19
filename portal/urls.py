from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from classroom import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", views.SignIn.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("password/", views.Password.as_view(), name="password_change"),
    path("demo/", views.demo_enter),
    path("invite/<str:token>/", views.accept),
    path("privacy/", views.privacy),
    path("speech/<int:pk>/<int:section>/<int:part>/", views.speech),
    path("health/", views.health),
    path("api/openapi.json", views.openapi),
    path("api/<slug:action>/", views.api),
    path("api/<slug:action>/<int:pk>/", views.api),
    path("text/", views.plain),
    path("text/messages/", views.plain_messages),
    path("text/messages/<int:pk>/", views.plain_messages),
    path("text/<int:pk>/", views.plain),
    path("", views.home),
]
handler404 = "classroom.views.missing"
