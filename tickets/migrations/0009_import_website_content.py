"""Take a one-time snapshot without running legacy image processing or saves."""
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import migrations
from django.utils import timezone


def meaningful(value):
    value = (value or "").strip()
    return "" if value.casefold() == "sample description" else value


def import_content(apps, schema_editor):
    db = schema_editor.connection.alias

    def rows(model):
        return apps.get_model("tickets", model).objects.using(db)

    if rows("WebsiteContent").exists():
        return
    landing, about, symposium, workshop = [
        rows(name).order_by("pk").last()
        for name in ("landing_page", "about_us", "seminars_page", "workshops_page")
    ]
    timer = rows("SymposiumCountdown").filter(date__gt=timezone.now()).order_by("date", "pk").first()
    if not any((landing, about, symposium, workshop, timer)):
        return

    data = {"about_intro": meaningful(about and about.text_section_one)
            or meaningful(landing and landing.text_section_one)}
    if landing:
        for field in ("show_welcoming_speeches", "show_faculty", "show_venue",
                      "show_contacts", "show_sponsors", "show_booklet"):
            data[field] = getattr(landing, field)
    if about:
        data["about_heading"] = meaningful(about.header_section_two)
        for side in ("left", "right"):
            data[f"about_{side}_heading"] = meaningful(getattr(about, f"subheader_section_two_{side}"))
            data[f"about_{side}_text"] = meaningful(getattr(about, f"text_section_two_{side}"))
        for i in range(1, 6):
            data[f"about_image_{i}"] = getattr(about, f"image_section_two_{i}").name or ""
    if symposium:
        data.update(symposium_intro=meaningful(symposium.text_section_one),
                    symposium_details=meaningful(symposium.text_section_two),
                    at_a_glance_text=meaningful(symposium.at_a_glance_text),
                    venue_name=meaningful(symposium.venue_name))
        for field in ("flyer_image", "at_a_glance_image", "venue_image"):
            data[field] = getattr(symposium, field).name or ""
        link = meaningful(symposium.venue_booking_link)
        if link:
            try:
                URLValidator(schemes=["http", "https"])(link)
            except ValidationError:
                pass  # The original value remains on the legacy record for review.
            else:
                data["venue_booking_url"] = link
    if workshop:
        data.update(workshop_intro=meaningful(workshop.text_section_one),
                    workshop_details=meaningful(workshop.text_section_two))
    if timer:
        data.update(countdown_mode="custom", countdown_title=meaningful(timer.title),
                    countdown_target=timer.date)

    page = rows("WebsiteContent").create(pk=1, **data)

    def copy_links(destination, source):
        # Explicit database alias also works on isolated migration-test connections.
        manager = getattr(page, destination)
        manager.through.objects.using(db).bulk_create([
            manager.through(**{manager.source_field_name + "_id": page.pk,
                               manager.target_field_name + "_id": pk})
            for pk in source.using(db).values_list("pk", flat=True)
        ])

    copy_links("welcoming", landing.welcoming if landing else rows("WelcomingSpeech"))
    if symposium:
        copy_links("faculties", symposium.faculties)
    if about:
        copy_links("whatsapp_numbers", about.whatsapp_numbers)
        copy_links("email_contact", about.email_contact)


class Migration(migrations.Migration):
    dependencies = [("tickets", "0008_website_content")]
    operations = [migrations.RunPython(import_content, migrations.RunPython.noop)]
