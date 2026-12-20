from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import is_scicom_media_submission_open, is_scicom_presentation_submission_open
from .models import (
    AcceptedAbstractSubmission, Cart, CartItem, Order, OrderItem, PaymentProof,
    SciComSettings, SciComSubmission, Seminar, Ticket, TicketCategory,
)


def participant(name, *, staff=False):
    return get_user_model().objects.create_user(
        username=name, email=f"{name}@example.test", is_staff=staff,
        nama_lengkap=f"Test {name}", nik="0000000000000001",
        institution="Test Hospital", Nomor_telpon="08000000001",
    )


class ParticipantTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.buyer = participant("buyer")
        cls.other = participant("other")

    def setUp(self):
        self.client.force_login(self.buyer)


class BookingTests(ParticipantTests):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.staff = participant("committee", staff=True)
        cls.workshop = Seminar.objects.create(
            is_published=True, title="Workshop", date=timezone.now() + timedelta(days=7), category=Seminar.WORKSHOP,
        )
        cls.student = TicketCategory.objects.create(
            is_published=True, seminar=cls.workshop, name="Student", price=Decimal("100000"), available_seats=5,
        )
        cls.regular = TicketCategory.objects.create(
            is_published=True, seminar=cls.workshop, name="Regular", price=Decimal("250000"), available_seats=2,
        )

    def add(self, quantity, category=None):
        return self.client.post(reverse("add_to_cart", args=[self.workshop.pk]), {
            "ticket_category_id": (category or self.student).pk, "quantity": quantity,
        })

    def assert_inventory(self, reserved, booked=0):
        self.student.refresh_from_db()
        self.assertEqual(self.student.reserved_seats, reserved)
        self.assertEqual(self.student.booked_seats, booked)
        self.assertEqual(self.student.remaining_seats, 5 - reserved - booked)

    def test_workshop_categories_have_independent_prices_and_seats(self):
        self.assertTrue(self.add(2).json()["success"])
        self.assertTrue(self.add(1, self.regular).json()["success"])
        cart = Cart.objects.get(user=self.buyer)
        self.assertEqual(cart.cartitem_set.get(ticket_category=self.student).total_price(), Decimal("200000"))
        self.assertEqual(cart.cartitem_set.get(ticket_category=self.regular).total_price(), Decimal("250000"))
        self.assert_inventory(2)
        self.regular.refresh_from_db()
        self.assertEqual(self.regular.remaining_seats, 1)
        self.assertEqual(self.workshop.total_available_seats, 7)
        self.assertEqual(self.workshop.total_remaining_seats, 4)

    def test_quantity_changes_reserve_only_the_difference(self):
        self.add(1)
        self.add(3)
        item = CartItem.objects.get(cart__user=self.buyer)
        self.assertEqual(item.quantity, 4)
        self.assert_inventory(4)
        item.quantity = 2
        item.save()
        self.assert_inventory(2)

    def test_remove_releases_reservation(self):
        self.add(2)
        item = CartItem.objects.get()
        response = self.client.post(reverse("remove_from_cart", args=[item.pk]))
        self.assertRedirects(response, reverse("cart_detail"), fetch_redirect_response=False)
        self.assertFalse(CartItem.objects.exists())
        self.assert_inventory(0)

    def test_cannot_remove_another_participants_item(self):
        self.add(2)
        item = CartItem.objects.get()
        self.client.force_login(self.other)
        self.client.post(reverse("remove_from_cart", args=[item.pk]))
        self.assertTrue(CartItem.objects.filter(pk=item.pk, quantity=2).exists())
        self.assert_inventory(2)

    def test_excess_quantity_does_not_change_existing_item(self):
        self.add(2)
        self.assertFalse(self.add(4).json()["success"])
        self.assertEqual(CartItem.objects.get().quantity, 2)
        self.assert_inventory(2)

    def test_sold_out_category_leaves_no_cart_item(self):
        self.add(5)
        self.client.force_login(self.other)
        self.assertFalse(self.add(1).json()["success"])
        self.assert_inventory(5)
        self.assertFalse(CartItem.objects.filter(cart__user=self.other).exists())

    def assert_rejected(self, quantity, category=None):
        response = self.add(quantity, category)
        if response.status_code == 200:
            self.assertFalse(response.json()["success"])
        else:
            self.assertIn(response.status_code, (400, 404))
        self.assertFalse(CartItem.objects.exists())
        self.assert_inventory(0)

    def test_zero_quantity_is_rejected(self):
        self.assert_rejected(0)

    def test_negative_quantity_is_rejected(self):
        self.assert_rejected(-1)

    def test_malformed_quantity_is_rejected(self):
        self.assert_rejected("invalid")

    def test_category_must_belong_to_requested_workshop(self):
        another = Seminar.objects.create(is_published=True, title="Another seminar", date=timezone.now())
        category = TicketCategory.objects.create(is_published=True, seminar=another, available_seats=2)
        self.assert_rejected(1, category)
        category.refresh_from_db()
        self.assertEqual(category.reserved_seats, 0)

    def checkout(self):
        response = self.client.post(reverse("checkout"), {"final_total": "1"})
        order = Order.objects.get(user=self.buyer)
        self.assertRedirects(response, reverse("invoice", args=[order.pk]))
        return order

    def test_checkout_creates_invoice_before_requesting_proof(self):
        self.add(2)
        order = self.checkout()
        self.client.post(reverse("checkout"))
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(order.invoice_total, 200000)
        self.assertFalse(PaymentProof.objects.exists())
        self.assertFalse(CartItem.objects.exists())
        self.assert_inventory(0, booked=2)
        self.assertFalse(mail.outbox)

    def test_checkout_uses_server_total_and_snapshots_prices(self):
        self.add(2)
        self.add(1, self.regular)
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.user, self.buyer)
        self.assertFalse(order.is_confirmed)
        self.assertCountEqual(order.seminars, [self.workshop])
        self.assertCountEqual(
            order.orderitem_set.values_list("ticket_category_id", "quantity", "price"),
            [(self.student.pk, 2, Decimal("100000")), (self.regular.pk, 1, Decimal("250000"))],
        )
        self.client.post(reverse("upload_order_document", args=[order.pk]), {
            "document_type": "payment",
            "proof": SimpleUploadedFile("receipt.pdf", b"%PDF-1.4", "application/pdf"),
            "price_paid": 1,
        })
        proof = PaymentProof.objects.get(order=order)
        self.assertEqual(proof.price_paid, Decimal("450000"))
        self.assertTrue(proof.proof.storage.exists(proof.proof.name))
        self.assertFalse(CartItem.objects.exists())
        self.assert_inventory(0, booked=2)
        self.regular.refresh_from_db()
        self.assertEqual((self.regular.reserved_seats, self.regular.booked_seats), (0, 1))
        self.assertFalse(Ticket.objects.exists())
        self.assertEqual([message.to for message in mail.outbox], [[self.buyer.email]])

    def test_checkout_preserves_other_buyers_reservation(self):
        self.client.force_login(self.other)
        self.add(3)
        self.client.force_login(self.buyer)
        self.add(2)
        self.assert_inventory(5)
        self.checkout()
        self.assertEqual(CartItem.objects.get(cart__user=self.other).quantity, 3)
        self.assert_inventory(3, booked=2)

    def test_history_only_shows_own_orders(self):
        own = Order.objects.create(user=self.buyer)
        Order.objects.create(user=self.other)
        response = self.client.get(reverse("order_history"))
        self.assertEqual(list(response.context["orders"]), [own])

    def test_staff_dashboards(self):
        for name in ("admin_dashboard", "scicom_dashboard", "attendance_dashboard"):
            with self.subTest(view=name):
                url = reverse(name)
                self.client.logout()
                for user in (None, self.buyer):
                    if user:
                        self.client.force_login(user)
                    self.assertRedirects(
                        self.client.get(url), f"{reverse('admin:login')}?next={url}",
                        fetch_redirect_response=False,
                    )
                self.client.force_login(self.staff)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_staff_confirmation_generates_one_qr_per_seat_even_on_retry(self):
        order = Order.objects.create(user=self.buyer)
        item = OrderItem.objects.create(
            order=order, ticket_category=self.student, quantity=2, price=self.student.price,
        )
        url = reverse("confirm_order", args=[order.pk])
        response = self.client.post(url)
        self.assertRedirects(response, f"{reverse('admin:login')}?next={url}", fetch_redirect_response=False)
        self.assertFalse(mail.outbox)
        order.refresh_from_db()
        self.assertFalse(order.is_confirmed)
        self.assertFalse(Ticket.objects.exists())
        self.client.force_login(self.staff)
        self.client.post(url)
        order.refresh_from_db()
        self.assertTrue(order.is_confirmed)
        confirmed_at = order.confirmation_date
        self.assertIsNotNone(confirmed_at)
        tickets = list(item.tickets.all())
        self.assertEqual(len(tickets), 2)
        for ticket in tickets:
            self.assertEqual(ticket.order, order)
            with Image.open(ticket.qr_image) as image:
                self.assertEqual(image.format, "PNG")
                image.verify()
            self.assertIn(ticket.get_absolute_url(), mail.outbox[0].body)
        self.assertEqual([message.to for message in mail.outbox], [[self.buyer.email]])
        self.client.post(url)
        order.refresh_from_db()
        self.assertEqual(order.confirmation_date, confirmed_at)
        self.assertCountEqual(Ticket.objects.all(), tickets)
        self.assertEqual([message.to for message in mail.outbox], [[self.buyer.email]])


