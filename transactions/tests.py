from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import Material, MaterialPrice, Seller, Transaction
from .services import record_transaction

PASSWORD = "Str0ng!pass123"


def make_user(username, role=User.Role.STAFF):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=PASSWORD,
        full_name=username.title(),
        role=role,
    )


class BaseCase(TestCase):
    def setUp(self):
        self.owner = make_user("owner1", User.Role.OWNER)
        self.staff = make_user("staff1")
        self.staff2 = make_user("staff2")
        self.today = timezone.localdate()
        start = self.today - timedelta(days=30)

        self.seller = Seller.objects.create(full_name="Mang Tony", created_by=self.staff)
        self.carton = Material.objects.create(name="Carton", category="PAPER", unit="KG")
        self.pet = Material.objects.create(name="PET Bottles", category="PLASTIC", unit="KG")
        self.carton_price = MaterialPrice.objects.create(
            material=self.carton, price_per_unit=Decimal("3.00"), effective_from=start, set_by=self.owner
        )
        MaterialPrice.objects.create(
            material=self.pet, price_per_unit=Decimal("12.50"), effective_from=start, set_by=self.owner
        )

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def payload(self, rows, seller=None, date=None):
        data = {
            "seller": (seller or self.seller).pk,
            "transaction_date": (date or self.today).isoformat(),
            "items-TOTAL_FORMS": "5",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "20",
        }
        for i in range(5):
            data[f"items-{i}-material"] = ""
            data[f"items-{i}-quantity"] = ""
        for i, (material, quantity) in enumerate(rows):
            data[f"items-{i}-material"] = material.pk
            data[f"items-{i}-quantity"] = quantity
        return data

    def make_txn(self, user=None):
        return record_transaction(
            user=user or self.staff,
            seller=self.seller,
            date=self.today,
            items=[(self.carton, Decimal("10"))],
        )

    def assert_rejected(self, data, text):
        self.login(self.staff)
        response = self.client.post(reverse("transactions:create"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, text)
        self.assertEqual(Transaction.objects.count(), 0)


class RecordPurchaseTests(BaseCase):
    def test_valid_purchase_saves_computed_totals(self):
        self.login(self.staff)
        data = self.payload([(self.carton, "10"), (self.pet, "2.5")])
        response = self.client.post(reverse("transactions:create"), data)
        txn = Transaction.objects.get()
        self.assertRedirects(response, reverse("transactions:detail", args=[txn.pk]))
        self.assertEqual(txn.recorded_by, self.staff)
        self.assertEqual(txn.status, Transaction.Status.COMPLETED)
        self.assertEqual(txn.items.count(), 2)
        self.assertEqual(txn.total_amount, Decimal("61.25"))  # 10 x 3.00 + 2.5 x 12.50

    def test_unit_price_is_a_snapshot(self):
        txn = self.make_txn()
        self.carton_price.price_per_unit = Decimal("99.00")
        self.carton_price.save()
        item = txn.items.get()
        self.assertEqual(item.unit_price, Decimal("3.00"))
        self.assertEqual(item.subtotal, Decimal("30.00"))

    def test_no_items_is_rejected(self):
        self.assert_rejected(self.payload([]), "Add at least one material")

    def test_zero_quantity_is_rejected(self):
        self.assert_rejected(self.payload([(self.carton, "0")]), "greater than zero")

    def test_huge_quantity_is_rejected(self):
        self.assert_rejected(self.payload([(self.carton, "100001")]), "too large")

    def test_duplicate_material_is_rejected(self):
        data = self.payload([(self.carton, "1"), (self.carton, "2")])
        self.assert_rejected(data, "only once")

    def test_future_date_is_rejected(self):
        data = self.payload([(self.carton, "1")], date=self.today + timedelta(days=1))
        self.assert_rejected(data, "cannot be in the future")

    def test_very_old_date_is_rejected(self):
        data = self.payload([(self.carton, "1")], date=self.today - timedelta(days=400))
        self.assert_rejected(data, "more than one year")

    def test_inactive_seller_is_rejected(self):
        self.seller.status = Seller.Status.INACTIVE
        self.seller.save()
        self.assert_rejected(self.payload([(self.carton, "1")]), "Select a valid choice")

    def test_material_without_price_is_rejected(self):
        copper = Material.objects.create(name="Copper", category="METAL", unit="KG")
        self.assert_rejected(self.payload([(copper, "1")]), "no current price")


class AccessControlTests(BaseCase):
    def test_login_required_for_every_page(self):
        names = [
            ("transactions:list", []),
            ("transactions:create", []),
            ("transactions:detail", [1]),
            ("transactions:void", [1]),
            ("transactions:seller_list", []),
            ("transactions:seller_create", []),
            ("transactions:seller_edit", [1]),
            ("transactions:seller_toggle", [1]),
        ]
        for name, args in names:
            url = reverse(name, args=args)
            response = self.client.get(url)
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}", msg_prefix=name)

    def test_staff_cannot_open_another_users_transaction(self):
        txn = self.make_txn(user=self.staff2)
        self.login(self.staff)
        self.assertEqual(self.client.get(reverse("transactions:detail", args=[txn.pk])).status_code, 404)

    def test_owner_can_open_any_transaction(self):
        txn = self.make_txn(user=self.staff2)
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse("transactions:detail", args=[txn.pk])).status_code, 200)

    def test_staff_list_shows_only_own_transactions(self):
        mine = self.make_txn(user=self.staff)
        theirs = self.make_txn(user=self.staff2)
        self.login(self.staff)
        response = self.client.get(reverse("transactions:list"))
        self.assertContains(response, mine.transaction_no)
        self.assertNotContains(response, theirs.transaction_no)

    def test_owner_list_shows_all_transactions(self):
        mine = self.make_txn(user=self.staff)
        theirs = self.make_txn(user=self.staff2)
        self.login(self.owner)
        response = self.client.get(reverse("transactions:list"))
        self.assertContains(response, mine.transaction_no)
        self.assertContains(response, theirs.transaction_no)

    def test_unknown_id_returns_404(self):
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse("transactions:detail", args=[99999])).status_code, 404)

    def test_missing_page_uses_custom_404_template(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")


class VoidTests(BaseCase):
    def test_staff_cannot_void_even_their_own_transaction(self):
        txn = self.make_txn(user=self.staff)
        self.login(self.staff)
        response = self.client.post(reverse("transactions:void", args=[txn.pk]), {"reason": "Mistake"})
        self.assertEqual(response.status_code, 403)
        txn.refresh_from_db()
        self.assertEqual(txn.status, Transaction.Status.COMPLETED)

    def test_void_rejects_get_requests(self):
        txn = self.make_txn()
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse("transactions:void", args=[txn.pk])).status_code, 405)

    def test_void_requires_a_reason(self):
        txn = self.make_txn()
        self.login(self.owner)
        response = self.client.post(reverse("transactions:void", args=[txn.pk]), {"reason": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "reason is required")
        txn.refresh_from_db()
        self.assertEqual(txn.status, Transaction.Status.COMPLETED)

    def test_owner_can_void_once(self):
        txn = self.make_txn()
        self.login(self.owner)
        url = reverse("transactions:void", args=[txn.pk])
        self.client.post(url, {"reason": "Wrong weight"})
        txn.refresh_from_db()
        self.assertEqual(txn.status, Transaction.Status.VOIDED)
        self.assertEqual(txn.void_reason, "Wrong weight")
        self.assertEqual(txn.voided_by, self.owner)

        self.client.post(url, {"reason": "Second try"})
        txn.refresh_from_db()
        self.assertEqual(txn.void_reason, "Wrong weight")  # unchanged


class SellerTests(BaseCase):
    def seller_data(self, **overrides):
        data = {"full_name": "Aling Nena", "contact_number": "09171234567", "address": "Mandaue", "notes": ""}
        data.update(overrides)
        return data

    def test_create_seller_with_valid_data(self):
        self.login(self.staff)
        response = self.client.post(reverse("transactions:seller_create"), self.seller_data())
        self.assertRedirects(response, reverse("transactions:seller_list"))
        seller = Seller.objects.get(full_name="Aling Nena")
        self.assertEqual(seller.created_by, self.staff)

    def test_duplicate_contact_number_is_rejected(self):
        Seller.objects.create(full_name="Existing", contact_number="09171234567", created_by=self.staff)
        self.login(self.staff)
        response = self.client.post(reverse("transactions:seller_create"), self.seller_data())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.assertFalse(Seller.objects.filter(full_name="Aling Nena").exists())

    def test_invalid_contact_number_is_rejected(self):
        self.login(self.staff)
        response = self.client.post(reverse("transactions:seller_create"), self.seller_data(contact_number="abc"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "valid contact number")

    def test_staff_can_edit_own_seller(self):
        self.login(self.staff)
        url = reverse("transactions:seller_edit", args=[self.seller.pk])
        response = self.client.post(url, self.seller_data(full_name="Mang Tony Jr", contact_number=""))
        self.assertRedirects(response, reverse("transactions:seller_list"))
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.full_name, "Mang Tony Jr")

    def test_staff_cannot_edit_another_users_seller(self):
        other = Seller.objects.create(full_name="Other", created_by=self.staff2)
        self.login(self.staff)
        self.assertEqual(self.client.get(reverse("transactions:seller_edit", args=[other.pk])).status_code, 404)

    def test_owner_can_edit_any_seller(self):
        self.login(self.owner)
        self.assertEqual(
            self.client.get(reverse("transactions:seller_edit", args=[self.seller.pk])).status_code, 200
        )

    def test_staff_cannot_deactivate_seller(self):
        self.login(self.staff)
        response = self.client.post(reverse("transactions:seller_toggle", args=[self.seller.pk]))
        self.assertEqual(response.status_code, 403)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, Seller.Status.ACTIVE)

    def test_owner_can_deactivate_and_reactivate_seller(self):
        self.login(self.owner)
        url = reverse("transactions:seller_toggle", args=[self.seller.pk])
        self.client.post(url)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, Seller.Status.INACTIVE)
        self.client.post(url)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.status, Seller.Status.ACTIVE)

    def test_toggle_rejects_get_requests(self):
        self.login(self.owner)
        self.assertEqual(
            self.client.get(reverse("transactions:seller_toggle", args=[self.seller.pk])).status_code, 405
        )