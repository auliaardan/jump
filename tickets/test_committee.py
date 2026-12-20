from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .committee_forms import CONTENT_GROUPS
from .models import (
    ImageForPage, Order, OrderItem, PaymentProof, Seminar, Sponsor, SymposiumFaculty, TicketCategory,
    WebsiteContent, WelcomingSpeech, scicom_rules,
)
from .tests import participant


def photo(name="photo.png"):
    stream = BytesIO()
    Image.new("RGB", (40, 60), "teal").save(stream, "PNG")
    return SimpleUploadedFile(name, stream.getvalue(), "image/png")


def manage(section, edit=None):
    path = reverse("committee_manage", args=[section])
    return path if edit is None else f"{path}?edit={edit}"


class CommitteeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = participant("editor", staff=True)
        cls.user = participant("reader")
        cls.event = Seminar.objects.create(title="Research forum", date=timezone.now() + timedelta(days=10))
        cls.category = TicketCategory.objects.create(
            seminar=cls.event, name="Resident", available_seats=19, booked_seats=4, reserved_seats=3, price=50000,
        )

    def setUp(self):
        self.client.force_login(self.staff)
        self.website = reverse("committee_website")

    def test_staff_only_and_csrf(self):
        paths = [reverse(name) for name in ("committee_orders", "committee_capacity", "committee_exports")]
        paths += [manage(section, "new") for section in ("faculty", "speeches", "programme", "sponsors", "emails", "phones")]
        for section in ("guidelines", "gallery"):
            paths.extend([manage(section), manage(section, "new"), manage(section, 1)])
        paths += [self.website + "?edit=hero", manage("programme", self.event.pk)]
        self.client.logout()
        for viewer in (None, self.user):
            if viewer:
                self.client.force_login(viewer)
            for path in paths:
                for response in (self.client.get(path), self.client.post(path, {"publication": "publish"})):
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(response.url.startswith(reverse("admin:login")))
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        for path in paths:
            self.assertEqual(client.post(path).status_code, 403)
        self.event.refresh_from_db()
        self.assertFalse(self.event.is_published)
        self.assertFalse(WebsiteContent.objects.exists())

    def test_order_capacity_and_export_links(self):
        order = Order.objects.create(user=self.user, is_confirmed=True)
        OrderItem.objects.create(order=order, ticket_category=self.category, quantity=2, price=40000)
        proof = PaymentProof.objects.create(order=order, proof="receipts/test.pdf", price_paid=70000)
        for name in ("admin_dashboard", "committee_orders"):
            response = self.client.get(reverse(name))
            self.assertContains(response, "Rp 80.000")
            self.assertContains(response, "Rp 70.000")
            self.assertContains(response, proof.proof.url)
            self.assertContains(response, reverse("manual_ticket_upload"))
            self.assertNotContains(response, reverse("confirm_order", args=[order.pk]))
            self.assertEqual(response.context["proof_total"], 70000)
        capacity = self.client.get(reverse("committee_capacity"))
        self.assertContains(capacity, "Resident")
        for count in (19, 4, 3, 12):
            self.assertContains(capacity, f"<td>{count}</td>")
        exports = self.client.get(reverse("committee_exports"))
        for name in ("attendance_export_xlsx", "export_orders_for_seminar"):
            self.assertContains(exports, reverse(name, args=[self.event.pk]))
        self.assertNotContains(exports, proof.proof.url)

    def event_data(self, new=False):
        return {
            "category": "Workshop", "title": "Hands-on training", "subtitle": "Session A",
            "short_title": "Training", "description": "Practical session", "location": "Hall A",
            "date": "2031-05-01T10:00", "end_date": "2031-05-01T11:00", "display_order": 2,
            "is_published": "on", "registration_opens_at": "2031-03-15T09:00",
            "registration_closes_at": "2031-04-15T09:00",
            "categories-TOTAL_FORMS": 2, "categories-INITIAL_FORMS": 0 if new else 1,
            "categories-0-id": "" if new else self.category.pk, "categories-0-name": "Specialist",
            "categories-0-display_order": 1, "categories-0-price": "120000", "categories-0-available_seats": 21,
            "categories-0-booked_seats": 500, "categories-0-reserved_seats": 100,
            "categories-1-name": "Fellow", "categories-1-price": 94000, "categories-1-available_seats": 11,
            "categories-1-display_order": 0, "categories-1-is_published": "on",
        }

    def test_create_event_and_update_without_touching_counters_or_history(self):
        response = self.client.post(manage("programme", "new"), {**self.event_data(True), "image": photo()})
        self.assertRedirects(response, manage("programme"))
        created = Seminar.objects.get(title="Hands-on training")
        self.assertEqual(created.ticket_categories.count(), 2)
        self.assertTrue(created.image)
        self.assertEqual(timezone.localtime(created.date).hour, 10)
        self.assertEqual(timezone.localtime(created.registration_closes_at).day, 15)
        self.assertContains(self.client.get("/"), "Session A")
        item = OrderItem.objects.create(order=Order.objects.create(user=self.user),
                                        ticket_category=self.category, price=40000)
        edit = manage("programme", self.event.pk)
        response = self.client.get(edit)
        self.assertFalse(response.context["form"].is_bound)
        self.assertContains(response, "Research forum")
        self.assertNotContains(response, 'name="categories-0-booked_seats"')
        self.assertRedirects(self.client.post(edit, self.event_data()), manage("programme"))
        self.category.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual((self.category.booked_seats, self.category.reserved_seats), (4, 3))
        self.assertEqual((self.category.price, self.category.remaining_seats, item.price), (120000, 14, 40000))
        self.assertFalse(self.category.is_published)
        self.assertTrue(self.event.ticket_categories.get(name="Fellow").is_published)
        self.assertRedirects(self.client.post(edit, {"publication": "unpublish"}), manage("programme"))
        self.event.refresh_from_db()
        self.assertFalse(self.event.is_published)

    def test_invalid_event_and_foreign_category_are_atomic(self):
        other = Seminar.objects.create(title="Other", date=self.event.date)
        unrelated = TicketCategory.objects.create(seminar=other, price=500)
        for invalid in ({"categories-0-available_seats": 6}, {"categories-0-id": unrelated.pk},
                        {"categories-1-id": unrelated.pk}, {"categories-1-price": -3},
                        {"registration_closes_at": "2031-03-15T09:00"}, {"end_date": "2030-01-01T12:00"}):
            with self.subTest(invalid=invalid):
                response = self.client.post(manage("programme", self.event.pk), {**self.event_data(), **invalid})
                self.assertContains(response, "errorlist")
                self.assertEqual(TicketCategory.objects.count(), 2)
                self.event.refresh_from_db()
                self.assertEqual(self.event.title, "Research forum")
                unrelated.refresh_from_db()
                self.assertEqual(unrelated.price, 500)

    def test_sponsor_media_and_publication(self):
        data = {"name": "Test partner", "category": "Medium", "display_order": 4,
                "is_published": "on", "youtube_video_id": "abcdefghijk"}
        url = manage("sponsors", "new")
        self.assertContains(self.client.post(url, {**data, "image": SimpleUploadedFile("x.png", b"bad")}), "errorlist")
        self.assertFalse(Sponsor.objects.exists())
        self.assertRedirects(self.client.post(url, {**data, "image": photo(), "banner": photo("banner.jpg")}),
                             manage("sponsors"))
        record = Sponsor.objects.get()
        self.assertContains(self.client.get("/"), "Gold")
        for value in (record.image.url, record.banner.url, "abcdefghijk"):
            self.assertContains(self.client.get("/"), value)
        self.client.post(manage("sponsors", record.pk), {"publication": "unpublish"})
        self.assertNotContains(self.client.get("/"), record.image.url)
        self.assertTrue(record.image.storage.exists(record.image.name))

    def test_content_groups_are_scoped_and_validate(self):
        for group in CONTENT_GROUPS:
            response = self.client.get(self.website + "?edit=" + group)
            self.assertFalse(response.context["form"].is_bound)
            self.assertFalse(response.context["form"].errors)
        self.assertFalse(WebsiteContent.objects.exists())
        self.client.post(self.website + "?edit=hero", {"hero_description": "New message", "show_faculty": ""})
        self.client.post(self.website + "?edit=venue", {"venue_name": "Test venue", "venue_image": photo()})
        self.client.post(self.website + "?edit=booklet", {"show_booklet": "on", "booklet_url": "https://example.test/book"})
        response = self.client.post(self.website + "?edit=countdown", {"countdown_mode": "custom"})
        self.assertContains(response, "Set a target")
        page = WebsiteContent.objects.get()
        self.assertTrue(page.show_faculty)
        self.assertEqual(page.countdown_mode, "automatic")
        for value in ("New message", "Test venue", page.venue_image.url, "https://example.test/book"):
            self.assertContains(self.client.get("/"), value)
        self.assertEqual(self.client.get(self.website + "?edit=branding").status_code, 404)

    def test_people_and_contacts_follow_website_selection(self):
        for section, fields in (
            ("faculty", {"name": "Dr Research", "topic": "Academic topic", "image": photo()}),
            ("speeches", {"name": "Dr Welcome", "title": "Chair", "quote": "Our quote",
                          "speech": "Complete speech", "image": photo()}),
            ("phones", {"name": "Registration", "number": "628110001234"}),
            ("emails", {"name": "Programme", "email": "committee@example.test"}),
        ):
            response = self.client.post(manage(section, "new"), {
                "display_order": 1, "is_published": "on", "selected": "on", **fields,
            })
            self.assertRedirects(response, manage(section))
        for value in ("Academic topic", "Our quote", "628110001234", "committee@example.test"):
            self.assertContains(self.client.get("/"), value)
        page = WebsiteContent.objects.get()
        self.assertEqual(page.faculties.get(), SymposiumFaculty.objects.get())
        self.assertEqual(page.welcoming.get(), WelcomingSpeech.objects.get())
        speech = page.welcoming.get()
        self.assertRedirects(self.client.post(manage("speeches", speech.pk), {
            "name": speech.name, "title": speech.title, "quote": speech.quote, "speech": speech.speech,
            "display_order": 1, "is_published": "on",
        }), manage("speeches"))
        self.assertNotContains(self.client.get("/"), "Our quote")
        self.assertContains(self.client.get("/"), "Academic topic")
        self.assertContains(self.client.get(manage("faculty", "new")), "Show on homepage")

    def test_retired_fields_are_preserved(self):
        Seminar.objects.filter(pk=self.event.pk).update(is_published=True)
        page = WebsiteContent.objects.create(symposium_details="Legacy text", flyer_image="legacy.jpg",
                                             workshop_details="Archived workshop")
        self.assertEqual(self.client.get(self.website + "?edit=people").status_code, 404)
        self.client.post(self.website + "?edit=symposium", {
            "symposium_intro": "Current intro", "symposium_details": "", "flyer_image-clear": "on",
        })
        self.client.post(self.website + "?edit=workshops", {"workshop_intro": "Workshop intro"})
        page.refresh_from_db()
        self.assertEqual(page.symposium_details, "Legacy text")
        self.assertEqual(page.flyer_image.name, "legacy.jpg")
        self.assertEqual(page.workshop_details, "Archived workshop")
        self.assertContains(self.client.get("/"), "Current intro")

    def test_admin_individual_homepage_selection(self):
        self.staff.is_superuser = True
        self.staff.save()
        for model, relation, data in (
            (SymposiumFaculty, "faculties", {"name": "Faculty member"}),
            (WelcomingSpeech, "welcoming", {"name": "Chair", "title": "Chairperson", "speech": "Address"}),
        ):
            record = model.objects.create(**data, is_published=True, image="portrait.jpg")
            url = reverse(f"admin:tickets_{model._meta.model_name}_change", args=[record.pk])
            self.assertContains(self.client.get(url), "Show on homepage")
            for selected in (True, False):
                payload = {**data, "display_order": 1, "is_published": "on"}
                if selected:
                    payload["selected"] = "on"
                self.assertEqual(self.client.post(url, payload).status_code, 302)
                self.assertEqual(getattr(WebsiteContent.objects.get(), relation).filter(pk=record.pk).exists(), selected)


