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

## Phase 01A.1 — Independent review and production reconciliation

### Evidence and scope

Claude independently reproduced all 26 Phase 00 outcomes on Python 3.13,
including the nine genuine application defects. The review ran 19 additional
probes outside this repository and listed 15 findings and 12 risks requiring
verification. Its local results do not establish live data exposure or actual
seat counts. Production uses Python 3.11, which should be preferred for future
runs. This workspace had Python 3.12.14 and Django 4.2.16, with no Python 3.11
installation found. Tests used only in-memory SQLite, temporary media and
local-memory mail. SQLite cannot verify MySQL row locking or concurrency.

### Source and isolated findings

Only F-01 was fixed in application logic in this development phase. The other
findings below remain open. Evidence combines the independent review and source
inspection with the regression results recorded below.

| ID | Finding and disposition |
| --- | --- |
| F-01 | Scientific export lacked authorization. Fixed on development in `c61b5d35766228bf3a5beb19a5e7aca5d3dd7547` with the existing staff decorator. No live endpoint was tested. Production remediation is separate. |
| F-02 | Checkout and deletion both release reservations, affecting other carts. |
| F-03 | Cart removal uses GET and omits owner filtering. |
| F-04 | Presentation POST accepts foreign or unaccepted abstracts. Duplicate submission policy needs review. |
| F-05 | An invalid presentation POST can display other participants' abstract titles. |
| F-06 | Cart input lacks positive quantity, valid category and seminar relationship checks. A failed add can leave a zero-quantity item. |
| F-07 | Sequential confirmation preserves ticket IDs and timestamp but sends a second email. The stronger test fails until 01C. |
| F-08 | SMTP exceptions can return HTTP 500 after persistence, misleading users about transaction success. |
| F-09 | Potential direct payment proof access. Hosting restrictions are unknown. See below. |
| F-10 | Anonymous or malformed discount requests can cause HTTP 500. |
| F-11 | Unvalidated discount percentages can yield negative payment amounts. |
| F-12 | Content deletion signals reference stale image fields on about_us and workshops_page. The latter was identified by inspection. |
| F-13 | The user admin form exposes an editable password hash field. |
| F-14 | Profile completion middleware blocks logout for incomplete users. |
| F-15 | Missing carts at checkout and invalid category identifiers can cause HTTP 500. |

The expanded suite found no additional staff authorization bypass. Attendance
templates link to `staff_checkin` via GET, which changes attendance. Staff access
is enforced, but a state-changing GET lacks normal POST CSRF protection.
Review a POST transition separately. No check-in logic was changed.

**Financial documents (F-09).** The configured non-debug media root is
`/home/jumpcom/public_html/media`. The path suggests a possible public route.
Actual public access has not been verified. Investigate hosting rules early,
before invoice-first registration. Provide authenticated owner/staff retrieval
and historical migration where needed before blocking direct access, so staff
can still verify payments. Guarantee letters must not inherit unsafe storage.

### Committed configuration and owner-reported runtime

Both published Phase 00 (`39f2e4e4d7aa64ca1c62f268654ce31882eafc44`) and
the owner's reported production HEAD on `track-django-migrations`
(`5032bdb7351a96d2907bed28181f347d617fa919`) descend directly from
`0365b9a863bc2e1b7d85ce539c92e18d72efa794`. The latter settings patch
was absent from development. Its conflict-free cherry-pick
`1717eaa875f585c9552c2126415b7ac2bc119244` matches the committed settings
file exactly. Hosts include urology-jump.com, www.urology-jump.com and
mail.urology-jump.com plus localhost and loopback. CSRF trusts the HTTPS
apex and www origins. The default sender is admin@urology-jump.com and the
default site domain is urology-jump.com. SITE_DOMAIN and SITE_NAME overrides
still work. Test settings retain testserver and force SQLite before import.
These defaults do not change literal sender addresses in individual views.

The owner reports shared cPanel/Passenger hosting, local passenger_wsgi.py
edits, modified compressed admin assets and staticfiles/staticfiles.json
(possibly generated), untracked tmp/ and an unexplained untracked file
`h -u origin track-django-migrations`. Inspect and preserve these differences
before any deployment. Runtime equivalence has not been established.

**Owner-reported cron failure.** The daily midnight schedule (0 0 * * *, server
local time) invokes /home/jumpcom/django/remove_expired_cartitems.sh through
Bash. All 30 log lines inspected reported the script missing. Committed source
has no such wrapper. The Django command in
`tasks/management/commands/remove_expired_cartitems.py` deletes rows added
at least 24 hours ago. Neither a replacement automatic mechanism nor the
intended 2027 expiry policy is confirmed. Stale holds, blocked registrations
and counter drift are possible, unmeasured risks. No production access, cleanup,
counter corrections or schedule changes occurred. Require authorized read-only
stale-cart and counter audits first, then separate approval for any repairs.

