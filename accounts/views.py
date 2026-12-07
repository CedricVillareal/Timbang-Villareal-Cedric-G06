from django.contrib import messages
from django.contrib.auth import get_user_model, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from transactions.models import Transaction

from .decorators import role_required
from .forms import LoginForm, ProfileForm, RegistrationForm, RoleForm

User = get_user_model()


def home(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    return redirect("accounts:login")


# --- Registration, login, logout -------------------------------------------

def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                f"Account created. You are registered as {user.get_role_display()}. "
                "Log in to continue.",
            )
            return redirect("accounts:login")
        messages.error(
            request, "We could not create your account. Fix the fields marked below and try again."
        )
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form})


class TimbangLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(self.request, f"Welcome back, {form.get_user().get_short_name()}.")
        return super().form_valid(form)


@require_POST
def logout_view(request):
    logout(request)  # ends the session
    messages.success(request, "You have been logged out.")
    return redirect("accounts:login")


# --- Role-based dashboards ---------------------------------------------------

@login_required
def dashboard(request):
    """Send each user to the dashboard for their role."""
    return redirect(request.user.dashboard_url_name)


@role_required(User.Role.OWNER)
def owner_dashboard(request):
    recent = Transaction.objects.select_related("seller", "recorded_by")[:5]
    return render(request, "dashboards/owner.html", {"recent": recent})


@role_required(User.Role.STAFF)
def staff_dashboard(request):
    recent = Transaction.objects.select_related("seller").filter(recorded_by=request.user)[:5]
    return render(request, "dashboards/staff.html", {"recent": recent})

# --- Profile (always the signed-in user's own record) -----------------------

@login_required
def profile(request):
    return render(request, "accounts/profile.html")


@login_required
def profile_edit(request):
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
        messages.error(request, "Profile not saved. Fix the fields marked below.")
    else:
        form = ProfileForm(instance=request.user)
    return render(request, "accounts/profile_edit.html", {"form": form})

# --- Team management (Owner only) -------------------------------------------

def _other_active_owner_exists(user):
    """BR-08: the shop must always keep at least one active Owner."""
    return (
        User.objects.filter(role=User.Role.OWNER, is_active=True).exclude(pk=user.pk).exists()
    )


@role_required(User.Role.OWNER)
def team(request):
    members = User.objects.order_by("-is_active", "full_name")
    return render(
        request, "accounts/team.html", {"members": members, "role_choices": User.Role.choices}
    )


@role_required(User.Role.OWNER)
@require_POST
def user_toggle(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target == request.user:
        messages.error(request, "You cannot deactivate your own account.")
    elif target.is_active and target.is_owner and not _other_active_owner_exists(target):
        messages.error(request, "The shop must keep at least one active Owner.")
    else:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        state = "reactivated" if target.is_active else "deactivated"
        messages.success(request, f"{target.full_name}'s account was {state}.")
    return redirect("accounts:team")


@role_required(User.Role.OWNER)
@require_POST
def user_role(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = RoleForm(request.POST)
    if target == request.user:
        messages.error(request, "You cannot change your own role.")
    elif not form.is_valid():
        messages.error(request, "Choose a valid role.")
    else:
        new_role = form.cleaned_data["role"]
        if target.is_owner and new_role != User.Role.OWNER and not _other_active_owner_exists(target):
            messages.error(request, "The shop must keep at least one active Owner.")
        else:
            target.role = new_role
            target.save(update_fields=["role"])
            messages.success(request, f"{target.full_name} is now {target.get_role_display()}.")
    return redirect("accounts:team")
