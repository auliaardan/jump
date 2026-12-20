from datetime import timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .models import DiscountCode, Order, PaymentProof, Seminar, TicketCategory
from .tests import participant


class InvoiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.buyer = participant("buyer")
        cls.other = participant("other")
        cls.staff = participant("reviewer", staff=True)
        now = timezone.now()
        cls.discount = DiscountCode.objects.create(
            code="EARLY", discount_percentage=10, usage_limit=1,
            valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1),
        )
        cls.categories = []
        for kind in [Seminar.SEMINAR, Seminar.WORKSHOP]:
            event = Seminar.objects.create(is_published=True, title=kind, category=kind, date=now + timedelta(days=1))
            cls.categories.append(TicketCategory.objects.create(is_published=True, seminar=event, price=50000, available_seats=5))

    def setUp(self):
        self.client.force_login(self.buyer)
        for category in self.categories:
            self.client.post(reverse("add_to_cart", args=[category.seminar_id]), {
                "ticket_category_id": category.pk, "quantity": 2,
            })
        self.client.post(reverse("checkout"), {"discount_code_form": "True", "discount_code_name": "EARLY"})
        self.order = Order.objects.get()
        self.invoice = reverse("invoice", args=[self.order.pk])
        self.upload = reverse("upload_order_document", args=[self.order.pk])
        self.cancel = reverse("cancel_invoice", args=[self.order.pk])
        self.confirm = reverse("confirm_order", args=[self.order.pk])

    def submit(self, kind, name="review.pdf"):
        return self.client.post(self.upload, {
            "document_type": kind, "proof": SimpleUploadedFile(name, b"%PDF-1.4 test"),
        })

    def assert_booked(self, quantity):
        for category in self.categories:
            category.refresh_from_db()
            self.assertEqual((category.booked_seats, category.reserved_seats), (quantity, 0))

    def test_invoice_discount_and_cancellation_are_stable_on_retry(self):
        TicketCategory.objects.update(price=1)
        self.discount.discount_percentage = 80
        self.discount.save()
        self.assertContains(self.client.get(reverse("order_history")), self.invoice)
        download = self.client.get(self.invoice, {"download": 1})
        self.assertIn("attachment", download["Content-Disposition"])
        for text in ["Rp 200.000", "Rp 20.000", "Rp 180.000", "Workshop", "Seminar"]:
            self.assertContains(download, text)
        for _ in range(2):
            self.assertRedirects(self.client.post(self.cancel), self.invoice)
            self.assert_booked(0)
        self.discount.refresh_from_db()
        self.assertEqual(self.discount.used_count, 0)
        self.assertContains(self.client.get(self.invoice), "Cancelled")
        self.submit("payment")
        self.assertFalse(PaymentProof.objects.exists())
        self.client.force_login(self.staff)
        self.client.post(self.confirm)
        self.assertFalse(self.order.tickets.exists())

    def test_guarantee_review_issues_tickets_and_records_zero_receipts(self):
        self.client.force_login(self.staff)
        self.client.post(self.confirm)
        self.assertFalse(self.order.tickets.exists())
        self.client.force_login(self.buyer)
        self.assertContains(self.submit("guarantee", "bad.exe"), "not allowed")
        self.assertFalse(PaymentProof.objects.exists())
        self.submit("guarantee")
        self.submit("payment")
        proof = self.order.paymentproof_set.get()
        self.assertEqual((proof.document_type, proof.price_paid), ("guarantee", 0))
        self.assertEqual(Order.objects.count(), 1)
        self.assert_booked(2)
        self.assertFalse(mail.outbox)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("committee_orders")), "Guarantee letter")
        self.client.post(self.confirm, {"document_id": proof.pk + 1})
        self.assertFalse(self.order.tickets.exists())
        for _ in range(2):
            self.client.post(self.confirm, {"document_id": proof.pk})
        self.assertEqual(self.order.tickets.exclude(qr_image="").count(), 4)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.client.get(reverse("committee_orders")).context["proof_total"], 0)
        for url in [reverse("export_orders"), reverse("export_orders_for_seminar", args=[self.categories[0].seminar_id])]:
            sheet = load_workbook(BytesIO(self.client.get(url).content)).active
            self.assertEqual([v.value for v in sheet[2]][12:], [0, 180000, "Guarantee letter", "Confirmed"])
        self.client.force_login(self.buyer)
        self.client.post(self.cancel)
        self.assert_booked(2)
        self.assertContains(self.client.get(self.invoice), "Approved · payment outstanding")

    def test_payment_review_and_private_delivery(self):
        self.submit("payment")
        proof = self.order.paymentproof_set.get()
        self.assertEqual(proof.price_paid, 180000)
        self.assertFalse((Path(settings.MEDIA_ROOT) / proof.proof.name).exists())
        self.assertEqual(self.client.get(settings.MEDIA_URL + proof.proof.name).status_code, 404)
        self.client.post(self.cancel)
        self.assert_booked(2)
        private_urls = [self.invoice, self.invoice + "?download=1", proof.proof.url]
        self.client.logout()
        for url in private_urls:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.other)
        for url in private_urls:
            self.assertEqual(self.client.get(url).status_code, 404)
        for url in [self.upload, self.cancel]:
            self.assertEqual(self.client.post(url).status_code, 404)
        for viewer in [self.buyer, self.staff]:
            self.client.force_login(viewer)
            self.assertEqual(self.client.get(self.invoice).status_code, 200)
            response = self.client.get(proof.proof.url)
            self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4 test")
            self.assertIn("no-store", response["Cache-Control"])
        self.client.post(self.confirm, {"document_id": proof.pk})
        self.assertEqual(self.client.get(reverse("committee_orders")).context["proof_total"], 180000)
        self.assert_booked(2)

    def test_invoice_changes_require_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.buyer)
        for url in [self.upload, self.cancel]:
            self.assertEqual(client.get(url).status_code, 405)
            self.assertEqual(client.post(url).status_code, 403)
        self.assert_booked(2)
