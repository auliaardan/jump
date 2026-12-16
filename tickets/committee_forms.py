"""Explicit editing surfaces for existing committee-managed records."""
from django import forms
from django.forms import inlineformset_factory, modelform_factory

from .models import (
    Seminar, Sponsor, SymposiumFaculty, TicketCategory, WebsiteContent,
    WelcomingSpeech, WhatsAppNumber, email_contact,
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


PhoneForm = modelform_factory(WhatsAppNumber, fields=("name", "number"))
EmailForm = modelform_factory(email_contact, fields=("name", "email"))

# Only the selected group is bound and saved. Empty fields on other forms are never submitted.
CONTENT_GROUPS = {
    "hero": ("Hero", ("hero_description",)),
    "about": ("About JUMP", ("about_intro", "about_heading", "about_left_heading", "about_left_text",
                             "about_right_heading", "about_right_text", "about_image_1", "about_image_2",
                             "about_image_3", "about_image_4", "about_image_5")),
    "symposium": ("Symposium", ("symposium_intro", "symposium_details", "flyer_image",
                                 "at_a_glance_text", "at_a_glance_image")),
    "workshops": ("Workshops", ("workshop_intro", "workshop_details")),
    "registration": ("Registration", ("registration_description", "registration_instructions")),
    "science": ("Scientific competition", ("scientific_intro", "scientific_details")),
    "venue": ("Venue", ("venue_name", "venue_address", "venue_image", "venue_maps_url", "venue_booking_url")),
    "booklet": ("Event booklet", ("booklet_url", "show_booklet")),
    "countdown": ("Countdown", ("countdown_mode", "countdown_title", "countdown_target")),
    "visibility": ("Homepage visibility", ("show_welcoming_speeches", "show_faculty", "show_venue",
                                           "show_contacts", "show_sponsors")),
    "people": ("Faculty and welcoming speeches", ("faculties", "welcoming")),
    "contacts": ("Contacts", ("whatsapp_numbers", "email_contact")),
}


def content_form(group):
    return modelform_factory(
        WebsiteContent, fields=CONTENT_GROUPS[group][1],
        widgets={"countdown_target": local_datetime(), "faculties": forms.CheckboxSelectMultiple(),
                 "welcoming": forms.CheckboxSelectMultiple(), "whatsapp_numbers": forms.CheckboxSelectMultiple(),
                 "email_contact": forms.CheckboxSelectMultiple()},
        labels={"faculties": "Symposium directory", "welcoming": "Homepage welcoming speeches",
                "email_contact": "Email contacts", "whatsapp_numbers": "WhatsApp contacts"},
    )
