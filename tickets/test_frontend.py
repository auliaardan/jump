from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as format_date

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
            is_published=True, category=Seminar.WORKSHOP, title=title, date=timezone.now() + timedelta(days=14),
            location="Test Hall",
        )
        Seminar.objects.filter(pk=event.pk).update(image="seminar_images/workshop.jpg")
        event.refresh_from_db()
        TicketCategory.objects.create(is_published=True, seminar=event, price=125000, available_seats=7)
        WelcomingSpeech.objects.create(is_published=True, name="Test Chair", title="Chair", speech="Welcome to our event")
        for route in ("seminar_list", "workshop_page", "registration"):
            with self.subTest(route=route):
                page = self.client.get(reverse(route))
                self.assertContains(page, title)
                self.assertContains(page, reverse("seminar_detail", args=[event.pk]))
        page = self.client.get(reverse("seminar_list"))
        for text in ("Test Chair", "Test Hall", event.image.url, "Rp 125.000", "7 seats left"):
            self.assertContains(page, text)
        self.assertNotContains(self.client.get(reverse("registration"), {"search": "unrelated"}), title)

    def test_past_event_retains_details_but_is_not_for_sale(self):
        event = Seminar.objects.create(is_published=True, title="Previous meeting", date=timezone.now() - timedelta(days=7))
        category = TicketCategory.objects.create(is_published=True, seminar=event)
        self.assertNotContains(self.client.get(reverse("registration")), event.title)
        self.assertContains(self.client.get("/"), event.title)
        self.client.force_login(participant("reader"))
        self.assertContains(self.client.get(reverse("seminar_detail", args=[event.pk])), "Registration closed")
        response = self.client.post(reverse("add_to_cart", args=[event.pk]), {"ticket_category_id": category.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CartItem.objects.exists())


class ParticipantPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = participant("attendee")
        cls.event = Seminar.objects.create(is_published=True, title="Training", date=timezone.now() + timedelta(days=7))
        cls.category = TicketCategory.objects.create(is_published=True, seminar=cls.event, price=245000, available_seats=3)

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
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False)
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


class ProgrammePresentationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        start = timezone.now() + timedelta(days=15)
        cls.early = Seminar.objects.create(
            is_published=True, category=Seminar.WORKSHOP, title="Earlier workshop", date=start, display_order=10,
        )
        cls.featured = Seminar.objects.create(
            is_published=True, category=Seminar.WORKSHOP, title="Official scientific workshop title", short_title="Clinical skills",
            subtitle="Interpreting complex findings", date=start + timedelta(days=2), location="East Hall",
            display_order=1, registration_opens_at=start,
        )
        cls.tied = Seminar.objects.create(
            is_published=True, category=Seminar.WORKSHOP, title="Same date workshop", date=start, display_order=10,
        )
        cls.categories = [
            TicketCategory.objects.create(
                is_published=True, seminar=cls.featured, name=name, price=price, display_order=position, available_seats=4,
            )
            for name, price, position in (("Specialist", 200000, 2), ("Trainee", 150000, 1), ("Fellow", 100000, 1))
        ]

    def test_compact_labels_and_full_preview(self):
        event = self.featured
        for route in ("workshop_page", "seminar_list"):
            page = self.client.get(reverse(route))
            self.assertContains(page, f'<span class="wname">{event.short_title}</span>')
            self.assertContains(page, f'<h3>{event.title}</h3>')
            self.assertContains(page, event.subtitle)
            self.assertContains(page, format_date(timezone.localtime(event.date), "j F") + " · East Hall")
            self.assertContains(page, f'<span class="wname">{self.early.title}</span>')
        self.assertContains(page, 'id="waves"')
        fallback = self.client.get(reverse("workshop_page"), {"search": self.early.title})
        self.assertNotContains(fallback, "programme-subtitle")
        detail = self.client.get(reverse("seminar_detail", args=[event.pk]))
        self.assertContains(detail, event.title)
        self.assertContains(detail, event.subtitle)

    def test_directory_order_independent_of_calendar_and_countdown(self):
        directory = [self.featured, self.early, self.tied]
        chronological = [self.early, self.tied, self.featured]
        for route in ("seminar_list", "registration", "workshop_page"):
            page = self.client.get(reverse(route))
            self.assertEqual(page.context["workshops"], directory)
            self.assertEqual(list(page.context["events"]), chronological)
            self.assertEqual(page.context["next_event"], self.early)
        self.assertRedirects(self.client.get(reverse("timeline_page")), "/#timeline", fetch_redirect_response=False)
        timeline = self.client.get("/")
        self.assertEqual(list(timeline.context["calendar"]["events"]), chronological)

    def test_catalogues_show_and_find_compact_names(self):
        for route, params in (("registration", {}), ("seminar_catalogue_partial", {}),
                              ("seminar_catalogue_partial", {"layout": "workshop"})):
            url = reverse(route)
            page = self.client.get(url, params)
            self.assertContains(page, self.featured.subtitle)
            html = page.content.decode()
            self.assertLess(html.index(self.featured.short_title), html.index(self.early.title))
            for name in (self.featured.short_title, self.featured.title):
                result = self.client.get(url, {**params, "search": name})
                self.assertContains(result, self.featured.short_title)
                self.assertNotContains(result, self.early.title)

    def test_category_order_and_independent_minimum_price(self):
        from .forms import ManualTicketUploadForm

        specialist, trainee, fellow = self.categories
        expected = [trainee, fellow, specialist]
        detail = self.client.get(reverse("seminar_detail", args=[self.featured.pk]))
        self.assertEqual(list(detail.context["ticket_categories"]), expected)
        home = self.client.get(reverse("seminar_list"))
        featured = home.context["workshops"][0]
        self.assertEqual(list(featured.ticket_categories.all()), expected)
        self.assertEqual(featured.min_price, fellow.price)
        # Manual selection retains its alphabetical secondary ordering.
        choices = ManualTicketUploadForm().fields["ticket_category"].queryset
        self.assertEqual(list(choices), [fellow, trainee, specialist])

    def test_scheduled_event_opens_without_renaming_formal_records(self):
        event = self.featured
        user = participant("programme-buyer")
        self.client.force_login(user)
        category = self.categories[0]
        response = self.client.post(reverse("add_to_cart", args=[event.pk]), {
            "quantity": 1, "ticket_category_id": category.pk,
        })
        self.assertFalse(response.json()["success"])
        Seminar.objects.filter(pk=event.pk).update(registration_opens_at=timezone.now())
        self.assertTrue(self.client.post(reverse("add_to_cart", args=[event.pk]), {
            "quantity": 1, "ticket_category_id": category.pk,
        }).json()["success"])
        order = Order.objects.create(user=user, is_confirmed=True)
        item = OrderItem.objects.create(order=order, ticket_category=category, price=category.price)
        ticket = Ticket.objects.create(order=order, order_item=item)
        for route in ("cart_detail", "checkout", "order_history", "my_tickets"):
            page = self.client.get(reverse(route))
            self.assertContains(page, event.title)
            self.assertNotContains(page, event.short_title)
        self.assertContains(self.client.get(ticket.get_absolute_url()), event.title)


