# JUMP 2027 committee workspace

Start at `/admin_dashboard/`. The shared navigation requires active staff membership. The desktop sidebar becomes a horizontally scrollable menu on small screens. Tables support local search, sorting and paging. Attendance details use server-side filters shared with their spreadsheet export.

## Operational boundaries

- Order totals use stored order-item prices before discounts. Proof amounts show the values recorded at checkout or manual issuance. The overview sums proof amounts on confirmed orders, including each proof when there are multiple. This is not a bank reconciliation.
- The existing confirmation, manual issuance, QR, check-in, scientific deadline, mode and export endpoints remain authoritative. Proof links still use existing media storage. The dashboard adds no invoice, settlement, guarantee, rejection or protected-document workflow.
- Scientific settings show both switches and dates. The action uses the existing mode toggle. Independent submission-type controls and a new closed mode from the preview are unavailable. Acceptance editing links to the existing Django admin only for users with the existing change permission. Notifications remain manual.
- Publication and registration dates are metadata for programmes and categories. They do not gate checkout or registration. The existing automatic countdown uses published symposia. Category capacity includes booked and reserved seats. Staff can discard unsaved rows only. Persisted categories stay attached to their event.
- Website content edits apply to the selected group. Select people and contacts from that page or their individual editors. Publication, section visibility and selection all still apply. About JUMP shows all published speeches. Sponsor tiers map Large, Medium and Small to Platinum, Gold and Silver.
- The event editor uses the existing poster upload processing only on new uploads. Editing a venue or category leaves the stored poster untouched.

## Verification

Use `jump_project.test_settings` for synthetic SQLite records, temporary media and local email.

    python manage.py check --settings=jump_project.test_settings
    python manage.py makemigrations --check --dry-run --settings=jump_project.test_settings
    python manage.py test tickets.test_committee tickets.test_admin_access tickets.test_website_content tickets.test_content_publication tickets.test_frontend --settings=jump_project.test_settings
    python manage.py test --settings=jump_project.test_settings

The 55 focused tests passed. Of 106 total tests, 105 passed. The existing retry test still reports a second order confirmation email. Chromium at 1440 × 1020 and 390 × 844 exercised navigation, dialogs, search, filters, uploads, saved edits and public rendering. Desktop also exercised capacity validation, confirmation, manual issuance, attendance, deadline changes and XLSX downloads. These checks do not establish MySQL concurrency behavior or external email delivery.
