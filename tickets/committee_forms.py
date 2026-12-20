"""Explicit editing surfaces for existing committee-managed records."""
from django import forms
from django.core.validators import FileExtensionValidator
from django.forms import inlineformset_factory, modelform_factory

from .models import (
    DiscountCode, PaymentMethod, ImageForPage, Seminar, Sponsor, SymposiumFaculty, TicketCategory, WebsiteContent,
    WelcomingSpeech, WhatsAppNumber, email_contact, scicom_rules,
)

EVENT_TYPES = [(Seminar.SEMINAR, "Symposium"), (Seminar.WORKSHOP, "Workshop")]
TIERS = [(Sponsor.LARGE, "Platinum"), (Sponsor.MEDIUM, "Gold"), (Sponsor.SMALL, "Silver")]


def local_datetime():
    return forms.DateTimeInput(format="%Y-%m-%dT%H:%M:%S", attrs={"type": "datetime-local", "step": 1})


class EventForm(forms.ModelForm):
    class Meta:
        model = Seminar
        fields = ("category", "display_order", "title", "short_title", "subtitle", "description",
                  "date", "end_date", "location", "image", "registration_opens_at",
                  "registration_closes_at", "is_published")
        labels = {"category": "Event type", "title": "Full official title", "short_title": "Short display title",
                  "description": "Event description", "date": "Start date & time (WIB)",
                  "end_date": "End date & time (WIB)", "location": "Venue", "image": "Workshop / symposium poster",
                  "is_published": "Published", "registration_opens_at": "Registration opens (WIB)",
                  "registration_closes_at": "Registration closes (WIB)"}
        widgets = {field: local_datetime() for field in (
            "date", "end_date", "registration_opens_at", "registration_closes_at",
        )}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = EVENT_TYPES
        if not self.instance.pk:
            self.initial.update(category=Seminar.WORKSHOP, description="")

    def clean(self):
        data = super().clean()
        start, end = data.get("date"), data.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "End date must follow the start date.")
        return data


class CategoryForm(forms.ModelForm):
    price = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, label="Price (Rp)")
    available_seats = forms.IntegerField(min_value=0, label="Capacity")

    class Meta:
        model = TicketCategory
        fields = ("name", "price", "available_seats", "display_order", "is_published")
        labels = {"name": "Category name", "is_published": "Published"}

    def clean_available_seats(self):
        total = self.cleaned_data["available_seats"]
        if total < self.instance.booked_seats + self.instance.reserved_seats:
            raise forms.ValidationError("Capacity must cover booked and reserved seats.")
        return total


class CategoryFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        # Never reinterpret an unrelated or stale category ID as a new category.
        expected = {item.pk for item in self.get_queryset()}
        submitted = [form.instance.pk for form in self.initial_forms]
        if len(submitted) != len(expected) or set(submitted) != expected:
            raise forms.ValidationError("Ticket categories changed. Reopen the event and try again.")
        if any(form.cleaned_data.get("id") for form in self.extra_forms):
            raise forms.ValidationError("Unexpected category ID. Reopen the event and try again.")


CategoryForms = inlineformset_factory(
    Seminar, TicketCategory, form=CategoryForm, formset=CategoryFormSet, can_delete=False, extra=0,
)


