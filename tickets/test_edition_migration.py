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
