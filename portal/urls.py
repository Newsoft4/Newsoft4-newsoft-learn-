from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from classroom import campus, views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", views.SignIn.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("password/", views.Password.as_view(), name="password_change"),
    path("demo/", views.demo_enter),
    path("invite/<str:token>/", views.accept),
    path("privacy/", views.privacy),
    path("install/", campus.install),
    path("display/", campus.display),
    path("speech/<int:pk>/<int:section>/<int:part>/", views.speech),
    path("health/", views.health),
    path("api/openapi.json", views.openapi),
    path("api/<slug:action>/", views.api),
    path("api/<slug:action>/<int:pk>/", views.api),
    path("text/", views.plain),
    path("text/messages/", views.plain_messages),
    path("text/messages/<int:pk>/", views.plain_messages),
    path("text/<int:pk>/", views.plain),
    # Course tools
    path("courses/", campus.course_list),
    path("c/<int:pk>/", campus.course_home),
    path("c/<int:pk>/announcements/new/", campus.announce),
    path("c/<int:pk>/announcements/<int:item>/remove/", campus.announce_remove),
    path("c/<int:pk>/readings/", campus.readings),
    path("c/<int:pk>/videos/", campus.videos),
    path("c/<int:pk>/videos/new/", campus.video_new),
    path("c/<int:pk>/videos/<int:item>/", campus.video),
    path("c/<int:pk>/videos/<int:item>/<slug:what>/", campus.video_file),
    path("c/<int:pk>/live/", campus.live_list),
    path("c/<int:pk>/live/new/", campus.live_new),
    path("c/<int:pk>/live/<int:item>/", campus.live),
    path("c/<int:pk>/live/<int:item>/room/", campus.live_room),
    path("c/<int:pk>/discussions/", campus.topics),
    path("c/<int:pk>/discussions/<int:item>/", campus.topic),
    path("c/<int:pk>/assignments/", campus.assignments),
    path("c/<int:pk>/assignments/new/", campus.assignment_new),
    path("c/<int:pk>/assignments/<int:item>/", campus.assignment),
    path("c/<int:pk>/work/<int:item>/", campus.work_file),
    path("c/<int:pk>/grades/", campus.grades),
    path("department/", campus.department),
    path("", views.home),
]
handler404 = "classroom.views.missing"