class SponsorForm(forms.ModelForm):
    class Meta:
        model = Sponsor
        fields = ("name", "category", "display_order", "image", "banner", "youtube_video_id", "is_published")
        labels = {"name": "Sponsor name", "category": "Sponsor tier", "image": "Sponsor logo",
                  "youtube_video_id": "YouTube video ID", "is_published": "Published on public website"}
        widgets = {"name": forms.TextInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = TIERS
        if not self.instance.pk:
            self.initial["name"] = ""


class FacultyForm(forms.ModelForm):
    class Meta:
        model = SymposiumFaculty
        fields = ("name", "title", "institution", "scientific_category", "role", "topic",
                  "image", "display_order", "is_published")
        labels = {"image": "Portrait", "role": "Conference role", "topic": "Scientific topic"}


class SpeechForm(forms.ModelForm):
    class Meta:
        model = WelcomingSpeech
        fields = ("name", "title", "category", "display_order", "image", "quote", "speech", "is_published")
        labels = {"title": "Designation", "image": "Portrait", "quote": "Pull quote"}
        widgets = {"name": forms.TextInput(), "title": forms.TextInput(), "quote": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.initial.update(name="", title="", speech="")


class GuidelineForm(forms.ModelForm):
    class Meta:
        model = scicom_rules
        fields = ("rule_name", "rule_description", "pdf_file")
        labels = {"rule_name": "Guideline title", "rule_description": "Description",
                  "pdf_file": "Guideline document or presentation template"}
        widgets = {"rule_name": forms.TextInput(), "pdf_file": forms.FileInput()}
        help_texts = {"pdf_file": "PDF, Word or PowerPoint. Leave blank to keep the current file."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.initial.update(rule_name="", rule_description="")

    def clean_pdf_file(self):
        document = self.cleaned_data["pdf_file"]
        if "pdf_file" in self.changed_data and document:
            FileExtensionValidator(["pdf", "doc", "docx", "ppt", "pptx"])(document)
        return document


class CompetitionImageForm(forms.ModelForm):
    class Meta:
        model = ImageForPage
        fields = ("image",)
        labels = {"image": "Public competition photo or poster"}
        widgets = {"image": forms.FileInput(attrs={"accept": "image/*"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.category = ImageForPage.SCICOM
        # Only a replacement should reach ImageForPage.save(), which recompresses the file.
        self.initial.pop("image", None)
        self.fields["image"].required = True


PhoneForm = modelform_factory(WhatsAppNumber, fields=("name", "number"))
EmailForm = modelform_factory(email_contact, fields=("name", "email"))

# Only the selected group is bound and saved. Empty fields on other forms are never submitted.
CONTENT_GROUPS = {
    "hero": ("Hero", ("hero_description",)),
    "about": ("About JUMP", ("about_intro", "about_heading", "about_left_heading", "about_left_text",
                             "about_right_heading", "about_right_text", "about_image_1", "about_image_2",
                             "about_image_3", "about_image_4", "about_image_5")),
    "symposium": ("Symposium", ("symposium_intro",)),
    "workshops": ("Workshops", ("workshop_intro",)),
    "registration": ("Registration", ("registration_description", "registration_instructions")),
    "science": ("Scientific competition", ("scientific_intro", "scientific_details")),
    "venue": ("Venue", ("venue_name", "venue_address", "venue_image", "venue_maps_url", "venue_booking_url")),
    "booklet": ("Event booklet", ("booklet_url", "show_booklet")),
    "countdown": ("Countdown", ("countdown_mode", "countdown_title", "countdown_target")),
    "visibility": ("Homepage visibility", ("show_welcoming_speeches", "show_faculty", "show_venue",
                                           "show_contacts", "show_sponsors")),
    "contacts": ("Contacts", ("whatsapp_numbers", "email_contact")),
}


CONTENT_LABELS = {
    "hero_description": "Homepage introduction under the JUMP logo",
    "about_intro": "About JUMP introduction",
    "about_heading": "About JUMP editorial heading",
    "about_left_heading": "First section heading",
    "about_left_text": "First section text",
    "about_right_heading": "Second section heading",
    "about_right_text": "Second section text",
    **{f"about_image_{i}": f"About JUMP gallery photo {i}" for i in range(1, 6)},
    "symposium_intro": "Homepage symposium introduction",
    "workshop_intro": "Homepage workshops introduction",
    "registration_description": "Registration introduction on the homepage and ticket catalogue",
    "registration_instructions": "Participant instructions above ticket search",
    "scientific_intro": "Introduction on the homepage and Scientific Competition page",
    "scientific_details": "Submission instructions on the public Scientific Competition page",
    "venue_name": "Venue name on the homepage",
    "venue_address": "Venue address",
    "venue_maps_url": "Open map link",
    "venue_booking_url": "Venue booking link",
    "venue_image": "Venue photo",
    "booklet_url": "Event booklet download link",
    "show_booklet": "Show booklet links in navigation, registration and footer",
    "countdown_mode": "Homepage countdown below the hero",
    "countdown_title": "Custom countdown title",
    "countdown_target": "Custom countdown date and time (WIB)",
    "show_welcoming_speeches": "Show welcoming speeches on the homepage",
    "show_faculty": "Show featured faculty on the homepage",
    "show_venue": "Show venue on the homepage",
    "show_contacts": "Show contacts on the homepage",
    "show_sponsors": "Show sponsors on the homepage",
    "whatsapp_numbers": "WhatsApp contacts on the homepage",
    "email_contact": "Email contacts on the homepage",
}


def content_form(group):
    return modelform_factory(
        WebsiteContent, fields=CONTENT_GROUPS[group][1], labels=CONTENT_LABELS,
        widgets={"countdown_target": local_datetime(), "whatsapp_numbers": forms.CheckboxSelectMultiple(),
                 "email_contact": forms.CheckboxSelectMultiple()},
    )


class DiscountForm(forms.ModelForm):
    discount_percentage = forms.DecimalField(min_value=0, max_value=100, decimal_places=2)

    class Meta:
        model = DiscountCode
        fields = ("code", "discount_percentage", "valid_from", "valid_to", "usage_limit")
        widgets = {"valid_from": local_datetime(), "valid_to": local_datetime()}
        labels = {"valid_from": "Valid from (WIB)", "valid_to": "Valid through (WIB)"}
        help_texts = {"usage_limit": "Set the limit to the number already used to stop further use."}

    def clean_code(self):
        code = self.cleaned_data["code"]
        if DiscountCode.objects.exclude(pk=self.instance.pk).filter(code__iexact=code).exists():
            raise forms.ValidationError("That code already exists.")
        return code

    def clean(self):
        data = super().clean()
        if data.get("valid_from") and data.get("valid_to") and data["valid_to"] <= data["valid_from"]:
            self.add_error("valid_to", "Choose an end after the start.")
        if data.get("usage_limit", self.instance.used_count) < self.instance.used_count:
            self.add_error("usage_limit", "The limit cannot be below the number already used.")
        return data


class PaymentForm(forms.ModelForm):
    class Meta:
        model = PaymentMethod
        fields = ("pay_method",)
        labels = {"pay_method": "Bank transfer instructions for new invoices"}
        widgets = {"pay_method": forms.Textarea(attrs={"rows": 8})}
