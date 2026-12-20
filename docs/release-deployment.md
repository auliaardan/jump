# JUMP 2027 release and deployment runbook

Applies to `jump2027-development` deploying over production `track-django-migrations`
(`5032bdb`, tickets migrations 0001–0002). Do not run any step against production
without the organiser's release approval.

## Verified before release

- Python 3.11.18, Django 4.2.16, pinned requirements, mysqlclient 2.2.4.
- `check`, `makemigrations --check` and the full suite on SQLite (111/111).
- The same suite on disposable MySQL 8.0.46 and MariaDB 10.6.28: 104/104. The seven
  `test_edition_migration` cases assert SQLite by design and do not run on MySQL.
- Upgrade rehearsal on both engines. The schema came from the production branch, with
  synthetic users, orders, proofs, tickets, carts and submissions. Migrations
  0003–0010 then ran with DEBUG off. All existing rows and seat counters were unchanged.
  Proof files moved from `MEDIA_ROOT/payment_proofs/` to `ORDER_DOCUMENT_ROOT`
  with directory mode 700 and file mode 600. Seminar images and QR codes stayed
  in public media. A proof row whose file was already missing was skipped. A
  second `migrate` was a no-op.
- `collectstatic` with manifest storage and `remove_expired_cartitems`.

Not verified: the production database version, SQL mode and applied migrations,
real SMTP delivery, Apache rules and behaviour under concurrent load.

## Publication and invoice update

Migration 0011 adds the invoice instruction snapshot. It was tested separately on SQLite. Rehearse on the hosting database engine before release. Verify the current PaymentMethod before migrating as existing invoices retain that text. Check programme and category publication flags in Programme management. Entries created as drafts after migration 0004 will now be hidden. Verify the registration dates in WIB and the scientific deadlines in the separate scientific settings.

Confirm SITE_DOMAIN is the public host without a scheme or path. After collectstatic and restart, verify /robots.txt, /sitemap.xml, the new icons, public contact details on /privacy/ and the canonical domain. Confirm the privacy notice with the organiser, including retention requirements and a monitored contact channel. Purge any full-page caches of old programme listings.

## Pre-deployment

1. Schedule a short quiet window and announce it. Registrations made after the
   backup are lost if you must roll back.
2. Record the current state from the hosting checkout:

       cd /home/jumpcom/django
       git status --short; git log -1 --format=%H
       python manage.py showmigrations tickets accounts
       pip freeze > ~/pre-2027-freeze.txt

   Expect tickets 0001–0002 applied. Preserve the local edits the owner reported:
   `passenger_wsgi.py`, `staticfiles/`, `tmp/` and the stray untracked file.
3. **Back up the database and media together**, then verify both archives and copy them off the server:

       mysqldump --single-transaction --routines --triggers -u USER -p DBNAME | gzip > ~/backup/jump-$(date +%F).sql.gz
       tar -czf ~/backup/media-$(date +%F).tar.gz -C /home/jumpcom/public_html media
       tar -czf ~/backup/app-$(date +%F).tar.gz -C /home/jumpcom django   # includes .env
       gunzip -t ~/backup/jump-*.sql.gz && tar -tzf ~/backup/media-*.tar.gz > /dev/null

4. Count the documents that will move:

       ls /home/jumpcom/public_html/media/payment_proofs | wc -l
       python manage.py shell -c "from tickets.models import PaymentProof as P; print(P.objects.exclude(proof='').count())"

5. Create the private directory outside every web root:

       mkdir -p /home/jumpcom/private_documents && chmod 700 /home/jumpcom/private_documents

   To use another path, set `ORDER_DOCUMENT_ROOT` in `.env`. It must not be inside `public_html`.
6. **Confirm `.env` has DEBUG unset or false.** `MEDIA_ROOT` depends on DEBUG. With
   DEBUG on, migration 0010 looks in the project's `media/` folder, finds nothing and
   leaves every proof in public media.

## Deployment

7. Update the code once the merge is approved, keeping the hosting edits from step 2.
   Install requirements with the cPanel Python 3.11 application environment.
8. Run the checks and the migrations:

       python manage.py check --deploy
       python manage.py migrate --plan      # expect through tickets 0011, depending on starting state
       python manage.py migrate
       python manage.py collectstatic --noinput
       touch tmp/restart.txt               # Passenger restart

9. Verify the document move. The private file count should equal the step 4 file
   count. `public_html/media/payment_proofs` should hold no proofs, and an old
   public proof URL should return 404.
   A committee account must be able to open a legacy proof from Orders & verification.
10. Run a smoke test with a test participant account: homepage, programme, add two
    categories, check out, download the invoice, then cancel the invoice. Confirm the
    seats return in Capacity. Check a ticket link while signed out; it should redirect to login.
11. Fix the daily cart cleanup. The existing cron job calls a missing
    `remove_expired_cartitems.sh`. Point it at the management command, using
    the application's actual virtualenv path:

        0 0 * * * cd /home/jumpcom/django && /home/jumpcom/virtualenv/<app>/3.11/bin/python manage.py remove_expired_cartitems >> /home/jumpcom/logs/cart-cleanup.log 2>&1

## Recovery

Migration 0010 has no reverse. Do not run `migrate tickets 0009`. MySQL DDL is
not transactional, so a failure can leave a partly altered schema.

1. Stop traffic: maintenance page, or stop the application in cPanel.
2. Recreate the database from the dump: `gunzip -c jump-DATE.sql.gz | mysql -u USER -p DBNAME`
   into an emptied database.
3. Restore media: `tar -xzf media-DATE.tar.gz -C /home/jumpcom/public_html`.
   Then remove `/home/jumpcom/private_documents/payment_proofs`.
4. Check out `5032bdb` and restore the application archive's `.env` and hosting edits, then restart Passenger.

If 0010 stopped after moving files, rerunning `migrate` with the same settings is
safe. The move skips files already moved and refuses conflicting copies. Use this
only when the cause is understood, such as a permissions error. Otherwise restore.

## Known operational limits

- Invoices book seats immediately. Only the participant can cancel an unpaid
  invoice. Deleting an Order in Django admin does not restore seats. The
  committee should follow up abandoned invoices and adjust capacity if needed.
- Participant emails use `admin@jakartaurologymedicalupdate.com` as sender. Confirm the SMTP account may send as that address.
- `staticfiles/` is tracked in git. `collectstatic` on the server changes tracked files.
