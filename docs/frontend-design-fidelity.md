# JUMP 2027 frontend design reconciliation

## Reference and scope

The reference was the rendered HTML, CSS and JavaScript in `JUMP_2027_Participant_SciCom_Preview.html`. The committee management and SciCom email files supplied context only. The comparison uses auliaardan/jump on jump2027-development at `e3248cd2c244ce5957536575b784e311d2177f8e` and isolated Django pages populated with synthetic records. The design checklist identified missing editorial labels, faculty grouping and counts, sponsor link independence, purchase access, calendar context and participant navigation.

The approved production decisions take precedence over demo interactions. The existing V4 liquid-flow canvas already supplies the approved motion and identity. Replacing it would risk changing the interaction. Full addresses remain inline so visitors can read them without opening a dialog. Dedicated, light participant pages support real authentication, browser history, form validation and CSRF protection. Prototype dialogs and simulated transactions would bypass those workflows.

## Comparison

The status describes the difference in each row. Screenshot names below use the suffix after the viewport name.

| Area | Approved intent | Previous Django | Delivered and remaining differences | Status |
|---|---|---|---|---|
| Hero | Liquid flow, artwork and prominent registration | Existing V4 and artwork | Preserved canvas, motion code and branding. Adjusted surrounding navigation only | Matches approved design |
| Navigation | Direct purchase and registration access, institutional marks | Purchase less accessible, crowded compact controls | My Purchase, responsive menu, marks, focus and Escape handling, contextual section links | Corrected during this task |
| About JUMP | Editorial introduction and programme statistics | Fixed summary information | Live symposium and workshop totals and event period, with existing copy fallback | Corrected during this task |
| Welcome | Identified speakers and prominent quotations | Full addresses with no category | Added optional category alongside portrait and identity. Retained complete inline body, attribution, selection and publication rules | Intentionally adapted |
| Symposium | Poster, official title and registration context | Limited pricing context | Real starting price and category availability with official event title | Corrected during this task |
| Workshops | Interactive list and detailed preview | Existing switching with generic venue fallback | Refined preview transition, retained hover, focus and tap, short titles and subtitles. Omit absent venue and placeholder intro | Corrected during this task |
| Faculty | Grouped directory, topic, roles and visible results | Flat cards and no topic or count | Group by first category appearance in editorial order, retain order within groups, use General faculty for missing categories. Combined search and category filters update headings, count and empty state | Corrected during this task |
| Registration | Symposium, combined and workshop paths | Individual category purchases | Clear individual ticket wording and links. Combined selection uses the same cart without inventing package pricing | Intentionally adapted |
| Scientific competition | Guidelines and entry pathways | Sparse public links | Dark guidelines page, deadlines and available video, flyer and accepted presentation routes. No new abstract intake | Intentionally adapted |
| Timeline | Interactive month calendar | Month controls lacked clear selection context | Selected month heading, accessible labels and chronological event display | Corrected during this task |
| Countdown | Live time to target | Existing configured or next event target | Preserved clock and clarified WIB including fallback date | Matches approved design |
| Venue | Location, links and supporting media | Conditional venue data | Retained meaningful content and media, synchronized anchors with visibility | Matches approved design |
| Contact | Usable contact channels | Existing optional contacts | Shared visible anchors and actual contact destinations, no sample contacts | Matches approved design |
| Sponsors | Ordered tiers, logos and supporting media | One link could displace another | Independent banner and video links, materials page, Platinum, Gold and Silver order and existing publication rules | Corrected during this task |
| Footer | Section, participant and institutional links | Incomplete shortcuts | Shared conditional section links, timeline and real participant routes, institutional credits | Corrected during this task |
| Booklet | Conference-specific download | No reliable public edition binding | No arbitrary edition URL or empty link | Deferred because of backend dependency |
| Participant navigation | Grouped portal with current destination | Simplified shell | Desktop sidebar and mobile disclosure, route-aware registration, competition and account groups | Intentionally adapted |
| Sign-in, signup, profile, profile completion and password management | Consistent account flows | Separate Django forms | Shared light shell and login-aware links. Retain authentication, form errors and redirects | Intentionally adapted |
| Catalogue and ticket selection | Browsable options and illustrated event detail | Separate selection with sparse context | Catalogue introduction, poster and official title, real prices, stock and quantity forms | Corrected during this task |
| Cart and checkout | Clear order summary and payment step | Cart and transfer proof forms | Shared shell, omit placeholder payment copy. Existing checkout and payment verification remain authoritative | Intentionally adapted |
| My Purchase | Discoverable history and status | Less specific history presentation | Direct link, pending and confirmed states, existing order ownership | Corrected during this task |
| My Tickets and QR | Accessible ticket list and QR detail | Existing list and QR route | Active My Tickets navigation, omit blank location, preserve QR and staff POST check-in | Intentionally adapted |
| Scientific forms | New entry and accepted presentation paths | Separate server forms | Date and switch aware links, accepted-only empty state, preserve bound errors and Drive links | Intentionally adapted |
| Invoice and guarantee letter | Preview financial actions | No corresponding lifecycle or protected delivery | No controls until invoice state, access checks and protected storage exist | Deferred because of backend dependency |

No extra owner design choice was required. Programme publication and registration dates remain metadata. Presentation changes do not enforce booking eligibility.

## Schema and compatibility

- `WelcomingSpeech.category = models.CharField(max_length=120, blank=True, default="")`
- `SymposiumFaculty.topic = models.CharField(max_length=255, blank=True, default="")`

