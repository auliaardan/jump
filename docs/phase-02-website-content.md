# Phase 02A.4 — Single-conference website content

This decision supersedes the multi-edition roadmap. ConferenceEdition and ConferenceSiteSettings remain dormant. Annual reset requires separate backups and review. This increment performs no reset.

## Editing

Use the grouped Website content form in Django admin. Row 1 is the only supported identity. A fixed key, database check and ORM guards protect it. The admin disables deletion and a second add. GET requests never create the row. If it is absent, approved fallback copy, automatic timing and the existing all-published speech fallback remain available. When first creating the row, select the desired speeches and faculty explicitly.

| Django field | Names |
|---|---|
| PositiveSmallIntegerField, fixed PK | id |
| TextField | hero_description, about_intro, about_left_text, about_right_text, symposium_intro, symposium_details, at_a_glance_text, workshop_intro, workshop_details, registration_description, registration_instructions, scientific_intro, scientific_details, venue_address |
| CharField(100) | about_heading, about_left_heading, about_right_heading |
| CharField(200) | venue_name, countdown_title |
| ImageField | about_image_1, about_image_2, about_image_3, about_image_4, about_image_5, flyer_image, at_a_glance_image, venue_image |
| URLField(1000), HTTP or HTTPS | venue_maps_url, venue_booking_url, booklet_url |
| ManyToManyField | welcoming, faculties, whatsapp_numbers, email_contact |
| BooleanField, default true | show_welcoming_speeches, show_faculty, show_venue, show_contacts, show_sponsors, show_booklet |
| CharField(10), default automatic | countdown_mode |
| DateTimeField, optional except in custom mode | countdown_target |

Copy, URLs and images can be blank. The About headings label existing editorial cards. Branding, section titles and ordering remain in code. New faculty can be created without a legacy page, then selected in Website content. Publication and editorial ordering still belong to each repeatable record. Homepage flags control eligible sections and local anchors. About retains all published speeches and selected contacts. Symposium retains the selected faculty and venue. Sponsors retains all published sponsors. The global booklet link requires both its flag and a usable URL.

## Import and ambiguities

0008 creates the singleton and associations. The old faculty page key remains intact, optional, non-editable and SET_NULL. Legacy page and timer controls are retired. Obsolete page deletion signals were removed to avoid deleting shared media or accessing nonexistent fields. Forms and booking signals require no legacy page edits.

0009 selects the highest primary key independently for each legacy page, matching previous last-row reads. It copies meaningful About copy and five gallery paths, falling back to the landing introduction when needed. It copies landing flags and explicit speech membership, including an empty selection. Without a landing page it snapshots all speeches when importing other content. The selected symposium supplies its faculty, copy, flyer, programme and venue. Workshops supply both text sections. Contacts retain the selected About memberships. Draft membership is preserved and publication checked on display. The landing sponsor association stays archived because the site displays all published sponsors.

Older rows, unused landing artwork and copy, invalid booking links and ambiguous registration references remain available in the old tables for manual review. No guessing from legacy marketing blocks, no placeholder imports and no media copying. If there are no page sources or future timer, no row is necessary. The import skips an existing singleton. Reversing 0009 leaves it intact. Back up before reversing 0008, which would drop the new content and require resolving any faculty without a legacy page.

## Countdown and verification

The earliest future legacy timer, with primary key as tie-breaker, becomes custom. Other timers stay archived. Automatic chooses the first published Seminar in symposium category by display_order, date, pk before testing expiry. It follows schedule edits and stops at start, with no switch to a workshop or later session. Custom requires a target, accepts an optional title and stops without fallback. Hidden suppresses only the clock. Inputs and display use Asia/Jakarta. Publication here selects the clock only. Registration and scientific eligibility have not changed.

Isolated SQLite testing compared all legacy tickets tables including join rows, transactions and media paths across 0007 to 0009. All 44 focused tests passed. Full suite 98 of 99 passed with only the existing duplicate confirmation email assertion failing. Chromium verified ticking, expiry, calendar independence and booklet links. MySQL DDL, locks and constraint enforcement require separate rehearsal. Older MySQL versions may ignore CHECK constraints. Use supported ORM and admin operations.
