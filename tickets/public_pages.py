"""Public search metadata and caching boundaries for participant records."""
import json
from xml.etree import ElementTree as ET

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.html import strip_tags

from .content import contacts, text, website_content
from .models import Seminar

PAGES = {
    "seminar_list": "Explore Jakarta Urology Medical Update 2027, including symposium dates, practical workshops, faculty and registration in Jakarta.",
    "seminar_page": "Explore the JUMP 2027 urology symposium programme, dates, venues and registration options in Jakarta.",
    "workshop_page": "Compare practical urology workshops at JUMP 2027, with dates, venues, ticket categories and availability.",
    "registration": "Choose a JUMP 2027 symposium or workshop, review ticket prices and register for Jakarta Urology Medical Update.",
    "faculties": "Meet the JUMP 2027 faculty and explore their clinical interests, institutions and scientific topics.",
    "sponsors": "Meet the organisations supporting Jakarta Urology Medical Update 2027.",
    "scicom_page": "Find JUMP 2027 scientific competition deadlines, submission guidelines and presentation requirements.",
    "participant_guidelines": "Review JUMP 2027 scientific submission guidelines and download presentation materials.",
    "privacy": "Learn how JUMP handles account, registration, payment and scientific submission data and how to contact the organisers.",
}


def absolute(path):
    return f"https://{settings.SITE_DOMAIN.rstrip('/')}{path}"


def metadata(request):
    match = request.resolver_match
    if not match:
        return {}
    name = match.url_name
    if name not in PAGES and name != "seminar_detail":
        return {}
    return {
        "canonical": absolute(reverse(name, kwargs=match.kwargs)),
        "description": PAGES.get(name, ""),
        "share_image": absolute(static("jump/jump.webp")),
    }


def event_metadata(event):
    description = strip_tags(text(event.description) or "").strip() or f"{event.title} at JUMP 2027 in Jakarta."
    data = {
        "@context": "https://schema.org", "@type": "Event", "name": event.title,
        "description": description, "startDate": timezone.localtime(event.date).isoformat(),
        "url": absolute(reverse("seminar_detail", args=[event.pk])),
    }
    if event.end_date:
        data["endDate"] = timezone.localtime(event.end_date).isoformat()
    if event.location:
        data["location"] = {"@type": "Place", "name": event.location}
    if event.image:
        data["image"] = absolute(event.image.url)
    # Keep user-supplied text inside the JSON script element.
    return {"description": description[:160], "event_json": json.dumps(data).replace("<", r"\u003c")}


def sitemap(request):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    paths = [reverse(name) for name in PAGES]
    paths.extend(reverse("seminar_detail", args=[pk]) for pk in
                 Seminar.objects.filter(is_published=True).values_list("pk", flat=True))
    for path in paths:
        ET.SubElement(ET.SubElement(root, "url"), "loc").text = absolute(path)
    return HttpResponse(ET.tostring(root, encoding="utf-8", xml_declaration=True), content_type="application/xml")


def robots(request):
    return HttpResponse(f"User-agent: *\nAllow: /\nSitemap: {absolute(reverse('sitemap'))}\n", content_type="text/plain")


def privacy(request):
    page = website_content(request)
    return render(request, "jump/privacy.html", contacts(page if page and page.show_contacts else None))


def response_privacy(get_response):
    def middleware(request):
        response = get_response(request)
        match = request.resolver_match
        if match and match.url_name not in PAGES and match.url_name not in {"seminar_detail", "robots", "sitemap"}:
            response["X-Robots-Tag"] = "noindex, nofollow"
            add_never_cache_headers(response)
        elif getattr(request, "user", None) and request.user.is_authenticated:
            add_never_cache_headers(response)
        return response
    return middleware
