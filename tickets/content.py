"""Read-only presentation helpers for the current, pre-edition public pages."""
import re

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db.models import Case, When

from .models import Sponsor, WelcomingSpeech


def text(value):
    value = (value or "").strip()
    return "" if value.casefold() == "sample description" else value


def public_sponsors():
    tier = Case(
        When(category=Sponsor.LARGE, then=0),
        When(category=Sponsor.MEDIUM, then=1),
        When(category=Sponsor.SMALL, then=2),
        default=3,
    )
    sponsors = Sponsor.objects.filter(is_published=True).order_by(tier, "display_order", "pk")
    return [
        {"category": sponsor.category, "name": text(sponsor.name), "image": sponsor.image,
         "banner": sponsor.banner, "youtube_video_id": text(sponsor.youtube_video_id)}
        for sponsor in sponsors if text(sponsor.name) or sponsor.image
    ]


def public_speeches(landing=None):
    source = landing.welcoming if landing is not None else WelcomingSpeech.objects
    speeches = source.filter(is_published=True).order_by("display_order", "pk")
    return [
        {"pk": person.pk, "name": text(person.name), "title": text(person.title),
         "category": text(person.category), "image": person.image, "quote": person.quote.strip(), "speech": person.speech}
        for person in speeches if text(person.name) and text(person.speech)
    ]


def faculty_context(page):
    people = []
    groups = {}
    if page:
        for person in page.faculties.filter(is_published=True).order_by("display_order", "pk"):
            if not text(person.name):
                continue
            category = text(person.scientific_category) or "General faculty"
            key = category.casefold()
            group = groups.setdefault(key, {"key": key, "name": category, "people": []})
            member = {
                "name": text(person.name), "image": person.image, "title": text(person.title),
                "institution": text(person.institution), "role": text(person.role),
                "topic": text(person.topic),
            }
            people.append(member)
            group["people"].append(member)
    return {"faculties": people, "faculty_groups": list(groups.values())}


def venue_info(page):
    if not page:
        return None
    name = text(page.venue_name)
    link = text(page.venue_booking_link)
    if link:
        try:
            URLValidator(schemes=["http", "https"])(link)
        except ValidationError:
            link = ""
    if name or link or page.venue_image:
        return {"name": name, "link": link, "image": page.venue_image}


def contacts(about):
    phones, emails = [], []
    if about:
        for entry in about.whatsapp_numbers.all():
            number = text(entry.number)
            digits = re.sub(r"[\s().-]", "", number).removeprefix("+")
            if re.fullmatch(r"[1-9][0-9]{6,14}", digits):
                phones.append({"name": text(entry.name), "number": number, "digits": digits})
        for entry in about.email_contact.all():
            address = text(entry.email)
            try:
                validate_email(address)
            except ValidationError:
                continue
            emails.append({"name": text(entry.name), "email": address})
    return {"phones": phones, "emails": emails}