class CompetitionTests(ParticipantTests):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.deadline = timezone.now() + timedelta(days=1)
        cls.settings_row = SciComSettings.objects.create(
            pk=1, accepting_new_submissions=True, accepting_presentation_submissions=True,
            new_submission_deadline=cls.deadline, presentation_submission_deadline=cls.deadline,
        )

    def submit_media(self, kind):
        return self.client.post(reverse("create_submission"), {
            "submission_type": kind,
            "address": "Jakarta",
            "occupation": SciComSubmission.RESIDENT,
            f"{kind}_title": "Test entry",
            f"{kind}_authors": self.buyer.nama_lengkap,
            f"link_{kind}": f"https://example.test/{kind}",
        })

    def abstract(self, owner, accepted=True):
        return SciComSubmission.objects.create(
            user=owner, submission_type=SciComSubmission.ABSTRACT, is_accepted=accepted,
            abstract_title="Test abstract", abstract_authors=owner.nama_lengkap,
            abstract_text="Example text", paper_type=SciComSubmission.CASE_REPORT,
        )

    def present(self, abstract):
        return self.client.post(reverse("submit_accepted_abstract"), {
            "abstract": abstract.pk, "ppt_link": "https://example.test/slides",
        })

    def test_open_media_types_and_confirmation_email(self):
        for kind in (SciComSubmission.VIDEO, SciComSubmission.FLYER):
            with self.subTest(kind=kind):
                response = self.submit_media(kind)
                self.assertRedirects(response, reverse("seminar_list"), fetch_redirect_response=False)
                entry = SciComSubmission.objects.get(user=self.buyer, submission_type=kind)
                self.assertTrue(entry.confirmation_email_sent)
        self.assertEqual([message.to for message in mail.outbox], [[self.buyer.email]] * 2)

    def test_media_switch_does_not_block_accepted_presentations(self):
        self.settings_row.accepting_new_submissions = False
        self.settings_row.save()
        self.assertRedirects(self.submit_media("video"), reverse("scicom_page"), fetch_redirect_response=False)
        self.assertFalse(SciComSubmission.objects.exists())
        abstract = self.abstract(self.buyer)
        self.present(abstract)
        self.assertEqual(AcceptedAbstractSubmission.objects.get(user=self.buyer).abstract, abstract)

    def test_presentation_switch_does_not_block_media(self):
        self.settings_row.accepting_presentation_submissions = False
        self.settings_row.save()
        response = self.present(self.abstract(self.buyer))
        self.assertRedirects(response, reverse("scicom_page"), fetch_redirect_response=False)
        self.assertFalse(AcceptedAbstractSubmission.objects.exists())
        self.submit_media("flyer")
        self.assertTrue(SciComSubmission.objects.filter(user=self.buyer, submission_type="flyer").exists())

    def test_deadlines_are_independent_and_exclusive(self):
        self.settings_row.presentation_submission_deadline = self.deadline + timedelta(hours=1)
        self.settings_row.save()
        with patch("tickets.forms.timezone.now", return_value=self.deadline):
            self.assertFalse(is_scicom_media_submission_open())
            self.assertTrue(is_scicom_presentation_submission_open())
        with patch("tickets.forms.timezone.now", return_value=self.settings_row.presentation_submission_deadline):
            self.assertFalse(is_scicom_presentation_submission_open())

    def test_expired_deadlines_reject_posts_despite_enabled_switches(self):
        past = timezone.now() - timedelta(days=1)
        self.settings_row.new_submission_deadline = past
        self.settings_row.presentation_submission_deadline = past
        self.settings_row.save()
        abstract = self.abstract(self.buyer)
        for response in (self.submit_media("video"), self.present(abstract)):
            self.assertRedirects(response, reverse("scicom_page"), fetch_redirect_response=False)
        self.assertEqual(SciComSubmission.objects.count(), 1)
        self.assertFalse(AcceptedAbstractSubmission.objects.exists())

    def test_presentation_choices_only_include_own_accepted_abstracts(self):
        own = self.abstract(self.buyer)
        self.abstract(self.other)
        self.abstract(self.buyer, accepted=False)
        response = self.client.get(reverse("submit_accepted_abstract"))
        self.assertEqual(list(response.context["form"].fields["abstract"].queryset), [own])

    def test_presentation_rejects_another_users_accepted_abstract(self):
        self.present(self.abstract(self.other))
        self.assertFalse(AcceptedAbstractSubmission.objects.exists())

    def test_presentation_rejects_unaccepted_abstract(self):
        self.present(self.abstract(self.buyer, accepted=False))
        self.assertFalse(AcceptedAbstractSubmission.objects.exists())
