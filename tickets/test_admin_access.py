"""Exercise staff-only routes through Django's request middleware."""
from contextlib import contextmanager
from io import BytesIO
from uuid import uuid4

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .models import (
    AcceptedAbstractSubmission, Order, OrderItem, PaymentProof, SciComSettings,
    SciComSubmission, Seminar, Ticket, TicketCategory,
)
from .tests import participant


class StaffAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.author = participant("researcher")
        cls.visitor = participant("visitor")
        cls.staff = participant("committee", staff=True)
        cls.inactive = participant("inactive", staff=True)
        cls.inactive.is_active = False
        cls.inactive.save(update_fields=["is_active"])
        cls.abstract = SciComSubmission.objects.create(
            user=cls.author, submission_type=SciComSubmission.ABSTRACT,
            abstract_title="Synthetic study", abstract_authors=cls.author.nama_lengkap,
            abstract_text="Synthetic study details", paper_type=SciComSubmission.CASE_REPORT,
            is_accepted=True,
        )

    @contextmanager
    def as_user(self, user):
        self.client.logout()
        if user == self.inactive:
            # Default backends drop inactive sessions. Exercise is_active at the staff gate itself.
            backend = "django.contrib.auth.backends.AllowAllUsersModelBackend"
            with self.settings(AUTHENTICATION_BACKENDS=[backend]):
                self.client.force_login(user, backend=backend)
                yield
        else:
            if user is not None:
                self.client.force_login(user)
            yield

    def assert_denied(self, url, post_data=None):
        response = self.client.get(url) if post_data is None else self.client.post(url, post_data)
        self.assertRedirects(response, f"{reverse('admin:login')}?next={url}", fetch_redirect_response=False)
        self.assertNotIn("Content-Disposition", response)
        self.assertEqual(response.content, b"")

    def workbook(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn(".xlsx", response["Content-Disposition"])
        return load_workbook(BytesIO(response.content))


class ScientificExportTests(StaffAccessTests):
    def test_anonymous_denied(self):
        self.assert_denied(reverse("export_scicom_excel"))

    def test_participant_denied(self):
        self.client.force_login(self.visitor)
        self.assert_denied(reverse("export_scicom_excel"))

    def test_inactive_staff_denied(self):
        with self.as_user(self.inactive):
            self.assert_denied(reverse("export_scicom_excel"))

    def assert_scientific_export(self, user):
        self.client.force_login(user)
        workbook = self.workbook(reverse("export_scicom_excel"))
        self.assertEqual(workbook.sheetnames, ["Abstract Submissions", "Video Submissions", "Flyer Submissions"])
        sheet = workbook["Abstract Submissions"]
        self.assertEqual(sheet["B2"].value, self.author.nama_lengkap)
        self.assertEqual(sheet["D2"].value, self.author.email)
        self.assertEqual(sheet["J2"].value, self.abstract.abstract_title)
        self.assertEqual(sheet["M2"].value, self.abstract.abstract_text)

    def test_active_staff_export(self):
        self.assert_scientific_export(self.staff)

    def test_staff_superuser_export(self):
        self.staff.is_superuser = True
        self.staff.save(update_fields=["is_superuser"])
        self.assert_scientific_export(self.staff)


class AdministrativeAccessTests(StaffAccessTests):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.settings_row = SciComSettings.objects.create(
            pk=1, accepting_new_submissions=True, accepting_presentation_submissions=False,
        )
        cls.presentation = AcceptedAbstractSubmission.objects.create(
            user=cls.author, abstract=cls.abstract, ppt_link="https://example.test/slides",
        )
        cls.seminar = Seminar.objects.create(
            title="Test seminar", category=Seminar.SEMINAR, date=timezone.now(),
        )
        cls.category = TicketCategory.objects.create(
            seminar=cls.seminar, available_seats=10, booked_seats=2, price=50000,
        )
        cls.pending = Order.objects.create(user=cls.author)
        confirmed = Order.objects.create(user=cls.author, is_confirmed=True, confirmation_date=timezone.now())
        for order in (cls.pending, confirmed):
            item = OrderItem.objects.create(
                order=order, ticket_category=cls.category, quantity=1, price=cls.category.price,
            )
            if order.is_confirmed:
                cls.ticket = Ticket.objects.create(order=order, order_item=item)

    def state(self):
        models = (Order, OrderItem, PaymentProof, Ticket, TicketCategory, SciComSettings, SciComSubmission)
        return {model.__name__: list(model.objects.order_by("pk").values()) for model in models}

    def check_access(self, name, *, args=(), payload=None):
        """Use a fresh upload for every POST and run the authorized action last."""
        url = reverse(name, args=args)
        before = self.state()
        for user in (None, self.visitor, self.inactive):
            with self.subTest(view=name, user=user), self.as_user(user):
                self.assert_denied(url, payload() if payload else None)
                self.assertEqual(self.state(), before)
                self.assertFalse(mail.outbox)
        self.client.force_login(self.staff)
        return url

    def test_dashboards(self):
        cases = (
            ("admin_dashboard", (), "orders", self.pending),
            ("scicom_dashboard", (), "scicom", self.abstract),
            ("attendance_dashboard", (), "seminars", self.seminar),
            ("attendance_detail", (self.seminar.pk,), "tickets", self.ticket),
            ("accepted_submissions_dashboard", (), "accepted_list", self.presentation),
        )
        for name, args, key, record in cases:
            with self.subTest(view=name):
                response = self.client.get(self.check_access(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertIn(record, response.context[key])

    def test_workbook_exports(self):
        for name, args, email_cell in (
            ("attendance_export_xlsx", (self.seminar.pk,), "D2"),
            ("export_orders", (), "B2"),
            ("export_orders_for_seminar", (self.seminar.pk,), "B2"),
        ):
            with self.subTest(view=name):
                workbook = self.workbook(self.check_access(name, args=args))
                self.assertEqual(workbook.active[email_cell].value, self.author.email)

    def staff_post(self, name, destination, *, args=(), payload=dict):
        url = self.check_access(name, args=args, payload=payload)
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, payload())
        self.assertRedirects(response, reverse(destination), fetch_redirect_response=False)

    def test_manual_ticket_upload(self):
        def upload():
            return {
                "user": self.author.pk, "ticket_category": self.category.pk, "quantity": 2,
                "payment_proof": SimpleUploadedFile("receipt.pdf", b"%PDF-1.4\n%%EOF", "application/pdf"),
            }

        self.staff_post("manual_ticket_upload", "admin_dashboard", payload=upload)
        order = Order.objects.get(transaction_id="Manual admin ticket upload")
        self.assertTrue(order.is_confirmed)
        self.assertEqual(order.user, self.author)
        self.assertEqual(order.tickets.count(), 2)
        self.assertEqual(order.orderitem_set.get().quantity, 2)
        self.assertEqual(order.paymentproof_set.get().price_paid, 100000)
        self.category.refresh_from_db()
        self.assertEqual(self.category.booked_seats, 4)
        self.assertEqual([message.to for message in mail.outbox], [[self.author.email]])

    def test_confirm_order(self):
        self.staff_post("confirm_order", "admin_dashboard", args=(self.pending.pk,))
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_confirmed)
        self.assertIsNotNone(self.pending.confirmation_date)
        self.assertTrue(self.pending.tickets.get().qr_image)
        self.assertEqual([message.to for message in mail.outbox], [[self.author.email]])

    def test_update_deadlines(self):
        deadlines = {
            "new_submission_deadline": "2027-03-01T14:00",
            "presentation_submission_deadline": "2027-04-01T15:00",
        }
        self.staff_post("update_scicom_deadlines", "scicom_dashboard", payload=deadlines.copy)
        self.settings_row.refresh_from_db()
        for field, expected in deadlines.items():
            actual = timezone.localtime(getattr(self.settings_row, field))
            self.assertEqual(actual.strftime("%Y-%m-%dT%H:%M"), expected)

    def test_toggle_submission_mode(self):
        self.staff_post("toggle_scicom_submission_mode", "scicom_dashboard")
        self.settings_row.refresh_from_db()
        self.assertTrue(self.settings_row.accepting_presentation_submissions)
        self.assertFalse(self.settings_row.accepting_new_submissions)
        self.assertFalse(mail.outbox)
        self.abstract.refresh_from_db()
        self.assertFalse(self.abstract.accepted_email_sent)

    def test_staff_checkin(self):
        url = self.check_access("staff_checkin", args=(self.ticket.pk,), payload=dict)
        response = self.client.post(url)
        self.assertTemplateUsed(response, "tickets/checkin_result.html")
        self.assertFalse(response.context["was_already_checked_in"])
        self.assertEqual(response.status_code, 200)
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.checked_in)
        self.assertIsNotNone(self.ticket.checked_in_at)
        first = self.ticket.checked_in_at
        retry = self.client.post(url)
        self.assertTrue(retry.context["was_already_checked_in"])
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.checked_in_at, first)

        report = self.client.get(reverse("attendance_detail", args=[self.seminar.pk]), {"status": "checked_in"})
        self.assertEqual(report.context["checked_in"], 1)
        self.assertEqual(list(report.context["tickets"]), [self.ticket])
        sheet = self.workbook(reverse("attendance_export_xlsx", args=[self.seminar.pk])).active
        self.assertEqual(sheet["F2"].value, "YES")

    def assert_not_checked_in(self):
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.checked_in)
        self.assertIsNone(self.ticket.checked_in_at)

    def test_staff_checkin_preview_and_get_are_read_only(self):
        self.client.force_login(self.staff)
        detail = self.ticket.get_absolute_url()
        self.assertEqual(detail, reverse("ticket_booked_detail", args=[self.ticket.pk]))
        self.assertTrue(detail.endswith(f"/ticket/booked/{self.ticket.pk}/"))
        action = reverse("staff_checkin", args=[self.ticket.pk])
        for url in (detail, reverse("attendance_detail", args=[self.seminar.pk])):
            page = self.client.get(url)
            self.assertContains(page, f'method="post" action="{action}"')
            self.assertContains(page, 'name="csrfmiddlewaretoken"')
            self.assert_not_checked_in()
        self.assertEqual(self.client.get(action).status_code, 405)
        self.assert_not_checked_in()

    def test_staff_checkin_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        url = reverse("staff_checkin", args=[self.ticket.pk])
        page = client.get(self.ticket.get_absolute_url())
        for data in ({}, {"csrfmiddlewaretoken": "invalid"}):
            self.assertEqual(client.post(url, data).status_code, 403)
            self.assert_not_checked_in()
        token = page.cookies["csrftoken"].value
        self.assertEqual(client.post(url, {"csrfmiddlewaretoken": token}).status_code, 200)
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.checked_in)

    def test_staff_checkin_unknown_ticket(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(reverse("staff_checkin", args=[uuid4()])).status_code, 404)
        self.assert_not_checked_in()
