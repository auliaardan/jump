# JUMP 2027 committee workspace

Start at `/admin_dashboard/`. The shared navigation requires active staff membership. The desktop sidebar becomes a horizontally scrollable menu on small screens. Tables support local search, sorting and paging. Attendance details use server-side filters shared with their spreadsheet export.

## Operational boundaries

- Registration confirmation converts cart reservations into booked seats and fixes the invoice total after discounts. My Purchase provides the invoice, HTML download, print/PDF action and document upload. Owners can cancel before payment proof submission or guarantee approval. Cancellation restores booked seats and discount availability.
- In Orders & verification, open the submitted document before confirming. Confirmation issues the order's QR tickets. The overview sums payment proofs on confirmed orders. An approved guarantee letter leaves the invoice amount outstanding and contributes zero to that sum. The order exports include invoice total, document type and registration status after the existing columns.
- Migration 0010 moves referenced payment files from public media to `ORDER_DOCUMENT_ROOT` while retaining their database names. Use a persistent directory outside all web-served roots, writable by Django. The production default is `/home/jumpcom/private_documents`. Back up the database and both file locations together before applying this one-way migration. Invoice and document downloads check ownership or active staff membership.
- Scientific settings show both switches and dates. The action uses the existing mode toggle. Independent submission-type controls and a new closed mode from the preview are unavailable. Acceptance editing links to the existing Django admin only for users with the existing change permission. Notifications remain manual.
- Publish each programme and its ticket categories separately. Drafts are hidden from public listings, event details, the calendar and minimum prices. A published programme can be viewed outside the registration window. Registration opens at the start time and closes at the closing time (WIB), at the latest after the last event day. When both fields are blank, sales run through that day. Both add-to-cart and checkout enforce the window. Remove unavailable cart lines before checkout. Existing orders, issued tickets and manual staff issuance are preserved. The existing automatic countdown uses published symposia. Category capacity includes booked and reserved seats. Staff can discard unsaved rows only. Persisted categories stay attached to their event.
- Website content edits apply to the selected group. Select people and contacts from that page or their individual editors. Publication, section visibility and selection all still apply. About JUMP shows all published speeches. Sponsor tiers map Large, Medium and Small to Platinum, Gold and Silver.
- The event editor uses the existing poster upload processing only on new uploads. Editing a venue or category leaves the stored poster untouched.

## Payments and discounts

Use Payment instructions to review bank transfer details. Changes apply only to new invoices. Migration 0011 saves the instructions visible at migration time on existing orders. Earlier revisions cannot be recovered. Discount codes have a percentage, a validity interval in WIB and a usage limit. Set the limit equal to the used count to stop further use. Cancelling a discounted invoice can restore availability, so end the validity period to retire a code permanently.

The current homepage uses introductions and individual programme records. The standalone /seminars/ and /workshops/ templates can still show older descriptions, flyers, at-a-glance material and workshop images. Check these pages for outdated material before launch. Their archived fields are preserved outside the committee editor. Edition selection does not control the 2027 branding.

## Verification

Use `jump_project.test_settings` for synthetic SQLite records, temporary media and local email.

    python manage.py check --settings=jump_project.test_settings
    python manage.py makemigrations --check --dry-run --settings=jump_project.test_settings
    python manage.py test tickets.test_committee tickets.test_admin_access tickets.test_website_content tickets.test_content_publication tickets.test_frontend --settings=jump_project.test_settings
    python manage.py test --settings=jump_project.test_settings

Use a staging copy for MySQL concurrency, hosting and outbound mail tests.
