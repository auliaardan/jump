from datetime import timedelta

from django.core.exceptions import ValidationError
from django.forms import modelform_factory
from django.test import TestCase
from django.utils import timezone

from .models import Cart, CartItem, Order, OrderItem, Seminar, Ticket, TicketCategory
from .tests import participant


class ProgrammeMetadataTests(TestCase):
    def setUp(self):
        self.event = Seminar.objects.create(title="Official workshop", date=timezone.now())
        self.category = TicketCategory.objects.create(seminar=self.event, available_seats=15, price=175000)

    def test_legacy_inputs_and_draft_defaults(self):
        for record in (self.event, self.category):
            record.full_clean()
            self.assertFalse(record.is_published)
            self.assertEqual(record.display_order, 0)
        self.assertEqual((self.event.short_title, self.event.subtitle), ("", ""))
        self.assertIsNone(self.event.registration_opens_at)
        self.assertIsNone(self.event.registration_closes_at)

    def test_compact_title_preserves_official_name(self):
        for short, expected in (("", self.event.title), ("   ", self.event.title), ("  Short  ", "Short")):
            self.event.short_title = short
            self.event.save()
            self.event.refresh_from_db()
            self.assertEqual(self.event.display_title, expected)
            self.assertEqual(str(self.event), "Official workshop")

    def test_optional_registration_boundaries(self):
        start = timezone.now()
        end = start + timedelta(hours=1)
        for opens, closes in ((None, None), (start, None), (None, end), (start, end)):
            self.event.registration_opens_at = opens
            self.event.registration_closes_at = closes
            self.event.full_clean()
            self.assertEqual(self.event.registration_closes_at, closes)

    def test_reversed_or_equal_windows_rejected_by_validation_and_model_form(self):
        form = modelform_factory(Seminar, fields=["registration_opens_at", "registration_closes_at"])
        opens = timezone.now().replace(microsecond=0)
        for closes in (opens, opens - timedelta(minutes=1)):
            self.event.registration_opens_at = opens
            self.event.registration_closes_at = timezone.localtime(closes)
            with self.assertRaises(ValidationError) as error:
                self.event.full_clean()
            self.assertIn("registration_closes_at", error.exception.message_dict)
            bound = form({"registration_opens_at": opens, "registration_closes_at": closes})
            self.assertIn("registration_closes_at", bound.errors)

    def test_metadata_edits_preserve_inventory_and_history(self):
        user = participant("programme")
        cart, _ = Cart.objects.get_or_create(user=user)
        CartItem.objects.create(cart=cart, ticket_category=self.category, quantity=2)
        order = Order.objects.create(user=user, is_confirmed=True)
        item = OrderItem.objects.create(order=order, ticket_category=self.category, price=95000)
        Ticket.objects.create(order=order, order_item=item)
        self.category.refresh_from_db()
        self.category.booked_seats = 1
        self.category.save()

        def snapshot():
            rows = [list(model.objects.values()) for model in (Cart, CartItem, Order, OrderItem, Ticket)]
            rows.append(TicketCategory.objects.values(
                "seminar_id", "price", "available_seats", "reserved_seats", "booked_seats",
            ).get())
            return rows

        before = snapshot()
        self.event.subtitle = "Updated"
        for published in (True, False):
            for record in (self.event, self.category):
                record.is_published = published
                record.display_order = 3
                record.save()
            self.assertEqual(snapshot(), before)
