# Phase 02A.3 editorial content

## Database transition

Migration `tickets.0005_content_metadata` follows 0004. It adds 14 non-null
fields on four existing models. Three subsequent AlterField operations switch
publication defaults to False after initializing existing rows to True.

| Model | Field | Django definition | Legacy value |
| --- | --- | --- | --- |
| Sponsor, WelcomingSpeech | display_order | PositiveIntegerField(default=0) | 0 |
| Sponsor, WelcomingSpeech, SymposiumFaculty | is_published | BooleanField(default=False) | True |
| SymposiumFaculty | institution | CharField(max_length=200, blank=True, default="") | empty |
| SymposiumFaculty | scientific_category | CharField(max_length=120, blank=True, default="") | empty |
| SymposiumFaculty | role | CharField(max_length=120, blank=True, default="") | empty |
| landing_page | show_welcoming_speeches, show_faculty, show_venue, show_contacts, show_sponsors, show_booklet | BooleanField(default=True) each | True |

Faculty retains its existing display_order, symposium_page, name and professional
title. Institution is the affiliation, scientific_category the directory group,
and role the conference responsibility. No values are inferred. Model forms
trim surrounding whitespace without changing case. Sponsor, speech and landing
page saves compress newly uploaded images only, leaving existing files alone
when publication or visibility changes.

The isolated SQLite test applies 0005 to a synthetic 0004 database and compares
all seeded columns by primary key, including both landing-page join tables,
media paths, faculty order, programme metadata, edition selection, purchases,
inventory and scientific submissions. Forward and reverse comparisons passed.
Rollback loses new editorial metadata. No historical edition assignment occurs.
MySQL DDL, locking and production data quality require separate rehearsal.

## Public content rules

The latest legacy landing page, symposium page and About record remain the
sources. No public read initializes these records. Homepage switches affect
only the homepage. With no landing page, optional sections are enabled when
eligible content exists. Navigation uses local anchors only when the same
section renders. The legacy Welcome shortcut goes to About. Footer links to
dedicated pages remain available.

* Sponsor publication is live on the homepage and dedicated page. Both use
  all published sponsors with a meaningful name or logo. Large maps to
  Platinum, Medium to Gold and Small to Silver. An explicit tier rank precedes
  display_order and primary key. Banners and YouTube links remain supported.
  An empty dedicated page displays an announcement. The landing_page.sponsor
  relationship remains intact for future edition-aware curation.
* Faculty publication is live for the selected symposium page on the homepage
  and symposium route. A name is required for display. Cards follow existing
  display_order then primary key. The browser searches the rendered name,
  designation, institution, scientific category and role. Category buttons use
  trimmed, case-insensitive groups from eligible cards in first appearance
  order. The first approved spelling is retained. All faculty removes the
  category restriction. Clear filters resets both controls. Unpublished
  content never enters the directory markup.
* Published speeches require a name and address and sort by display_order then
  primary key. An existing landing page limits the homepage to its explicit
  welcoming selection, including an empty one. Only a missing landing page
  falls back to all published speeches. About always shows all eligible
  published addresses. Both pages now show the full text and portrait inline.
  Migration 0006 adds an optional quote (TextField, blank=True, default="").
  Editors supply this separately in admin. Existing addresses retain an empty
  quote and no speech text is extracted.
* Blank text and Sample Description are ignored after trimming, without
  updating stored values. Venue requires a name, image or valid HTTP(S)
  booking URL. Contacts require a Django-valid email or a WhatsApp number
  with 7–15 digits starting with a nonzero digit after removing formatting.
  These checks cannot confirm delivery or live links. Review legacy defaults
  and actual contact details separately.
* show_welcoming_speeches, show_faculty, show_sponsors, show_venue and
  show_contacts are operational. show_booklet is reserved and read-only in
  technical admin. ConferenceEdition.booklet_url remains the only booklet
  source. Rendering waits for authoritative edition-aware website context.

Technical admin exposes the three editorial publication flags, ordering,
faculty metadata and five live homepage switches. Programme and category
publication and registration windows are read-only in admin and still do
not restrict registration. No committee dashboard or booking changes are
included.

## Verification

With jump_project.test_settings, 39 focused tests passed. The full suite
returned 79 passes, one pre-existing duplicate confirmation email failure and
zero errors. Django checks reported no issues and no migration drift. Chromium
at 1440 × 1050 and 390 × 844 passed sponsor order, filter combinations,
keyboard category selection, no results, clearing, light dialog, hidden
sections, dedicated page access and horizontal overflow checks. Fixtures
were synthetic. Browser samples used text-only sponsor tiles and faculty
cards. Django tests checked media paths, generated upload handling and links.
No external video playback, MySQL concurrency or production access was tested.

## Remaining work

1. Nullable edition relationships.
2. Historical classification preparation.
3. Edition-specific scientific competition settings.
4. Shared edition-aware website context.
5. Shared programme publication and registration eligibility policy.
6. Committee dashboard implementation.
7. Remaining booking and security reliability work.
8. Invoice-first registration and protected financial documents.
9. Final MySQL verification and production migration rehearsal.

Protect financial documents before enabling guarantee-letter uploads. Resolve
booking concurrency and outstanding security issues before production readiness.