`tickets/migrations/0007_welcome_category_faculty_topic.py` follows 0006 and contains only two AddField operations. Both old and new records get empty strings by default. No inference, edition assignment or other schema change. Existing admin forms expose both fields. The SQLite historical migration test compared seeded records and relationships across 0006 to 0007, including media paths, quotes, ordering, publication, landing selections, programme, transactions and edition configuration. Reversing drops the two columns and loses values entered in them.

## Verification and screenshots

Python 3.12.14 and Django 4.2.16 with jump_project.test_settings, in-memory SQLite, temporary media and local email. Python 3.11 was unavailable. Baseline 82 of 83 passed. Final 89 of 90 passed with zero errors. The same BookingTests.test_staff_confirmation_generates_one_qr_per_seat_even_on_retry assertion received two confirmation emails instead of one. All 35 focused tests passed. System checks and migration drift checks were clean.

```sh
python manage.py check --settings=jump_project.test_settings
python manage.py makemigrations --check --dry-run --settings=jump_project.test_settings
python manage.py test tickets.test_content_metadata tickets.test_content_publication tickets.test_frontend tickets.test_edition_migration --settings=jump_project.test_settings
python manage.py test --settings=jump_project.test_settings
git diff --check
```

The separate screenshot archive contains `fidelity/reference`, `before`, `after` and `compare`. Open `compare/hero.jpg`, `welcome.jpg`, `workshops.jpg`, `faculty.jpg`, `sponsors.jpg` and `desktop-purchase.jpg` or `mobile-purchase.jpg` for three-way comparisons. Under `after`, use desktop- or mobile- with home, hero, about, welcome, symposium, workshops, faculty, filtered, registration, catalogue, selection, abstracts, science, timeline, venue, contact, sponsors, footer, participant-menu, login, signup, reset, profile, password, cart, checkout, purchase, tickets, qr, submission, presentation, empty and partners, followed by .jpg. Captures use synthetic content, including illustrative portraits and posters. Empty and account captures also exercise a fixture with optional content disabled.

Chromium rendered the reference and Django at 1440×1020, 1280×800, 768×1024, 390×844 and 360×800. The updated pages showed no detected horizontal overflow or broken local images. Checked menu focus and Escape, desktop hover and focus, mobile workshop taps, nine workshops, long titles and speeches, six eligible faculty, combined category and topic search, counts, no results and reset, two sponsor links, calendar switching, countdown, participant navigation and current page. Checked homepage anchors, local destinations and empty sponsor and hidden section states. This was viewport emulation with reduced motion and external requests blocked. Live third-party services, physical devices, full-motion performance and production MySQL were outside the verification.

## File inventory

| Path | Purpose |
|---|---|
| docs/frontend-design-fidelity.md | Comparison, evidence and limitations |
| tickets/models.py | Optional speaker category and faculty topic |
| tickets/migrations/0007_welcome_category_faculty_topic.py | Two additive columns |
| tickets/content.py | Published faculty grouping and category options |
| tickets/views.py | Workshop introduction and current competition time context |
| tickets/templatetags/custom_filters.py | Meaningful text helper for templates |
| tickets/templatetags/participant.py | Resolve account and submission links and active routes |
| static/jump/site.css | Responsive public presentation, keyboard focus and light participant layout |
| static/jump/site.js | Menu behavior, faculty filtering, calendar and participant disclosure |
| templates/index.html | About statistics, registration paths and competition deadlines |
| templates/Workshops.html | Conditional directory introduction |
| templates/scicom.html | Competition guidance, availability and entry paths |
| templates/jump/base.html | Global navigation and footer |
| templates/jump/section_links.html | Shared optional anchors |
| templates/jump/welcome.html | Optional speaker category |
| templates/jump/event.html | Programme price and availability |
| templates/jump/workshops.html | Preview metadata and venue handling |
| templates/jump/faculty.html | Group headings, searchable metadata and results |
| templates/jump/sponsors.html | Independent sponsor materials |
| templates/jump/timeline.html | Calendar labels and local time |
| templates/jump/portal.html | Shared participant shell |
| templates/jump/participant_nav.html | Grouped desktop and mobile navigation |
| templates/jump/registration.html | Catalogue guidance |
| templates/jump/options.html | Conditional selection metadata |
| templates/tickets/ticket_detail.html | Selection poster, title and pricing |
| templates/tickets/checkout.html | Conditional payment instructions |
| templates/tickets/order_history.html | Purchase labels and status |
| templates/tickets/ticket_booked_detail.html | Conditional QR ticket venue |
| templates/tickets/submit_accepted_abstract.html | Empty presentation state and retained form errors |
| tickets/test_content_metadata.py | Field defaults and validation |
| tickets/test_edition_migration.py | Historical migration compatibility |
| tickets/test_content_publication.py | Public rendering, eligible groups and links |
| tickets/test_frontend.py | Portal routes, active states and submission availability |

## Dependencies

After review, Phase 02A.4 should add nullable conference edition relationships and prepare historical classification. Subsequent work includes reviewed classification, edition-aware website context and booklet, shared publication and registration eligibility, committee management and completion of scientific workflows. Invoice-first registration and guarantee letters need protected financial documents before uploads. Booking integrity, concurrency, expired-cart cleanup, confirmation email reliability, MySQL testing and a production migration rehearsal remain prerequisites for release.
