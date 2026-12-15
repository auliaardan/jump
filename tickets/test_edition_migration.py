"""Exercise the real migration graph forward on a fresh, private SQLite database."""
from unittest import TestCase

from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


class EditionMigrationTests(TestCase):
    def test_preserves_legacy_data(self):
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

        old = migrate("0002_scicomsettings_new_submission_deadline_and_more")
        labels = set()

        def create(model, **fields):
            label = model if "." in model else f"tickets.{model}"
            labels.add(label)
            return old.get_model(label).objects.using(alias).create(**fields)

        user = create("accounts.CustomUser", username="historical", email="old@example.test")
        create("Seminar", category="Seminar", title="Symposium", date=timezone.now())
        event = create("Seminar", category="Workshop", title="Workshop", date=timezone.now(),
                       image="seminar_images/workshop.png")
        category = create("TicketCategory", seminar_id=event.pk, price=125000,
                          available_seats=20, reserved_seats=2, booked_seats=1)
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

        before = snapshot(old)
        new = migrate("0003_conference_edition_foundation")
        db.check_constraints()
        self.assertEqual(snapshot(new), before)
        self.assertFalse(new.get_model("tickets.ConferenceEdition").objects.using(alias).exists())
        settings = new.get_model("tickets.ConferenceSiteSettings").objects.using(alias)
        self.assertEqual(list(settings.values_list("pk", "active_edition_id")), [(1, None)])
