"""Exercise staff-only routes through Django's request middleware."""
from contextlib import contextmanager
from io import BytesIO

from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import SciComSubmission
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