class CompetitionContentTests(TestCase):
    def setUp(self):
        self.client.force_login(participant("editor", staff=True))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        media = self.settings(MEDIA_ROOT=folder.name)
        media.enable()
        self.addCleanup(media.disable)

    def test_dashboard_and_shared_document_lifecycle(self):
        dashboard = self.client.get(reverse("scicom_dashboard"))
        for section in ("guidelines", "gallery"):
            self.assertContains(dashboard, manage(section))
        data = {"rule_name": "Instructions", "rule_description": "First edition"}
        self.assertRedirects(self.client.post(manage("guidelines", "new"), {
            **data, "pdf_file": SimpleUploadedFile("rules.pdf", b"%PDF-1.4"),
        }), manage("guidelines"))
        rule = scicom_rules.objects.get()
        original = rule.pdf_file
        url = manage("guidelines", rule.pk)
        for path in (url, manage("guidelines")):
            page = self.client.get(path)
            self.assertContains(page, 'href="' + original.url + '"')
            self.assertContains(page, "rules.pdf")
        data.update(rule_name="Presentation template", rule_description="Updated instructions")
        self.assertRedirects(self.client.post(url, data), manage("guidelines"))
        rule.refresh_from_db()
        self.assertEqual(rule.pdf_file.name, original.name)
        invalid = self.client.post(url, {**data, "pdf_file": SimpleUploadedFile("bad.html", b"bad")})
        self.assertContains(invalid, "errorlist")
        self.assertRedirects(self.client.post(url, {
            **data, "pdf_file": SimpleUploadedFile("slides.pptx", b"PK\x03\x04slides"),
        }), manage("guidelines"))
        rule.refresh_from_db()
        self.assertTrue(original.storage.exists(original.name))
        self.assertTrue(rule.pdf_file.name.endswith("slides.pptx"))
        for route in ("scicom_page", "participant_guidelines"):
            page = self.client.get(reverse(route))
            for value in (*data.values(), rule.pdf_file.url):
                self.assertContains(page, value)
            self.assertNotContains(page, original.url)
        self.assertContains(self.client.get(manage("guidelines")), "Confirm removal")
        self.assertEqual(self.client.post(url, {"confirm_remove": "wrong"}).status_code, 404)
        self.assertTrue(scicom_rules.objects.filter(pk=rule.pk).exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(url, {"confirm_remove": rule.pk}), manage("guidelines"))
        self.assertFalse(rule.pdf_file.storage.exists(rule.pdf_file.name))
        for route in ("scicom_page", "participant_guidelines"):
            self.assertNotContains(self.client.get(reverse(route)), "Updated instructions")

    def test_removal_keeps_shared_file(self):
        first = scicom_rules.objects.create(rule_name="First", pdf_file=SimpleUploadedFile("shared.pdf", b"PDF"))
        second = scicom_rules.objects.create(rule_name="Second", pdf_file=first.pdf_file.name)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(manage("guidelines", first.pk), {"confirm_remove": first.pk})
        self.assertEqual(scicom_rules.objects.get(), second)
        self.assertTrue(second.pdf_file.storage.exists(second.pdf_file.name))

    def test_gallery_scope_and_public_only_rendering(self):
        other = ImageForPage.objects.create(category=ImageForPage.WORKSHOP, image=photo("workshop.jpg"))
        self.assertNotContains(self.client.get(manage("gallery")), other.image.url)
        url = manage("gallery", other.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        for payload in ({"image": photo()}, {"confirm_remove": other.pk}):
            self.assertEqual(self.client.post(url, payload).status_code, 404)
        new = manage("gallery", "new")
        self.assertContains(self.client.post(new, {"image": SimpleUploadedFile("bad.jpg", b"bad")}), "errorlist")
        self.assertRedirects(self.client.post(new, {"image": photo(), "category": "Workshop"}), manage("gallery"))
        poster = ImageForPage.objects.get(category=ImageForPage.SCICOM)
        url = manage("gallery", poster.pk)
        self.assertContains(self.client.post(url, {}), "errorlist")
        self.assertRedirects(self.client.post(url, {"image": photo("updated.jpg")}), manage("gallery"))
        poster.refresh_from_db()
        self.assertTrue(poster.image.name.endswith("updated.jpg"))
        self.assertContains(self.client.get(reverse("scicom_page")), poster.image.url)
        self.assertNotContains(self.client.get(reverse("participant_guidelines")), poster.image.url)
        self.assertRedirects(self.client.post(url, {"confirm_remove": poster.pk}), manage("gallery"))
        self.assertEqual(ImageForPage.objects.get(), other)
        self.assertNotContains(self.client.get(reverse("scicom_page")), poster.image.url)
