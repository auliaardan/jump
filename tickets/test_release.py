import json
import re
from datetime import timedelta
from unittest.mock import patch
from xml.etree import ElementTree

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import CartItem, DiscountCode, Order, PaymentMethod, Seminar, TicketCategory
from .tests import participant


class PublicProgrammeTests(TestCase):
    def setUp(self):
        self.start = timezone.now() + timedelta(days=1)
        self.event = Seminar.objects.create(
            title="Draft clinical lab", date=self.start, category=Seminar.WORKSHOP,
        )
        self.ticket = TicketCategory.objects.create(
            seminar=self.event, name="Clinical registration", price=150000, available_seats=6, is_published=True,
        )
        self.url = reverse("seminar_detail", args=[self.event.pk])
        self.add_url = reverse("add_to_cart", args=[self.event.pk])

    def test_draft_excluded_from_all_public_routes_and_booking(self):
        for url in ("/", "/workshops/", "/registration/", "/programs/partial/?layout=workshop", "/programs/partial/"):
            self.assertNotContains(self.client.get(url), self.event.title)
        self.assertNotContains(self.client.get("/sitemap.xml"), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(participant("reader"))
        self.assertEqual(self.client.post(self.add_url, {"ticket_category_id": self.ticket.pk}).status_code, 400)
        self.assertFalse(CartItem.objects.exists())

    def test_draft_category_cannot_set_public_price_capacity_or_be_reserved(self):
        Seminar.objects.update(is_published=True)
        hidden = TicketCategory.objects.create(seminar=self.event, name="Internal only", price=2, available_seats=10)
        response = self.client.get("/registration/")
        event = response.context["workshops"][0]
        self.assertEqual(event.total_remaining_seats, 6)
        self.assertEqual(event.min_price, self.ticket.price)
        for url in ("/", "/workshops/", self.url, "/programs/partial/?layout=workshop"):
            self.assertNotContains(self.client.get(url), hidden.name)
        self.client.force_login(participant("buyer"))
        self.assertEqual(self.client.post(self.add_url, {"ticket_category_id": hidden.pk}).status_code, 400)
        self.assertFalse(CartItem.objects.exists())

    def test_cutoffs_and_stale_cart(self):
        self.client.force_login(participant("buyer"))
        opening = self.start - timedelta(hours=8)
        closing = self.start - timedelta(hours=1)
        Seminar.objects.update(is_published=True, registration_opens_at=opening, registration_closes_at=closing)
        payload = {"ticket_category_id": self.ticket.pk}
        with patch("django.utils.timezone.now", return_value=opening - timedelta(seconds=1)):
            self.assertContains(self.client.get(self.url), "Registration opens")
            self.assertEqual(self.client.post(self.add_url, payload).status_code, 400)
        with patch("django.utils.timezone.now", return_value=opening):
            self.assertTrue(self.client.post(self.add_url, payload).json()["success"])
            TicketCategory.objects.update(is_published=False)
            self.assertRedirects(self.client.post("/checkout/"), "/cart/")
            TicketCategory.objects.update(is_published=True)
            Seminar.objects.update(is_published=False)
            self.assertRedirects(self.client.post("/checkout/"), "/cart/")
            Seminar.objects.update(is_published=True)
        with patch("django.utils.timezone.now", return_value=closing):
            self.assertContains(self.client.get(self.url), "Registration closed")
            self.assertRedirects(self.client.get("/checkout/"), "/cart/")
            self.assertRedirects(self.client.post("/checkout/"), "/cart/")
            self.assertFalse(Order.objects.exists())
            self.assertEqual(CartItem.objects.count(), 1)

    def test_metadata_and_privacy(self):
        title = "Workshop </script> & discussion"
        Seminar.objects.update(title=title, is_published=True)
        data = self.client.get(self.url).content.decode()
        self.assertEqual(json.loads(re.search(r'application/ld\+json">(.*?)</script>', data)[1])["name"], title)
        root = ElementTree.fromstring(self.client.get("/sitemap.xml").content)
        urls = [item[0].text for item in root]
        self.assertIn("https://testserver" + self.url, urls)
        self.assertNotIn("https://testserver/cart/", urls)
        self.assertContains(self.client.get("/robots.txt"), "https://testserver/sitemap.xml")
        self.assertContains(self.client.get("/privacy/"), "identification number")
        page = self.client.get("/registration/?search=x")
        self.assertContains(page, 'rel="canonical" href="https://testserver/registration/"')
        self.assertContains(page, "favicon.svg?v=2027")
        self.assertNotContains(page, "<details open>")
        self.client.force_login(participant("reader"))
        private = self.client.get("/cart/")
        self.assertIn("noindex", private["X-Robots-Tag"])
        self.assertIn("no-store", private["Cache-Control"])


class FinanceTests(TestCase):
    def setUp(self):
        self.staff = participant("editor", staff=True)
        self.buyer = participant("buyer")
        self.client.force_login(self.staff)
        self.discounts = reverse("committee_manage", args=["discounts"])
        self.payments = reverse("committee_manage", args=["payments"])

    def test_discount_validation_and_usage_history(self):
        data = {"code": "EARLY", "discount_percentage": "10", "usage_limit": "5",
                "valid_from": "2027-01-01T09:00", "valid_to": "2027-02-01T09:00"}
        new = self.discounts + "?edit=new"
        for invalid in ({"discount_percentage": "101"}, {"valid_to": data["valid_from"]}):
            self.assertEqual(self.client.post(new, {**data, **invalid}).status_code, 200)
        self.assertFalse(DiscountCode.objects.exists())
        self.assertRedirects(self.client.post(new, data), self.discounts)
        self.assertContains(self.client.post(new, data), "already exists")
        discount = DiscountCode.objects.get()
        self.assertEqual(timezone.localtime(discount.valid_from).hour, 9)
        DiscountCode.objects.update(used_count=2)
        edit = self.discounts + f"?edit={discount.pk}"
        self.assertContains(self.client.post(edit, {**data, "usage_limit": 1}), "cannot be below")
        self.assertRedirects(self.client.post(edit, {**data, "usage_limit": 2, "used_count": 0}), self.discounts)
        discount.refresh_from_db()
        self.assertEqual(discount.used_count, 2)
        self.assertEqual(discount.usage_limit, 2)

    def test_new_instructions_preserve_invoice_and_download(self):
        self.assertRedirects(self.client.post(self.payments + "?edit=new", {"pay_method": "Original bank"}), self.payments)
        method = PaymentMethod.objects.get()
        event = Seminar.objects.create(title="Lab", date=timezone.now() + timedelta(days=1), is_published=True)
        ticket = TicketCategory.objects.create(seminar=event, is_published=True)
        self.client.force_login(self.buyer)
        for route in (self.payments, self.discounts):
            self.assertEqual(self.client.get(route).status_code, 302)
        self.client.post(reverse("add_to_cart", args=[event.pk]), {"ticket_category_id": ticket.pk})
        self.client.post("/checkout/")
        order = Order.objects.get()
        self.client.force_login(self.staff)
        edit = self.payments + f"?edit={method.pk}"
        self.assertRedirects(self.client.post(edit, {"pay_method": "New bank"}), self.payments)
        self.assertEqual(PaymentMethod.objects.get().pay_method, "New bank")
        self.client.force_login(self.buyer)
        for params in ({}, {"download": "1"}):
            invoice = self.client.get(reverse("invoice", args=[order.pk]), params)
            self.assertContains(invoice, "Original bank")
            self.assertNotContains(invoice, "New bank")
