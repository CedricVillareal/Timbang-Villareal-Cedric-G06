import re
from datetime import timedelta
from decimal import Decimal
from django.core.files.uploadedfile import UploadedFile
from django import forms
from django.forms import BaseFormSet, formset_factory
from django.utils import timezone

from .models import Material, Seller

MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB

class SellerForm(forms.ModelForm):
   class SellerForm(forms.ModelForm):
    class Meta:
        model = Seller
        fields = ("full_name", "contact_number", "address", "notes", "profile_photo")
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def clean_full_name(self):
        return self.cleaned_data["full_name"].strip()

    def clean_contact_number(self):
        number = (self.cleaned_data.get("contact_number") or "").strip()
        return number or None

    def clean_profile_photo(self):
        photo = self.cleaned_data.get("profile_photo")
        if isinstance(photo, UploadedFile) and photo.size > MAX_PHOTO_BYTES:
            raise forms.ValidationError("Photo must be 2 MB or smaller.")
        return photo



class TransactionForm(forms.Form):
    seller = forms.ModelChoiceField(
        queryset=Seller.objects.filter(status=Seller.Status.ACTIVE),  # BR-11
        empty_label="Select a seller",
    )
    transaction_date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    def clean_transaction_date(self):
        date = self.cleaned_data["transaction_date"]
        today = timezone.localdate()
        if date > today:
            raise forms.ValidationError("The transaction date cannot be in the future.")  # BR-24
        if date < today - timedelta(days=365):
            raise forms.ValidationError("The transaction date cannot be more than one year in the past.")
        return date


class ItemForm(forms.Form):
    material = forms.ModelChoiceField(
        queryset=Material.objects.filter(status=Material.Status.ACTIVE),  # BR-13
        empty_label="Select a material",
    )
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2,
        min_value=Decimal("0.01"), max_value=Decimal("100000"),  # BR-18
        error_messages={
            "min_value": "Quantity must be greater than zero.",
            "max_value": "Quantity is too large. The limit is 100,000 per line.",
        },
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].label_from_instance = lambda m: f"{m.name} ({m.get_unit_display()})"

    def clean_material(self):
        material = self.cleaned_data["material"]
        if material.price_on(timezone.localdate()) is None:  # BR-16
            raise forms.ValidationError(f"{material.name} has no current price yet.")
        return material


class BaseItemFormSet(BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        seen = set()
        for form in self.forms:
            data = form.cleaned_data
            if not data:
                continue  # blank extra row
            if data["material"].pk in seen:
                raise forms.ValidationError("Each material can appear only once per transaction.")  # BR-21
            seen.add(data["material"].pk)
        if not seen:
            raise forms.ValidationError("Add at least one material with a quantity.")  # BR-17


ItemFormSet = formset_factory(ItemForm, formset=BaseItemFormSet, extra=5, max_num=20, absolute_max=20)


class VoidForm(forms.Form):
    reason = forms.CharField(
        max_length=255,
        widget=forms.Textarea(attrs={"rows": 3}),
        error_messages={"required": "A reason is required to void a transaction."},  # BR-22
    )

    def clean_reason(self):
        return self.cleaned_data["reason"].strip()