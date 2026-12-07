from django.test import TestCase
from django.urls import reverse

from .models import User

PASSWORD = "Str0ng!pass123"


def make_user(username, role=User.Role.STAFF, **extra):
    return User.objects.create_user(
        username=username,
        email=extra.pop("email", f"{username}@example.com"),
        password=PASSWORD,
        full_name=extra.pop("full_name", username.title()),
        role=role,
        **extra,
    )


def register_payload(**overrides):
    data = {
        "full_name": "Maria Santos",
        "username": "maria",
        "email": "maria@example.com",
        "contact_number": "09171234567",
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_first_account_is_owner_and_password_is_hashed(self):
        response = self.client.post(reverse("accounts:register"), register_payload())
        self.assertRedirects(response, reverse("accounts:login"))
        user = User.objects.get(username="maria")
        self.assertEqual(user.role, User.Role.OWNER)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.password.startswith("pbkdf2_"))

    def test_later_accounts_are_staff(self):
        make_user("boss", role=User.Role.OWNER)
        self.client.post(reverse("accounts:register"), register_payload())
        self.assertEqual(User.objects.get(username="maria").role, User.Role.STAFF)

    def test_password_mismatch_is_rejected(self):
        response = self.client.post(
            reverse("accounts:register"), register_payload(password2="Different!pass9")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="maria").exists())

    def test_short_password_is_rejected(self):
        self.client.post(reverse("accounts:register"), register_payload(password1="a1!b2", password2="a1!b2"))
        self.assertFalse(User.objects.filter(username="maria").exists())

    def test_invalid_email_is_rejected(self):
        self.client.post(reverse("accounts:register"), register_payload(email="not-an-email"))
        self.assertFalse(User.objects.filter(username="maria").exists())

    def test_duplicate_username_and_email_are_rejected(self):
        make_user("maria", email="maria@example.com")
        self.client.post(reverse("accounts:register"), register_payload(email="other@example.com"))
        self.client.post(reverse("accounts:register"), register_payload(username="maria2", email="MARIA@example.com"))
        self.assertEqual(User.objects.count(), 1)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner1", role=User.Role.OWNER)
        self.staff = make_user("staff1")

    def test_owner_and_staff_land_on_their_own_dashboards(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.assertRedirects(self.client.get(reverse("accounts:dashboard")), reverse("accounts:owner_dashboard"))
        self.client.login(username="staff1", password=PASSWORD)
        self.assertRedirects(self.client.get(reverse("accounts:dashboard")), reverse("accounts:staff_dashboard"))

    def test_invalid_credentials_show_an_error(self):
        response = self.client.post(reverse("accounts:login"), {"username": "owner1", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Incorrect username or password")

    def test_deactivated_user_cannot_log_in(self):
        self.staff.is_active = False
        self.staff.save()
        self.client.post(reverse("accounts:login"), {"username": "staff1", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_ends_session(self):
        self.client.login(username="staff1", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class RoleAccessTests(TestCase):
    def setUp(self):
        make_user("owner1", role=User.Role.OWNER)
        make_user("staff1")

    def test_logged_out_users_are_sent_to_login(self):
        for name in ("dashboard", "owner_dashboard", "staff_dashboard", "profile", "profile_edit", "team"):
            url = reverse(f"accounts:{name}")
            self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}", msg_prefix=name)

    def test_staff_cannot_open_owner_pages(self):
        self.client.login(username="staff1", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:owner_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:team")).status_code, 403)

    def test_owner_cannot_open_staff_dashboard(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:staff_dashboard")).status_code, 403)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("staff1")
        make_user("staff2")
        self.client.login(username="staff1", password=PASSWORD)

    def test_profile_shows_only_own_details(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "staff1@example.com")
        self.assertNotContains(response, "staff2@example.com")

    def test_update_own_profile(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {"full_name": "Juan Dela Cruz", "email": "juan@example.com", "contact_number": "09181234567"},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Juan Dela Cruz")

    def test_cannot_use_another_users_email(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {"full_name": "Staff One", "email": "staff2@example.com", "contact_number": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "staff1@example.com")

    def test_invalid_contact_number_is_rejected(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {"full_name": "Staff One", "email": "staff1@example.com", "contact_number": "abc"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "valid contact number")

    def test_role_cannot_be_changed_through_profile(self):
        self.client.post(
            reverse("accounts:profile_edit"),
            {"full_name": "Staff One", "email": "staff1@example.com", "contact_number": "", "role": "OWNER"},
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.STAFF)


class TeamTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner1", role=User.Role.OWNER)
        self.staff = make_user("staff1")

    def test_owner_can_change_a_role(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.client.post(reverse("accounts:user_role", args=[self.staff.pk]), {"role": "OWNER"})
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.role, User.Role.OWNER)

    def test_owner_cannot_change_own_role(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.client.post(reverse("accounts:user_role", args=[self.owner.pk]), {"role": "STAFF"})
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.OWNER)

    def test_owner_can_deactivate_staff_who_then_cannot_log_in(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.client.post(reverse("accounts:user_toggle", args=[self.staff.pk]))
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)
        self.client.logout()
        self.client.post(reverse("accounts:login"), {"username": "staff1", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_staff_cannot_change_roles(self):
        self.client.login(username="staff1", password=PASSWORD)
        response = self.client.post(reverse("accounts:user_role", args=[self.owner.pk]), {"role": "STAFF"})
        self.assertEqual(response.status_code, 403)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.OWNER)

    def test_team_actions_reject_get_and_unknown_ids(self):
        self.client.login(username="owner1", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:user_toggle", args=[self.staff.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("accounts:user_toggle", args=[99999])).status_code, 404)