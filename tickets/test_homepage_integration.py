from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib import admin
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .committee_forms import CONTENT_GROUPS, content_form
from .models import ImageForPage, Seminar, SymposiumFaculty, TicketCategory, WebsiteContent, WelcomingSpeech, scicom_rules
from .tests import participant
from .views import upcoming_events


class RegistrationBoundaryTests(TestCase):
    def test_jakarta_day_across_catalogue_detail_and_cart(self):
        user = participant("attendee")
        zone = ZoneInfo("Asia/Jakarta")
        start = datetime(2026, 12, 15, 20, 27, tzinfo=zone)
        end = start.replace(day=31)
        midnight = datetime(2026, 12, 16, tzinfo=zone)
        event = Seminar.objects.create(
            title="Test Symposium", date=start, end_date=end, registration_opens_at=start,
            registration_closes_at=end, is_published=True,
        )
        category = TicketCategory.objects.create(seminar=event, available_seats=5, is_published=True)
        # Ensure the SQL remains safe on MySQL without populated time zone tables.
        self.assertNotIn("CONVERT_TZ", str(upcoming_events().query))
        for now, finish, begins, eligible in (
            (midnight, end, start, True),
            (end + timedelta(minutes=1), end, start, True),
            (midnight.replace(month=1, year=2027, day=1), end, start, False),
            (midnight, None, start, False),
            (midnight, None, midnight, True),
            (midnight, None, end, True),
        ):
            with self.subTest(now=now, finish=finish, begins=begins), patch("django.utils.timezone.now", return_value=now):
                self.client.force_login(user)
                Seminar.objects.filter(pk=event.pk).update(date=begins, end_date=finish)
                catalogue = self.client.get(reverse("registration"))
                detail = self.client.get(reverse("seminar_detail", args=[event.pk]))
                self.assertEqual(event.title in catalogue.content.decode(), eligible)
                self.assertEqual(detail.context["past"], not eligible)
                result = self.client.post(reverse("add_to_cart", args=[event.pk]), {"ticket_category_id": category.pk})
                eligible = eligible and start <= now < end
                self.assertEqual(result.status_code, 200 if eligible else 400)
                self.assertEqual(result.json()["success"], eligible)


class HomepageIntegrationTests(TestCase):
    def test_selection_and_visibility(self):
        page = WebsiteContent.objects.create()
        person = SymposiumFaculty.objects.create(name="Published guest", is_published=True)
        draft = SymposiumFaculty.objects.create(name="Unpublished guest")
        page.faculties.add(draft)
        home = self.client.get("/")
        self.assertContains(home, "View all 1 faculty")
        self.assertNotContains(home, person.name)
        self.assertNotContains(home, draft.name)
        page.faculties.add(person)
        self.assertContains(self.client.get("/"), person.name)
        WebsiteContent.objects.update(show_faculty=False)
        self.assertNotContains(self.client.get("/"), 'id="faculty"')
        directory = self.client.get("/faculties/")
        self.assertContains(directory, person.name)
        self.assertNotContains(directory, draft.name)

    def test_long_welcome_address_can_be_folded(self):
        page = WebsiteContent.objects.create()
        speech = WelcomingSpeech.objects.create(name="Chair", speech="Opening line.\n\nClosing line.", is_published=True)
        page.welcoming.add(speech)
        home = self.client.get("/")
        # The whole address is served; the script only reveals the control when it is long.
        self.assertContains(home, "Closing line.")
        self.assertContains(home, f'id="speech-{speech.pk}"')
        self.assertContains(home, f'aria-controls="speech-{speech.pk}"')
        self.assertContains(home, 'type="button" hidden aria-expanded="false"')

    def test_website_editors_match(self):
        request = RequestFactory().get("/admin/")
        request.user = participant("editor", staff=True)
        dashboard = {name: field.label for key in CONTENT_GROUPS
                     for name, field in content_form(key).base_fields.items()}
        fields = admin.site._registry[WebsiteContent].get_form(request).base_fields
        self.assertEqual(dashboard, {name: field.label for name, field in fields.items()})
        self.assertNotIn("people", CONTENT_GROUPS)

    def test_past_calendar_and_custom_countdown_with_empty_catalogue(self):
        now = timezone.now()
        Seminar.objects.create(is_published=True, date=now - timedelta(days=4), title="Earlier meeting")
        WebsiteContent.objects.create(countdown_mode="custom", countdown_target=now + timedelta(days=3))
        home = self.client.get("/")
        self.assertFalse(home.context["events"])
        self.assertContains(home, "Earlier meeting")
        html = home.content.decode()
        self.assertLess(html.index('id="home"'), html.index("data-countdown"))
        self.assertLess(html.index("data-countdown"), html.index('id="about"'))
        WebsiteContent.objects.update(countdown_mode="hidden")
        self.assertContains(self.client.get("/"), 'class="calendar"')

    def test_header_for_guests_and_participants(self):
        Seminar.objects.create(title="Open symposium", date=timezone.now() + timedelta(days=1))
        for label in ("More", "Account"):
            if label == "Account":
                self.client.force_login(participant("member"))
            header = self.client.get("/").content.decode().split("</header>", 1)[0]
            for item in ("Scientific competition", label, "My Purchase", "Cart", "Register"):
                self.assertIn(item, header)
            for item in ("About JUMP", "Symposium", "Workshops", "Timeline", ">SciCom<"):
                self.assertNotIn(item, header)
            self.assertIn(f'href="{reverse("registration")}"', header)

    def test_shared_guidelines(self):
        scicom_rules.objects.create(rule_name="Poster instructions", rule_description="Include references",
                                    pdf_file="scicom_pdfs/requirements.pdf")
        scicom_rules.objects.create(rule_name="Presentation template", pdf_file="scicom_pdfs/template.pptx")
        ImageForPage.objects.bulk_create([ImageForPage(category=ImageForPage.SCICOM, image="images/poster.jpg")])
        url = reverse("participant_guidelines")
        self.assertContains(self.client.get(reverse("registration")), f'href="{url}"')
        public = self.client.get(reverse("scicom_page"))
        portal = self.client.get(url)
        for response in (public, portal):
            self.assertTemplateUsed(response, "jump/submission_guidelines.html")
            for phrase in ("Poster instructions", "Include references", "Presentation template",
                           'href="/media/scicom_pdfs/requirements.pdf"', 'href="/media/scicom_pdfs/template.pptx"'):
                self.assertContains(response, phrase)
        for phrase in ("poster.jpg", "Deadline", "scicom-join", "science-posters", "Submissions closed"):
            self.assertContains(public, phrase)
            self.assertNotContains(portal, phrase)
        self.assertContains(portal, 'aria-label="Participant navigation"')
        self.assertContains(portal, f'href="{url}" aria-current="page"')
        self.assertContains(portal, "Download presentation template ↓")
        self.assertContains(portal, f'href="{reverse("scicom_page")}">Visit Scientific Competition page ↗</a>')
