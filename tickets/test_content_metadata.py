from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import modelform_factory
from django.test import TestCase
from PIL import Image

from .models import Sponsor, SymposiumFaculty, WelcomingSpeech, landing_page, seminars_page


class ContentMetadataTests(TestCase):
    def test_optional_faculty_metadata_and_form_whitespace(self):
        faculty = SymposiumFaculty.objects.create(
            symposium_page=seminars_page.objects.create(), name="Dr Test", image="faculty/legacy.jpg",
        )
        faculty.full_clean()
        self.assertEqual((faculty.institution, faculty.scientific_category, faculty.role), ("", "", ""))
        self.assertFalse(faculty.is_published)
        form = modelform_factory(SymposiumFaculty, fields=["institution", "scientific_category", "role"])
        saved = form({"institution": "  FKUI–RSCM ", "scientific_category": " Oncology ", "role": "  "},
                     instance=faculty).save()
        self.assertEqual((saved.institution, saved.scientific_category, saved.role), ("FKUI–RSCM", "Oncology", ""))

    def test_landing_defaults_and_sponsor_values(self):
        landing = landing_page.objects.create()
        for field in ("show_welcoming_speeches", "show_faculty", "show_sponsors",
                      "show_contacts", "show_venue", "show_booklet"):
            self.assertIs(getattr(landing, field), True)
        self.assertEqual([value for value, label in Sponsor.CATEGORY_CHOICES], ["Large", "Medium", "Small"])

    def test_publication_keeps_media_and_selections(self):
        def upload():
            stream = BytesIO()
            Image.new("RGB", (15, 10), "green").save(stream, "PNG")
            return SimpleUploadedFile("sample.png", stream.getvalue(), content_type="image/png")

        landing = landing_page.objects.create(image_section_two_left=upload())
        sponsor = Sponsor.objects.create(name="Partner", image=upload(), banner=upload())
        speech = WelcomingSpeech.objects.create(name="Chair", title="Host", speech="Hello", image=upload())
        landing.sponsor.add(sponsor)
        landing.welcoming.add(speech)
        files = [sponsor.image, sponsor.banner, speech.image, landing.image_section_two_left]
        paths = [file.name for file in files]
        for file in files:
            with file.open("rb") as stream:
                self.assertEqual(Image.open(stream).format, "JPEG")
        for record in (sponsor, speech):
            record.full_clean()
            self.assertFalse(record.is_published)
            for published in (True, False):
                record.is_published = published
                record.save()
            record.refresh_from_db()
        landing.show_sponsors = False
        landing.save()
        landing.refresh_from_db()
        self.assertEqual(landing.sponsor.get(), sponsor)
        self.assertEqual(landing.welcoming.get(), speech)
        self.assertEqual([sponsor.image.name, sponsor.banner.name, speech.image.name,
                          landing.image_section_two_left.name], paths)
        self.assertTrue(all(file.storage.exists(file.name) for file in files))

    def test_quote_is_optional_and_editable_in_admin(self):
        from django.contrib import admin

        form = admin.site._registry[WelcomingSpeech].get_form(None)
        self.assertFalse(form.base_fields["quote"].required)
        speech = WelcomingSpeech.objects.create(
            name="Guest", title="Host", speech="Complete address", image="about_us/guest.jpg",
        )
        self.assertEqual(speech.quote, "")
        data = {"name": speech.name, "title": speech.title, "speech": speech.speech,
                "display_order": 0, "quote": "A separately approved quotation."}
        form(data, instance=speech).save()
        speech.refresh_from_db()
        self.assertEqual(speech.quote, data["quote"])
        self.assertEqual(speech.speech, "Complete address")

    def test_optional_editorial_labels_in_admin(self):
        from django.contrib import admin

        for model, name, length in ((WelcomingSpeech, "category", 120), (SymposiumFaculty, "topic", 255)):
            self.assertEqual(getattr(model(), name), "")
            field = admin.site._registry[model].get_form(None, fields=[name]).base_fields[name]
            self.assertFalse(field.required)
            self.assertEqual(field.max_length, length)
            self.assertEqual(field.clean("  Clinical practice  "), "Clinical practice")
