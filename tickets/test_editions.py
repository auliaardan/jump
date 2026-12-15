from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    ConferenceEdition, ConferenceSiteSettings, Order, OrderItem, SciComSubmission,
    Seminar, Ticket, TicketCategory,
)
from .tests import participant


class EditionTests(TestCase):
    def test_draft_defaults_and_partial_dates(self):
        draft = ConferenceEdition.objects.create(year=2027, name="JUMP")
        self.assertFalse(draft.is_published)
        self.assertIsNone(draft.start_date)
        self.assertIsNone(draft.end_date)
        self.assertFalse(draft.logo or draft.hero_artwork or draft.booklet_url)
        self.assertEqual((draft.venue_name, draft.venue_address), ("", ""))
        draft.start_date = date(2027, 5, 1)
        draft.save()
        draft.end_date = draft.start_date
        draft.booklet_url = "https://example.test/booklet"
        draft.save()

    def test_invalid_metadata(self):
        for invalid in (
            {"year": 999}, {"year": 10000}, {"name": ""}, {"name": "   "},
            {"start_date": date(2027, 5, 2), "end_date": date(2027, 5, 1)},
            {"booklet_url": "invalid"}, {"start_date": "unknown", "end_date": date(2027, 5, 1)},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                ConferenceEdition.objects.create(**({"year": 2027, "name": "JUMP"} | invalid))

    def test_unique_year_and_ordering(self):
        for year in (2027, 2026, 2028):
            edition = ConferenceEdition.objects.create(year=year, name="JUMP")
            self.assertEqual(str(edition), f"JUMP ({year})")
        self.assertEqual(list(ConferenceEdition.objects.values_list("year", flat=True)), [2028, 2027, 2026])
        with self.assertRaises(ValidationError):
            ConferenceEdition.objects.create(year=2027, name="Duplicate")

    def test_public_home_without_editions(self):
        self.assertContains(self.client.get(reverse("seminar_list")), 'id="waves"')
        self.assertFalse(ConferenceEdition.objects.exists())
        self.assertIsNone(ConferenceSiteSettings.load().active_edition_id)

    def test_singleton_cannot_be_replaced_or_removed(self):
        config = ConferenceSiteSettings.load()
        for operation in (
            lambda: ConferenceSiteSettings.objects.create(pk=2),
            lambda: ConferenceSiteSettings.objects.create(),
            lambda: ConferenceSiteSettings.objects.bulk_create([ConferenceSiteSettings(pk=2)]),
            lambda: ConferenceSiteSettings.objects.update(id=2),
            config.delete, ConferenceSiteSettings.objects.all().delete,
        ):
            with self.assertRaises(ValidationError):
                operation()
        self.assertEqual(list(ConferenceSiteSettings.objects.values_list("pk", flat=True)), [1])

    def test_database_rejects_second_identity(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ConferenceSiteSettings._base_manager.bulk_create([ConferenceSiteSettings(pk=2)])


class ActivationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.current = ConferenceEdition.objects.create(year=2026, name="Current", is_published=True)
        cls.draft = ConferenceEdition.objects.create(year=2027, name="Draft")

    def test_missing_and_unpublished_targets_leave_current_intact(self):
        ConferenceSiteSettings.activate(self.current.pk)
        with self.assertRaises(ConferenceEdition.DoesNotExist):
            ConferenceSiteSettings.activate(99999)
        with self.assertRaises(ValidationError):
            ConferenceSiteSettings.activate(self.draft.pk)
        config = ConferenceSiteSettings.load()
        config.active_edition = self.draft
        with self.assertRaises(ValidationError):
            config.save()
        with self.assertRaises(ValidationError):
            ConferenceSiteSettings.objects.update(active_edition=self.draft)
        self.assertEqual(ConferenceSiteSettings.load().active_edition, self.current)

    def test_active_edition_protected_until_switch(self):
        ConferenceSiteSettings.activate(self.current.pk)
        with self.assertRaises(ProtectedError):
            self.current.delete()
        self.current.is_published = False
        with self.assertRaises(ValidationError):
            self.current.save(update_fields=["is_published"])
        with self.assertRaises(ValidationError):
            ConferenceEdition.objects.filter(pk=self.current.pk).update(is_published=False)
        with self.assertRaises(ValidationError):
            ConferenceEdition.objects.bulk_create(
                [self.current], update_conflicts=True, update_fields=["is_published"], unique_fields=["year"],
            )
        self.draft.is_published = True
        self.draft.save()
        ConferenceSiteSettings.activate(self.draft.pk)
        self.current.save()
        self.current.refresh_from_db()
        self.assertFalse(self.current.is_published)

    def test_switch_preserves_editions_bookings_and_submissions(self):
        user = participant("historical")
        seminar = Seminar.objects.create(title="Workshop", category=Seminar.WORKSHOP, date=timezone.now())
        category = TicketCategory.objects.create(seminar=seminar, price=12000, booked_seats=1)
        order = Order.objects.create(user=user, is_confirmed=True)
        item = OrderItem.objects.create(order=order, ticket_category=category, price=12000)
        Ticket.objects.create(order=order, order_item=item)
        SciComSubmission.objects.create(
            user=user, submission_type="video", video_title="Study", video_authors="Author",
            link_video="https://drive.google.com/example",
        )
        future = ConferenceEdition.objects.create(year=2028, name="Future", is_published=True)

        def snapshot():
            models = (ConferenceEdition, Seminar, TicketCategory, Order, OrderItem, Ticket, SciComSubmission)
            return {model: list(model.objects.order_by("pk").values()) for model in models}

        before = snapshot()
        for edition in (self.current, future, future):
            ConferenceSiteSettings.activate(edition.pk)
            self.assertEqual(ConferenceSiteSettings.load().active_edition, edition)
            self.assertEqual(ConferenceSiteSettings.objects.count(), 1)
            self.assertEqual(snapshot(), before)