Still unknown are MySQL or MariaDB version, storage engine, SQL mode, isolation,
server timezone, applied migrations, installed package versions, web access
rules and historical counter drift. Other risks raised by the review include
admin paths bypassing business rules, shared-IP lockouts and cancellation
accounting. Verify actual committee procedures and host configuration separately.

### Verification and reproduction

Use the Phase 00 isolated installation instructions above from the repository
root. Keep CODEX=1 and the test settings export. No MySQL driver is required.

```bash
python manage.py check --settings=jump_project.test_settings
python manage.py makemigrations --check --dry-run --settings=jump_project.test_settings
python manage.py test tickets.test_admin_access.ScientificExportTests --settings=jump_project.test_settings
python manage.py test tickets.test_admin_access.AdministrativeAccessTests --settings=jump_project.test_settings
python manage.py test tickets.tests.BookingTests.test_staff_confirmation_generates_one_qr_per_seat_even_on_retry --settings=jump_project.test_settings
python manage.py test --settings=jump_project.test_settings
git diff --check
git diff --check 39f2e4e HEAD
```

| Checkpoint | Total | Passed | Failed | Errors |
| --- | ---: | ---: | ---: | ---: |
| Published Phase 00 | 26 | 17 | 7 | 2 |
| After settings cherry-pick | 26 | 17 | 7 | 2 |
| F-01 tests before decorator | 5 | 2 | 3 | 0 |
| F-01 tests after decorator | 5 | 5 | 0 | 0 |
| Other administrative tests | 7 | 7 | 0 | 0 |
| Confirmation retry alone | 1 | 0 | 1 | 0 |
| Final suite | 38 | 28 | 8 | 2 |

System checks and migration dry runs passed. Before F-01, anonymous,
participant and inactive staff GETs received HTTP 200. They now redirect
to admin login with an empty body and no attachment. Active staff and staff
superusers retain the three-sheet XLSX with synthetic participant and abstract
data. The inactive case uses a test-only backend that keeps the inactive
identity available to the decorator. The remaining tests exercise five
dashboards/detail pages, three other workbook exports, manual ticket upload,
confirmation, deadline edits, mode switching and check-in. Tests compare
protected records and outbox state on denial and verify successful effects.
The nine baseline failures/errors remain. The only newly failing assertion
requires one email across both confirmations and observed two. Earlier
assertions including stable ticket IDs and timestamp still pass.

### Selective F-01 handover

For a future approved hotfix, prepare a clean review checkout from the verified
production commit, away from the dirty hosting directory. With the development
commit fetched, extract only the application change and check applicability.

```bash
git diff c61b5d3^ c61b5d3 -- tickets/views.py > /tmp/jump-f01.patch
git apply --check /tmp/jump-f01.patch
```

Review the one added decorator, apply only that patch in the clean review
checkout and validate with synthetic data before separate release approval.
The test module imports Phase 00 fixtures absent on the production branch.
Keep development tests and test settings in an isolated validation checkout.
Do not deploy the entire development branch or overwrite hosting changes.

### Roadmap for review

- **00 complete** — diagnostic coverage and isolated settings.
- **01A.1** — reconcile domains, restrict export, extend administrative and
  confirmation coverage and preserve review evidence.
- **01A.2** — enforce owner-only POST cart removal with CSRF, accepted abstract
  ownership and acceptance on every path, prevent title disclosure and review
  duplicate presentations. Validate category IDs and seminar relationships,
  positive quantities, empty items and discounts. Review low-risk admin,
  profile, input and check-in corrections.
- **01A.3** — verify and protect financial document access as described above.
- **01B.1** — match the actual database version and engine in a disposable
  synthetic MySQL environment with independent connections and no production
  credentials.
- **01B.2** — fix double release, use atomic transitions and consistent lock
  order, prevent lost updates and overselling, and honor holds in manual
  issuance. Audit stale carts and counters read-only. Confirm expiry policy,
  frequency and timezone. Test exactly-once release against checkout and cart
  changes on isolated SQLite and MySQL. Plan reproducible shared-hosting
  scheduling, safe rollout and monitoring of a repaired cleanup job.
- **01C** — make confirmation idempotent across staff and admin paths for
  tickets and automatic mail, handle post-commit delivery failures safely
  and consider explicit resend later.
- **01D** — verify MySQL booking invariants, concurrent checkouts, cart changes,
  expiry versus checkout, manual issuance versus registration, simultaneous
  confirmations and deadlock handling before Phase 01 sign-off.
- **02 onward** — resume feature development only after reliability review
  and acceptance.
