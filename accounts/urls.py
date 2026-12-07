from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", views.TimbangLoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("owner/dashboard/", views.owner_dashboard, name="owner_dashboard"),
    path("staff/dashboard/", views.staff_dashboard, name="staff_dashboard"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("team/", views.team, name="team"),
    path("team/users/<int:pk>/toggle/", views.user_toggle, name="user_toggle"),
    path("team/users/<int:pk>/role/", views.user_role, name="user_role"),
]
