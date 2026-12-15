# JUMP 2027 Phase 00 development baseline

Audited `jump2027-development` at `0365b9a863bc2e1b7d85ce539c92e18d72efa794`.
Only tests, test settings and this document changed. The suite deliberately exits
with status 1 while the nine application defects below remain reproducible.

## Reproduce on Linux

Run from the repository root on the development branch with Python 3.12 and
`iconv`. The pinned requirements file is UTF-16. The temporary copy omits only
`mysqlclient`, which requires native MySQL libraries and is unused with SQLite.

```bash
git switch jump2027-development
venv=$(mktemp -d)
python3 -m venv "$venv"
source "$venv/bin/activate"
iconv -f UTF-16 -t UTF-8 requirements.txt | grep -vi '^mysqlclient==' > "$venv/sqlite.txt"
python -m pip install -r "$venv/sqlite.txt"
python -m pip check
export CODEX=1
export DJANGO_SETTINGS_MODULE=jump_project.test_settings
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Use a fresh shell for other environments. No .env file, production credentials,
persistent database, `migrate` or `collectstatic` step is needed. Keep the settings
export for individual runs, for example

```bash
python manage.py test tickets.tests.BookingTests.test_checkout_preserves_other_buyers_reservation -v 2
python manage.py test tickets.tests.CompetitionTests -v 2
python manage.py test accounts -v 2
```

The regular settings choose SQLite via `CODEX=1` or `USE_SQLITE=1` and otherwise
select MySQL. They also read required environment values and configure SMTP,
WhiteNoise manifest storage and environment-dependent media paths.
`jump_project/test_settings.py` supplies synthetic values before importing those
settings, verifies SQLite, uses memory for the database, redirects uploads and QR
files to an automatically cleaned temporary directory, and uses local-memory
mail and ordinary static file storage. Use this module only for tests and checks.

## Results

Python 3.12.14 and Django 4.2.16. Both runs used the isolated settings above.
The first run used the original account and ticket test files.

| Command | Original suite | Phase 00 |
| --- | --- | --- |
| `python manage.py check` | Exit 0, no issues | Exit 0, no issues |
| `python manage.py makemigrations --check --dry-run` | Exit 0, no changes | Exit 0, no changes |
| `python manage.py test` | Exit 1, 10 setup errors in 10 tests | Exit 1, 17 passed, 7 failures, 2 errors in 26 tests |

All original tests first hit `AxesBackendRequestParameterRequired` because
`client.login()` supplied no request. The fixtures also used obsolete seminar
price and seat fields, a seminar on CartItem, a writable Order.seminars relation
and checkout without proof. The new tests exercise the login endpoint and use
`force_login` for unrelated workflows. The Axes warning during the bad-password
test is intentional. No original setup errors remain. All nine new non-passing
cases exercise unchanged application code. None are skipped or marked as expected
failures. No production logic, migration or template changed.

## Architecture and coverage

- `accounts/tests.py` exercises signup, password hashing, failed and successful
  authentication and profile redirection. The custom user middleware requires
  nama_lengkap, nik, institution and Nomor_telpon even for staff.
- `tickets/tests.py` uses named routes and actual forms, models and signals.
  A workshop is a Seminar with multiple TicketCategory rows. Each owns its price,
  capacity, reserved and booked counts. The one-to-one user cart holds category
  quantities. Save signals reserve or release the quantity difference. Deletion
  releases the full item quantity.
- Checkout snapshots prices in OrderItem rows, stores PaymentProof and books
  seats. Order.seminars is derived from those rows. Tests check missing proof,
  server totals despite a mismatched client total, private order history, staff
  dashboards, confirmation and one readable QR PNG per ticket. Mail stays in
  Django's outbox.
- The competition suite checks video and flyer confirmation, independent
  switches and deadlines, rejection at the exact cutoff, and presentation
  eligibility. Submission confirmation is automatic. Acceptance mail is
  intentionally disabled in the signal.
- The accounts and tickets initial migrations define the current relationships.
  Tickets migration 0002 adds both competition deadlines. The full test run
  creates a fresh SQLite schema with these migrations.

## Confirmed application defects

Each row identifies a standalone test in `tickets.tests.BookingTests` or
`tickets.tests.CompetitionTests`. The first seven are assertion failures.

| Test | Reproduction and observation | Required behaviour |
| --- | --- | --- |
| `test_checkout_preserves_other_buyers_reservation` | Reserve 3 seats for B and 2 for A, then check out A. B still has 3 in the cart but only 1 remains reserved. Checkout decrements reservations and CartItem post-delete releases them again. | Book 2 and leave 3 reserved. |
| `test_cannot_remove_another_participants_item` | A second participant can delete the first participant's item by ID. The removal GET looks up the item without a cart owner filter. | Preserve the item and its reservation. |
| `test_category_must_belong_to_requested_workshop` | Add-to-cart accepts a category from another seminar because it ignores the seminar ID in the URL. | Reject the mismatch without reserving seats. |
| `test_sold_out_category_leaves_no_cart_item` | A second buyer receives a sold-out response but the view already created a zero-quantity item. | Leave the second cart free of invalid items. |
| `test_zero_quantity_is_rejected` | Adding zero reports success. | Reject zero without creating an item. |
| `test_presentation_rejects_another_users_accepted_abstract` | POST stores a presentation against another user's accepted abstract. | Require ownership on POST. |
| `test_presentation_rejects_unaccepted_abstract` | POST stores a presentation against the user's unaccepted abstract. GET correctly filters both cases, but the bound form only limits the submission type. | Require acceptance on POST. |
| `test_malformed_quantity_is_rejected` | Posting `invalid` raises an uncaught ValueError during integer conversion. | Return a validation response before creating an item. |
| `test_negative_quantity_is_rejected` | Posting -1 reaches SQLite's quantity constraint and raises IntegrityError. | Reject negative input before any write. |

## Outstanding risks and Phase 01

1. Enforce cart ownership and accepted-abstract eligibility on writes.
   Validate positive integer quantities, seminar membership and availability
   before creating items. Move cart removal to an authenticated POST with CSRF protection.
2. Give checkout a single reservation-to-booking transition. Reservation
   updates currently read and save counters without serialization. Checkout's
   category `select_for_update()` queryset is never evaluated. SQLite cannot
   establish MySQL locking behaviour. Test simultaneous last-seat requests and
   checkout with independent connections on a disposable MySQL instance.
3. Repeating staff confirmation sequentially preserved ticket IDs and the
   confirmation timestamp. A separate outbox check observed two emails for
   two POSTs. Decide whether resending should require an explicit action.
   Concurrent requests can both count missing tickets before creation. Test
   and serialize that path before treating retries as safe.
4. Confirm the committee's abstract policy. SciComSubmission supports abstracts,
   but SciComSubmissionForm lists only video and flyer and explicitly rejects
   abstracts. Enabling new submissions alone does not reopen abstracts.
   Treat this as a policy decision, separate from the confirmed POST defects.

Prioritize these integrity and authorization changes before visual redevelopment.
