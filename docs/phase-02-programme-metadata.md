# Phase 02A.2 programme and ticket category metadata

**Publication and registration windows do not control access yet.** A draft
can still appear publicly, contribute to minimum prices and accept bookings.
Do not use these fields to withdraw an event or schedule sales. This increment
adds no committee controls and leaves current booking rules in place.

## Schema and transition

Migration `tickets.0004_programme_metadata` follows the edition foundation.
All eight new fields are non-null except the two registration timestamps.

| Model | Field | Django definition | Existing rows |
| --- | --- | --- | --- |
| Seminar | short_title | CharField(max_length=120, blank=True, default="") | empty string |
| Seminar | subtitle | CharField(max_length=255, blank=True, default="") | empty string |
| Seminar | display_order | PositiveIntegerField(default=0) | 0 |
| Seminar | is_published | BooleanField(default=False) | True |
| Seminar | registration_opens_at | DateTimeField(null=True, blank=True) | NULL |
| Seminar | registration_closes_at | DateTimeField(null=True, blank=True) | NULL |
| TicketCategory | display_order | PositiveIntegerField(default=0) | 0 |
| TicketCategory | is_published | BooleanField(default=False) | True |

The migration adds both publication columns with True for legacy rows and
then alters the Django defaults to False for new records. No record is assigned
to an edition. The active edition pointer is unchanged. Categories will inherit
their edition through the parent programme in a later phase.

Seminar.clean validates complete registration windows through full_clean,
ModelForms and the existing Django admin. Opening must precede closing strictly.
Either boundary may be omitted. Naive input is interpreted in the default
Asia/Jakarta timezone for comparison. Stored values and event dates are left
alone. Existing save behaviour is preserved. Direct saves and queryset writes
do not automatically run model validation.

Editorial status is independent of seat availability, sales windows, conference
activation, payment and confirmation. A published category can be sold out.
Changing metadata does not release seats, remove purchases or invalidate tickets.

## Presentation

Compact workshop labels, registration options and AJAX cards use display_title,
which trims short_title and falls back to the full title when blank. Searches
match either name. No short titles are generated. Nonblank subtitles appear
separately from dates and venues. Expanded previews and dedicated detail pages
retain the official title. Cart, checkout, purchase history, QR details, exports
and confirmation messages continue using the original title.

Programme directories use display_order, date and primary key ascending. The
homepage timeline, standalone timeline and next-event countdown use date and
primary key, independent of editorial priorities. AJAX retains its existing
past-event scope and now shares the directory order instead of newest first.
Public categories sort by display_order then primary key. Manual issuance
choices group by event priority, date, title and event ID, then category
priority, name and ID. Minimum price remains independent of display priority.
No ordering is imposed on historical order items.

## Compatibility evidence

The SQLite migration test seeds the historical 0003 models including both event
types, multiple categories per event, cart reservations, confirmed purchases,
price snapshots, proofs, QR paths, scientific records and a selected edition.
It checks all stored fields by primary key plus the new defaults, exercises new
draft creation and checks constraints. Rolling back to 0003 on the private
database reproduced the original rows. Rollback drops the new metadata, so it
would lose any editorial changes made after migration. The test does not verify
MySQL DDL, lock duration or real media contents.

## Remaining sequence

1. Sponsor, faculty and welcoming speech metadata.
2. Optional content visibility settings.
3. Nullable edition relationships.
4. Reviewed historical classification.
5. Shared publication and registration eligibility policy.
6. Edition-aware frontend integration.
7. Committee management interfaces.
8. Historical deletion protection.
9. Financial and order lifecycle improvements.

Coordinate eligibility with reservation integrity and MySQL concurrency tests.
Cover homepage, catalogues and AJAX, details, minimum prices, category selection,
add-to-cart, quantity changes, checkout, manual issuance, existing holds and
historical access together. Define how a closing window affects an existing
reservation before enforcing it. Counter drift, expired-cart scheduling,
concurrent issuance, protected payment proofs and duplicate confirmation emails
remain separate work.
