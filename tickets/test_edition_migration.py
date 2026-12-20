"""Exercise the real migration graph on a fresh, private SQLite database."""
from copy import deepcopy
from unittest import TestCase

from django.db import connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


class EditionMigrationTests(TestCase):
    def setUp(self):
        alias = "edition_migration_test"
        self.assertNotIn(alias, connections.databases)
        self.assertEqual(connections["default"].vendor, "sqlite")
        connections.databases[alias] = {**connections["default"].settings_dict, "NAME": ":memory:"}
        self.addCleanup(connections.databases.pop, alias)
        db = connections[alias]
        self.addCleanup(connections.__delitem__, alias)
        self.addCleanup(db.close)

        def migrate(target):
            return MigrationExecutor(db).migrate([("tickets", target)]).apps

        self.db = db
        self.alias = alias
        self.migrate = migrate

    def seed(self, old):
        alias = self.alias
        labels = set()

        def create(model, **fields):
            label = model if "." in model else f"tickets.{model}"
            labels.add(label)
            return old.get_model(label).objects.using(alias).create(**fields)

        user = create("accounts.CustomUser", username="historical", email="old@example.test")
        symposium = create("Seminar", category="Seminar", title="Symposium", date=timezone.now())
        event = create("Seminar", category="Workshop", title="Workshop", date=timezone.now(),
                       image="seminar_images/workshop.png")
        category = create("TicketCategory", seminar_id=event.pk, price=125000,
                          available_seats=20, reserved_seats=2, booked_seats=1)
        create("TicketCategory", seminar_id=event.pk, name="Fellow", price=80000)
        for name, price in (("Member", 75000), ("Visitor", 150000)):
            create("TicketCategory", seminar_id=symposium.pk, name=name, price=price)
        cart = create("Cart", user_id=user.pk)
        create("CartItem", cart_id=cart.pk, ticket_category_id=category.pk, quantity=2)
        order = create("Order", user_id=user.pk, is_confirmed=True, transaction_id="synthetic")
        item = create("OrderItem", order_id=order.pk, ticket_category_id=category.pk, price=100000)
        create("PaymentProof", order_id=order.pk, price_paid=100000, proof="proofs/sample.pdf")
        create("Ticket", order_id=order.pk, order_item_id=item.pk, qr_image="tickets/qr/example.png",
               checked_in=True, checked_in_at=timezone.now())
        create("SciComSettings", pk=1)
        abstract = create("SciComSubmission", user_id=user.pk, submission_type="abstract",
                          abstract_title="Historic study", abstract_authors="Author", is_accepted=True,
                          abstract_text="Synthetic", paper_type="Case Report")
        create("AcceptedAbstractSubmission", user_id=user.pk, abstract_id=abstract.pk,
               ppt_link="https://drive.google.com/example")

        def snapshot(apps):
            return {
                label: list(apps.get_model(label).objects.using(alias).order_by("pk").values())
                for label in labels
            }

        return snapshot

    def test_preserves_legacy_data(self):
        alias, db = self.alias, self.db
        old = self.migrate("0002_scicomsettings_new_submission_deadline_and_more")
        snapshot = self.seed(old)
        before = snapshot(old)
        new = self.migrate("0003_conference_edition_foundation")
        db.check_constraints()
        self.assertEqual(snapshot(new), before)
        self.assertFalse(new.get_model("tickets.ConferenceEdition").objects.using(alias).exists())
        settings = new.get_model("tickets.ConferenceSiteSettings").objects.using(alias)
        self.assertEqual(list(settings.values_list("pk", "active_edition_id")), [(1, None)])

    def test_programme_metadata_forward_and_rollback(self):
        previous = "0003_conference_edition_foundation"
        old = self.migrate(previous)
        snapshot = self.seed(old)
        alias = self.alias
        edition = old.get_model("tickets.ConferenceEdition").objects.using(alias).create(
            year=2026, name="Synthetic", is_published=True,
        )
        old.get_model("tickets.ConferenceSiteSettings").objects.using(alias).update(active_edition=edition)

        def all_rows(apps):
            rows = snapshot(apps)
            for label in ("tickets.ConferenceEdition", "tickets.ConferenceSiteSettings"):
                rows[label] = list(apps.get_model(label).objects.using(alias).order_by("pk").values())
            return rows

        before = all_rows(old)
        new = self.migrate("0004_programme_metadata")
        self.db.check_constraints()
        expected = deepcopy(before)
        for row in expected["tickets.Seminar"]:
            row.update(short_title="", subtitle="", display_order=0, is_published=True,
                       registration_opens_at=None, registration_closes_at=None)
        for row in expected["tickets.TicketCategory"]:
            row.update(display_order=0, is_published=True)
        self.assertEqual(all_rows(new), expected)

        # Keep post-migration probes out of the historical rollback comparison.
        with transaction.atomic(using=alias):
            event = new.get_model("tickets.Seminar").objects.using(alias).create(
                title="New", date=timezone.now(),
            )
            category = new.get_model("tickets.TicketCategory").objects.using(alias).create(seminar_id=event.pk)
            self.assertFalse(event.is_published)
            self.assertFalse(category.is_published)
            transaction.set_rollback(True, using=alias)

        restored = self.migrate(previous)
        self.db.check_constraints()
        self.assertEqual(all_rows(restored), before)

    def test_content_metadata_forward_and_rollback(self):
        previous = "0004_programme_metadata"
        old = self.migrate(previous)
        transactions = self.seed(old)

        def rows(apps, model):
            return apps.get_model("tickets", model).objects.using(self.alias)

        rows(old, "Seminar").update(short_title="Legacy", subtitle="Study", display_order=7,
                                     is_published=True, registration_opens_at=timezone.now())
        rows(old, "TicketCategory").update(display_order=5, is_published=True)
        edition = rows(old, "ConferenceEdition").create(year=2026, name="Legacy", is_published=True)
        rows(old, "ConferenceSiteSettings").update(active_edition_id=edition.pk)
        symposium = rows(old, "seminars_page").create()
        rows(old, "SymposiumFaculty").create(
            symposium_page_id=symposium.pk, name="Faculty", title="Professor",
            image="seminars_page/faculties/old.jpg", display_order=17,
        )
        sponsor = rows(old, "Sponsor").create(
            name="Partner", category="Medium", image="sponsor_images/logo.jpg",
            banner="sponsor_banner_images/banner.jpg", youtube_video_id="samplevideo",
        )
        speech = rows(old, "WelcomingSpeech").create(
            name="Chair", title="Director", speech="Full historical address", image="about_us/chair.jpg",
        )
        landing = rows(old, "landing_page").create(image_section_one="landingpage_images/main.jpg")
        landing.sponsor.add(sponsor)
        landing.welcoming.add(speech)

        def snapshot(apps):
            data = transactions(apps)
            for model in ("ConferenceEdition", "ConferenceSiteSettings", "seminars_page", "SymposiumFaculty",
                          "Sponsor", "WelcomingSpeech", "landing_page"):
                data[model] = list(rows(apps, model).order_by("pk").values())
            for relation in ("sponsor", "welcoming"):
                through = getattr(apps.get_model("tickets", "landing_page"), relation).through
                data[relation] = list(through.objects.using(self.alias).order_by("pk").values())
                self.assertEqual(len(data[relation]), 1)
            return data

        before = snapshot(old)
        new = self.migrate("0005_content_metadata")
        self.db.check_constraints()
        expected = deepcopy(before)
        for model in ("Sponsor", "WelcomingSpeech"):
            expected[model][0].update(display_order=0, is_published=True)
        expected["SymposiumFaculty"][0].update(institution="", scientific_category="", role="", is_published=True)
        expected["landing_page"][0].update(
            show_welcoming_speeches=True, show_faculty=True, show_venue=True,
            show_contacts=True, show_sponsors=True, show_booklet=True,
        )
        self.assertEqual(snapshot(new), expected)
        with transaction.atomic(using=self.alias):
            for model in ("Sponsor", "WelcomingSpeech", "SymposiumFaculty"):
                fields = {"symposium_page_id": symposium.pk} if model == "SymposiumFaculty" else {}
                self.assertFalse(rows(new, model).create(**fields).is_published)
            transaction.set_rollback(True, using=self.alias)
        restored = self.migrate(previous)
        self.db.check_constraints()
        self.assertEqual(snapshot(restored), before)

    def test_optional_quote_keeps_speeches_and_homepage_selection(self):
        old = self.migrate("0005_content_metadata")
        speeches = old.get_model("tickets.WelcomingSpeech").objects.using(self.alias)
        landing = old.get_model("tickets.landing_page").objects.using(self.alias).create()
        for published in (True, False):
            speech = speeches.create(
                name="Guest", title="Chair", speech="First paragraph.\n\nClosing words.",
                image="about_us/guest.jpg", display_order=4, is_published=published,
            )
            if published:
                landing.welcoming.add(speech)
        before = list(speeches.order_by("pk").values())
        selected = landing.welcoming.get().pk

        new = self.migrate("0006_welcoming_speech_quote")
        self.db.check_constraints()
        migrated = new.get_model("tickets.WelcomingSpeech").objects.using(self.alias)
        self.assertEqual(list(migrated.order_by("pk").values()), [dict(row, quote="") for row in before])
        page = new.get_model("tickets.landing_page").objects.using(self.alias).get(pk=landing.pk)
        self.assertEqual(page.welcoming.get().pk, selected)

    def test_editorial_labels_preserve_legacy_content(self):
        old = self.migrate("0006_welcoming_speech_quote")
        transactions = self.seed(old)

        def rows(apps, model):
            return apps.get_model("tickets", model).objects.using(self.alias)

        edition = rows(old, "ConferenceEdition").create(name="Legacy", year=2026, is_published=True)
        rows(old, "ConferenceSiteSettings").update(active_edition_id=edition.pk)
        rows(old, "Seminar").update(short_title="Clinical", display_order=3, is_published=True)
        symposium = rows(old, "seminars_page").create()
        landing = rows(old, "landing_page").create()
        for published in (True, False):
            speech = rows(old, "WelcomingSpeech").create(
                name="Chair", title="Professor", speech="Complete address", quote="Approved words",
                image="about_us/chair.jpg", is_published=published, display_order=5,
            )
            landing.welcoming.add(speech)
            rows(old, "SymposiumFaculty").create(
                symposium_page_id=symposium.pk, name="Guest", title="Doctor", scientific_category="Oncology",
                institution="Hospital", role="Speaker", image="faculty/photo.jpg", display_order=7,
                is_published=published,
            )

        def snapshot(apps):
            data = transactions(apps)
            for model in ("ConferenceEdition", "ConferenceSiteSettings", "seminars_page", "landing_page",
                          "WelcomingSpeech", "SymposiumFaculty"):
                data[model] = list(rows(apps, model).order_by("pk").values())
            through = apps.get_model("tickets", "landing_page").welcoming.through
            data["selection"] = list(through.objects.using(self.alias).order_by("pk").values())
            return data

        expected = snapshot(old)
        for row in expected["WelcomingSpeech"]:
            row["category"] = ""
        for row in expected["SymposiumFaculty"]:
            row["topic"] = ""
        new = self.migrate("0007_welcome_category_faculty_topic")
        self.db.check_constraints()
        self.assertEqual(snapshot(new), expected)

    def test_website_content_snapshot(self):
        from datetime import timedelta

        old = self.migrate("0007_welcome_category_faculty_topic")
        snapshot = self.seed(old)

        def create(label, **values):
            return old.get_model("tickets", label).objects.using(self.alias).create(**values)

        create("landing_page", text_section_one="Archived intro")
        landing = create("landing_page", text_section_one="Selected intro", show_contacts=False)
        speaker = create("WelcomingSpeech", name="Chair", speech="Welcome", quote="Hello", is_published=True)
        sponsor = create("Sponsor", image="partner.jpg", is_published=True)
        landing.welcoming.add(speaker)
        landing.sponsor.add(sponsor)
        about = create("about_us", text_section_one=" Sample Description ", image_section_two_4="gallery/a.jpg",
                       text_section_two_right="Mission")
        phone = create("WhatsAppNumber", number="+628110000000")
        email = create("email_contact", email="example@example.test")
        about.whatsapp_numbers.add(phone)
        about.email_contact.add(email)
        archived = create("seminars_page", venue_name="Previous")
        create("SymposiumFaculty", symposium_page=archived, name="Archived", is_published=True)
        symposium = create("seminars_page", text_section_one="Programme", venue_name="Hall",
                           venue_booking_link="https://example.test/hotel", venue_image="hall.jpg",
                           flyer_image="flyer.jpg", at_a_glance_image="agenda.png")
        faculty = create("SymposiumFaculty", symposium_page=symposium, name="Speaker", is_published=True)
        draft = create("SymposiumFaculty", symposium_page=symposium, name="Draft")
        create("workshops_page", text_section_two="Bring a laptop")
        now = timezone.now()
        for days in (-1, 3, 1):
            create("SymposiumCountdown", title="Opening", date=now + timedelta(days=days))

        def legacy(apps):
            return {m._meta.label: list(m.objects.using(self.alias).order_by("pk").values())
                    for m in apps.get_app_config("tickets").get_models(include_auto_created=True)
                    if "websitecontent" not in m._meta.model_name}

        before = legacy(old)
        transactions = snapshot(old)
        new = self.migrate("0009_import_website_content")
        self.db.check_constraints()
        self.assertEqual(legacy(new), before)
        self.assertEqual(snapshot(new), transactions)
        page = new.get_model("tickets.WebsiteContent").objects.using(self.alias).get()
        self.assertEqual(page.about_intro, "Selected intro")
        self.assertFalse(page.show_contacts)
        self.assertEqual(page.about_right_text, "Mission")
        self.assertEqual(page.about_image_4.name, "gallery/a.jpg")
        self.assertEqual(page.workshop_intro, "")
        self.assertEqual(page.workshop_details, "Bring a laptop")
        self.assertEqual(page.symposium_intro, "Programme")
        self.assertEqual(page.venue_name, "Hall")
        self.assertEqual(page.venue_booking_url, "https://example.test/hotel")
        self.assertEqual([page.venue_image.name, page.flyer_image.name, page.at_a_glance_image.name],
                         ["hall.jpg", "flyer.jpg", "agenda.png"])
        self.assertEqual((page.countdown_mode, page.countdown_title, page.countdown_target),
                         ("custom", "Opening", now + timedelta(days=1)))
        for relation, records in [(page.welcoming, [speaker]), (page.faculties, [faculty, draft]),
                                  (page.whatsapp_numbers, [phone]), (page.email_contact, [email])]:
            self.assertCountEqual(relation.using(self.alias).values_list("pk", flat=True),
                                  [record.pk for record in records])

    def test_invoice_migration_protects_legacy_proof_and_preserves_booking(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.test import override_settings

        old = self.migrate("0009_import_website_content")
        snapshot = self.seed(old)
        before = snapshot(old)
        with TemporaryDirectory() as temp:
            media, private = Path(temp) / "media", Path(temp) / "private"
            name = "proofs/sample.pdf"
            source = media / name
            source.parent.mkdir(parents=True)
            source.write_bytes(b"old receipt")
            with override_settings(MEDIA_ROOT=media, ORDER_DOCUMENT_ROOT=private):
                new = self.migrate("0010_order_invoices")
                after = snapshot(new)
                self.assertFalse(source.exists())
                self.assertEqual((private / name).read_bytes(), b"old receipt")
        self.assertIsNone(after["tickets.Order"][0].pop("invoice_total"))
        self.assertIsNone(after["tickets.Order"][0].pop("cancelled_at"))
        self.assertIsNone(after["tickets.Order"][0].pop("discount_code_id"))
        self.assertEqual(after["tickets.PaymentProof"][0].pop("document_type"), "payment")
        self.assertEqual(before, after)

    def test_invoice_instructions_snapshot_uses_current_method(self):
        old = self.migrate("0010_order_invoices")
        user = old.get_model("accounts.CustomUser").objects.using(self.alias).create(username="historical")
        old.get_model("tickets.Order").objects.using(self.alias).create(user_id=user.pk)
        methods = old.get_model("tickets.PaymentMethod").objects.using(self.alias)
        methods.create(pay_method="Previous")
        methods.create(pay_method="Current")
        new = self.migrate("0011_invoice_instructions")
        methods.update(pay_method="Updated")
        order = new.get_model("tickets.Order").objects.using(self.alias).get()
        self.assertEqual(order.payment_instructions, "Current")
