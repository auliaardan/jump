from datetime import timedelta

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Seminar, SymposiumCountdown, SymposiumFaculty, WebsiteContent,
    about_us, landing_page, seminars_page, workshops_page,
)


class WebsiteContentTests(TestCase):
    def page(self, route="seminar_list"):
        response = self.client.get(reverse(route))
        self.assertEqual(response.status_code, 200)
        return response

    def event(self, title, days=3, **kwargs):
        return Seminar.objects.create(title=title, date=timezone.now() + timedelta(days=days),
                                      is_published=kwargs.pop("is_published", True), **kwargs)

    def test_singleton_and_admin(self):
        page = WebsiteContent.objects.create()
        self.assertEqual(page.pk, 1)
        self.assertEqual(page.countdown_mode, "automatic")
        with self.assertRaises(ValidationError):
            WebsiteContent(pk=2).save()
        with self.assertRaises(ValidationError):
            WebsiteContent.objects.create()
        with self.assertRaises(ValidationError):
            WebsiteContent.objects.update(id=2)
        with self.assertRaises(ValidationError):
            WebsiteContent.objects.bulk_create([WebsiteContent(pk=3)])
        self.assertEqual(WebsiteContent.objects.count(), 1)
        for model in (landing_page, seminars_page, about_us, workshops_page, SymposiumCountdown):
            self.assertNotIn(model, admin.site._registry)
        config = admin.site._registry[WebsiteContent]
        request = RequestFactory().get("/admin/")
        from django.contrib.auth import get_user_model
        request.user = get_user_model()(is_staff=True, is_superuser=True)
        self.assertFalse(config.has_add_permission(request))
        self.assertFalse(config.has_delete_permission(request, page))
        fields = config.get_form(request, page).base_fields
        self.assertEqual(set(fields), {f.name for f in WebsiteContent._meta.get_fields() if f.editable})
        for name in fields:
            self.assertFalse(any(token in name for token in (
                "brand", "logo", "year", "tagline", "event_name", "artwork", "layout",
                "font", "nav_", "footer", "colour", "animation", "edition",
            )), name)

    def test_validation(self):
        for values in ({"countdown_mode": "custom"}, {"countdown_mode": "other"},
                       {"venue_booking_url": "ftp://example.test/hotel"},
                       {"venue_maps_url": "invalid"}, {"booklet_url": "javascript:alert(1)"}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                WebsiteContent(**values).full_clean()

    def test_shared_copy_and_media(self):
        page = WebsiteContent.objects.create(
            hero_description="Hero copy", about_intro="Edited intro", about_heading="History",
            about_left_heading="Our goals", about_left_text="Better care", about_image_5="gallery/five.jpg",
            symposium_intro="Symposium copy", symposium_details="Main session details",
            flyer_image="flyer.jpg", at_a_glance_text="Overview copy", at_a_glance_image="plan.png",
            workshop_intro="Workshop copy", workshop_details="Wear scrubs",
            registration_description="Registration copy", registration_instructions="Check your details",
            scientific_intro="Science copy", scientific_details="Use a shared folder",
            venue_name="Test Hall", venue_address="Street 123", venue_image="venue.jpg",
            venue_maps_url="https://example.test/maps", venue_booking_url="https://example.test/hotel",
        )
        self.event("Symposium")
        self.event("Workshop", category=Seminar.WORKSHOP)
        seminars_page.objects.create(venue_name="Obsolete venue")
        landing_page.objects.create(show_venue=False)
        about_us.objects.create(text_section_one="Obsolete intro")
        workshops_page.objects.create(text_section_two="Obsolete instructions")
        venue = ["Test Hall", "Street 123", "venue.jpg", page.venue_maps_url, page.venue_booking_url]
        for route, phrases in {
            "seminar_list": ["Hero copy", "Edited intro", "Symposium copy", "Workshop copy",
                             "Registration copy", "Science copy", *venue],
            "about_us": ["Edited intro", "History", "Our goals", "Better care", "gallery/five.jpg"],
            "seminar_page": ["Symposium copy", "Main session details", "flyer.jpg",
                             "Overview copy", "plan.png", *venue],
            "workshop_page": ["Workshop copy", "Wear scrubs"],
            "registration": ["Registration copy", "Check your details"],
            "scicom_page": ["Science copy", "Use a shared folder"],
        }.items():
            with self.subTest(route=route):
                response = self.page(route)
                self.assertNotContains(response, "Obsolete")
                for phrase in phrases:
                    self.assertContains(response, phrase)

    def test_faculty_without_legacy_page_and_booklet(self):
        page = WebsiteContent.objects.create(booklet_url="https://example.test/programme.pdf")
        page.faculties.add(SymposiumFaculty.objects.create(name="Selected professor", is_published=True))
        self.assertContains(self.page(), "Selected professor")
        self.assertContains(self.page("seminar_page"), "Selected professor")
        for route in ("seminar_list", "seminar_page", "about_us", "timeline_page", "sponsors"):
            self.assertContains(self.page(route), page.booklet_url)
        for values in ({"show_booklet": False}, {"show_booklet": True, "booklet_url": ""},
                       {"booklet_url": "javascript:alert(1)"}):
            WebsiteContent.objects.update(**values)
            for route in ("seminar_list", "about_us"):
                self.assertNotContains(self.page(route), "booklet")

    def test_no_content_or_legacy_fallback(self):
        seminars_page.objects.create(venue_name="Legacy venue")
        SymposiumCountdown.objects.create(date=timezone.now() + timedelta(days=1))
        for route in ("seminar_list", "seminar_page", "workshop_page", "timeline_page", "about_us"):
            response = self.page(route)
            for phrase in ("Sample Description", "Legacy venue", "data-countdown", "booklet"):
                self.assertNotContains(response, phrase)
        self.assertFalse(WebsiteContent.objects.exists())

    def test_workshops_and_drafts_never_drive_clock(self):
        self.event("Workshop", category=Seminar.WORKSHOP)
        self.assertNotContains(self.page(), "data-countdown")
        self.event("Draft", is_published=False)
        for route in ("seminar_list", "timeline_page"):
            response = self.page(route)
            self.assertNotContains(response, "data-countdown")
            self.assertContains(response, 'class="calendar"')

    def test_main_symposium_order_schedule_changes_and_expiry(self):
        self.event("Earlier", days=1, display_order=5)
        self.event("Later", days=8)
        main = self.event("Main", days=4)
        Seminar.objects.create(title="Tie", date=main.date, is_published=True)
        for route in ("seminar_list", "timeline_page"):
            self.assertEqual(self.page(route).context["countdown"], {"title": "Main", "date": main.date})
        main.date -= timedelta(days=1)
        main.save()
        self.assertEqual(self.page().context["countdown"]["date"], main.date)
        main.date = timezone.now() - timedelta(days=1)
        main.save()
        self.assertNotContains(self.page(), "data-countdown")
        self.assertContains(self.page(), 'class="calendar"')

    def test_custom_expiry_and_hidden_mode(self):
        target = timezone.now() + timedelta(days=1)
        page = WebsiteContent.objects.create(countdown_mode="custom", countdown_title="Opening bell",
                                             countdown_target=target)
        for route in ("seminar_list", "timeline_page"):
            response = self.page(route)
            self.assertContains(response, "Opening bell")
            self.assertContains(response, "+07:00")
            self.assertContains(response, "WIB")
        self.event("Future symposium")
        page.countdown_target = timezone.now() - timedelta(minutes=1)
        page.save()
        self.assertNotContains(self.page(), "data-countdown")
        page.countdown_mode = "hidden"
        page.countdown_target = target
        page.save()
        for route in ("seminar_list", "timeline_page"):
            response = self.page(route)
            self.assertNotContains(response, "data-countdown")
            self.assertContains(response, 'class="calendar"')
