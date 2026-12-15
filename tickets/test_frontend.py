from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    CartItem, Order, OrderItem, Seminar, Ticket, TicketCategory, WelcomingSpeech,
)
from .tests import participant


class ProgrammeTests(TestCase):
    def test_empty_home_omits_unpublished_sections(self):
        page = self.client.get(reverse("seminar_list"))
        self.assertContains(page, 'id="waves"')
        for section in ("welcome", "faculty", "venue", "contact", "sponsors", "timeline", "workshops", "symposium"):
            self.assertNotContains(page, f'id="{section}"')
        self.assertContains(page, reverse("registration"))

    def test_workshop_search_and_complete_title(self):
        title = "Long workshop title " * 8 + "with advanced techniques"
        event = Seminar.objects.create(
            category=Seminar.WORKSHOP, title=title, date=timezone.now() + timedelta(days=14),
            location="Test Hall",
        )
        Seminar.objects.filter(pk=event.pk).update(image="seminar_images/workshop.jpg")
        event.refresh_from_db()
        TicketCategory.objects.create(seminar=event, price=125000, available_seats=7)
        WelcomingSpeech.objects.create(name="Test Chair", title="Chair", speech="Welcome to our event")
        for route in ("seminar_list", "workshop_page", "registration", "timeline_page"):
            with self.subTest(route=route):
                page = self.client.get(reverse(route))
                self.assertContains(page, title)
                self.assertContains(page, reverse("seminar_detail", args=[event.pk]))
        page = self.client.get(reverse("seminar_list"))
        for text in ("Test Chair", "Test Hall", event.image.url, "Rp 125.000", "7 seats left"):
            self.assertContains(page, text)
        self.assertNotContains(self.client.get(reverse("registration"), {"search": "unrelated"}), title)

    def test_past_event_retains_details_but_is_not_for_sale(self):
        event = Seminar.objects.create(title="Previous meeting", date=timezone.now() - timedelta(days=7))
        category = TicketCategory.objects.create(seminar=event)
        self.assertNotContains(self.client.get(reverse("registration")), event.title)
        self.assertContains(self.client.get(reverse("timeline_page")), event.title)
        self.client.force_login(participant("reader"))
        self.assertContains(self.client.get(reverse("seminar_detail", args=[event.pk])), "Registration closed")
        response = self.client.post(reverse("add_to_cart", args=[event.pk]), {"ticket_category_id": category.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CartItem.objects.exists())


class ParticipantPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = participant("attendee")
        cls.event = Seminar.objects.create(title="Training", date=timezone.now() + timedelta(days=7))
        cls.category = TicketCategory.objects.create(seminar=cls.event, price=245000, available_seats=3)

    def test_cart_removal_requires_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        page = client.get(reverse("seminar_detail", args=[self.event.pk]))
        token = page.cookies["csrftoken"].value
        response = client.post(reverse("add_to_cart", args=[self.event.pk]), {
            "quantity": 2, "ticket_category_id": self.category.pk, "csrfmiddlewaretoken": token,
        })
        self.assertEqual(response.json()["remaining_seats"], 1)
        self.assertContains(client.get(reverse("cart_detail")), "Rp 490.000")
        url = reverse("remove_from_cart", args=[CartItem.objects.get().pk])
        self.assertEqual(client.get(url).status_code, 405)
        self.assertEqual(client.post(url).status_code, 403)
        self.assertTrue(CartItem.objects.exists())
        self.assertRedirects(client.post(url, {"csrfmiddlewaretoken": token}), reverse("cart_detail"))

    def test_only_owner_and_staff_can_open_ticket(self):
        order = Order.objects.create(user=self.user, is_confirmed=True)
        item = OrderItem.objects.create(order=order, ticket_category=self.category, price=self.category.price)
        ticket = Ticket.objects.create(order=order, order_item=item, qr_image="tickets/qr/example.png")
        url = ticket.get_absolute_url()
        self.client.force_login(participant("other"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("my_tickets")), url)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(url), ticket.qr_image.url)
        self.client.force_login(participant("staff", staff=True))
        self.assertContains(self.client.get(url), reverse("staff_checkin", args=[ticket.pk]))

    def test_profile_and_empty_cart(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("profile")), self.user.nama_lengkap)
        self.assertRedirects(self.client.get(reverse("checkout")), reverse("cart_detail"))

    def test_invalid_category_and_discount_requests(self):
        self.client.force_login(self.user)
        url = reverse("add_to_cart", args=[self.event.pk])
        for data in ({}, {"ticket_category_id": "invalid"}):
            self.assertEqual(self.client.post(url, data).status_code, 400)
        self.assertFalse(CartItem.objects.exists())
        response = self.client.post(reverse("apply_discount"), "{", content_type="application/json")
        self.assertEqual(response.status_code, 400)
