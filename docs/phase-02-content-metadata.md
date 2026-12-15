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