class ParticipantNavigationTests(TestCase):
    def navigation(self, name, *args):
        page = self.client.get(reverse(name, args=args))
        self.assertContains(page, 'aria-label="Participant navigation"')
        return page.content.decode().split('class="participant-nav"', 1)[1].split('</nav>', 1)[0]

    def test_anonymous_account_and_registration_links(self):
        for page in ("login", "signup", "password_reset", "registration"):
            nav = self.navigation(page)
            for route in ("login", "signup", "password_reset", "registration", "cart_detail",
                          "checkout", "order_history", "my_tickets"):
                self.assertIn(f'href="{reverse(route)}"', nav)
            self.assertIn(f'href="{reverse(page)}" aria-current="page"', nav)
            self.assertNotIn(reverse("admin_dashboard"), nav)
            self.assertNotIn(reverse("profile"), nav)
        self.assertEqual(self.client.get(reverse("order_history")).status_code, 302)

    def test_signed_in_account_and_scientific_navigation(self):
        from .models import SciComSettings

        self.client.force_login(participant("navigation"))
        settings = SciComSettings.objects.create(
            pk=1, accepting_new_submissions=True, accepting_presentation_submissions=True,
            new_submission_deadline=timezone.now()+timedelta(days=1),
            presentation_submission_deadline=timezone.now()-timedelta(days=1),
        )
        nav = self.navigation("profile")
        for route in ("profile", "password_change", "create_submission"):
            self.assertIn(reverse(route), nav)
        for route in ("signup", "login", "admin_dashboard", "submit_accepted_abstract"):
            self.assertNotIn(reverse(route), nav)
        settings.accepting_new_submissions = False
        settings.presentation_submission_deadline = timezone.now()+timedelta(days=1)
        settings.save()
        nav = self.navigation("order_history")
        self.assertNotIn(reverse("create_submission"), nav)
        self.assertIn(reverse("submit_accepted_abstract"), nav)
        self.assertContains(self.client.get(reverse("submit_accepted_abstract")), "no accepted abstracts")
        self.assertContains(self.client.get(reverse("profile")), f'method="post" action="{reverse("logout")}"')

    def test_browse_and_qr_highlight_parent_links(self):
        user = participant("ticket-holder")
        self.client.force_login(user)
        event = Seminar.objects.create(is_published=True, title="Test workshop", date=timezone.now())
        category = TicketCategory.objects.create(is_published=True, seminar=event)
        order = Order.objects.create(user=user, is_confirmed=True)
        item = OrderItem.objects.create(order=order, ticket_category=category, price=category.price)
        ticket = Ticket.objects.create(order=order, order_item=item)
        for page, key, active in (("seminar_detail", event.pk, "registration"),
                                  ("ticket_booked_detail", ticket.pk, "my_tickets")):
            nav = self.navigation(page, key)
            self.assertIn(f'href="{reverse(active)}" aria-current="page"', nav)
