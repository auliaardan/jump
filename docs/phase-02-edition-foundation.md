# Phase 02 conference edition foundation

The tickets app stores one edition per conference year. Publication is independent
of selection. Several editions may be published, but the site has one nullable
foreign key choosing the active edition. This avoids competing is_active flags
and conditional unique indexes that MySQL cannot enforce.

## Schema

ConferenceEdition orders by descending year and renders as `name (year)`.
Fields are required and non-null unless indicated. Blank image fields store an
empty path and do not require an upload.

| Field | Django definition |
| --- | --- |
| id | BigAutoField(primary_key=True), implicit |
| year | PositiveSmallIntegerField(unique=True, validators=[MinValueValidator(1000), MaxValueValidator(9999)]) |
| name | CharField(max_length=200) |
| start_date | DateField(null=True, blank=True) |
| end_date | DateField(null=True, blank=True) |
| is_published | BooleanField(default=False) |
| logo | ImageField(upload_to="conference_editions/logos/", blank=True) |
| hero_artwork | ImageField(upload_to="conference_editions/hero/", blank=True) |
| venue_name | CharField(max_length=200, blank=True, default="") |
| venue_address | TextField(blank=True, default="") |
| booklet_url | URLField(max_length=1000, blank=True, default="") |

ConferenceSiteSettings has exactly two fields.

| Field | Django definition |
| --- | --- |
| id | PositiveSmallIntegerField(primary_key=True, default=1, editable=False) |
| active_edition | ForeignKey(ConferenceEdition, on_delete=PROTECT, null=True, blank=True, related_name="+") |

Migration `tickets.0003_conference_edition_foundation` follows
`0002_scicomsettings_new_submission_deadline_and_more`. It creates both tables,
adds the `tickets_single_site_settings` check for id = 1, and inserts only row 1
with a null pointer. This provides a stable row to lock even on first activation.
No editions are seeded. No existing tables, media, prices or counters change.
Reversing this migration would drop the new tables and lose any editions created
since migration. Preserve their data before any future rollback.

## Supported writes

Use individual edition saves. Each runs full_clean, requiring a unique four-digit
year and a non-whitespace name. Either date can be omitted. When both exist,
the end must be on or after the start. Publication adds no requirement for
final dates, venue, artwork or booklet. Validate any supplied booklet URL.

1. Read with `ConferenceSiteSettings.load()`. This only fetches pk 1. A missing
   row indicates a database integrity problem and is never recreated on GET.
2. Publish by saving the edition with is_published set to True.
3. Call `ConferenceSiteSettings.activate(edition.pk)`. Within one transaction
   this locks row 1, then locks the requested edition and verifies publication.
   A missing target raises DoesNotExist. A draft raises ValidationError.
   Success writes only the pointer and returns the configuration.
4. Switch to another published edition before unpublishing the current one.
   PROTECT prevents deleting a referenced edition. There is no public activation
   or deactivation interface.

Keep this lock order for all future operations on the default database.
Existing edition saves lock configuration before the edition UPDATE and reject
unpublishing the active edition. Multi-edition operations should lock edition
rows in ascending primary-key order after configuration. Competing activations
serialize on row 1 on a database with row locking. The last successful activation
determines the pointer.

The singleton rejects ordinary saves, deletes, queryset updates and bulk creation.
The edition manager blocks bulk creation including upserts and queryset publication
changes. Use these application operations for committee edits. Raw SQL, alternate
managers and historical migration models can bypass application guards. The
primary key prevents two authoritative rows with id 1. MySQL versions before
8.0.16 can ignore CHECK constraints, so the fixed identity and write guards
are necessary even with that constraint.

## Compatibility and verification

Current public views, homepage queries, registration, branding and history ignore
the new tables. An empty edition list and a null pointer are valid. Activation
does not reassign any programme, booking or scientific record.

Run `python manage.py test tickets.test_editions tickets.test_edition_migration tickets.test_frontend --settings=jump_project.test_settings`.
The migration test builds a separate in-memory SQLite database through 0002,
creates synthetic legacy rows, applies 0003 and compares every stored column,
including foreign keys, prices, seat counts, payment proof and QR paths. It
checks database constraints and the empty initial configuration. It does not
inspect real files or production data.

SQLite tests verify sequential behaviour. SQLite ignores select_for_update.
Before release, test separate connections on a disposable production-equivalent
MySQL instance with transactional tables. Race two activations, activation
against unpublication and deletion, and concurrent check-ins. Verify rollback,
one published target, first attendance timestamp and actual CHECK enforcement.
No MySQL concurrency claim follows from these tests.

## Future increments

1. Add Seminar and TicketCategory metadata. Preserve official titles and
   independent inventory. Add optional short title, subtitle and registration
   bounds to Seminar, plus ordering and publication on both models. Plan
   compatibility defaults and server-side registration enforcement separately.
2. Add Sponsor, faculty and welcoming speech metadata.
3. Add nullable edition relationships to programmes and edition-specific content,
   including sponsors, faculty, speeches, landing pages, countdowns, timelines
   and scientific submissions. Scope guidelines and contacts where appropriate.
4. Add optional content controls.
5. Add edition-specific scientific competition settings.
6. Prepare historical classification reports.
7. Implement edition-aware frontend queries.
8. Implement committee management interfaces using existing staff authorization.

Classify historical rows only from reviewed evidence such as programme dates,
official schedules and linked submissions. Keep ambiguous rows unassigned.
Never infer a year from the active pointer or default everything to 2027.
Preserve category-to-programme and order-item-to-category links, ticket identity,
recorded prices and accepted submission links. Classify at the programme or
submission level so mixed orders and historical access survive edition switches.
Any backfill requires separate review and reconciliation of counts and exceptions.
