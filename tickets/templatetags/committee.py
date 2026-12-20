from os.path import basename

from django import template
from django.urls import reverse

register = template.Library()
register.filter("filename", basename)


@register.simple_tag
def committee_links(request):
    current = request.resolver_match.url_name
    if current in ("attendance_detail", "staff_checkin"):
        current = "attendance_dashboard"
    section = request.resolver_match.kwargs.get("section")
    if current == "committee_manage":
        current = "committee_website" if section in ("phones", "emails") else section
        if section in ("guidelines", "gallery"):
            current = "scicom_dashboard"
    routes = [
        ("Overview", "admin_dashboard"),
        ("Orders & verification", "committee_orders"),
        ("Workshop capacity", "committee_capacity"),
        ("Programme management", "programme"),
        ("Discount codes", "discounts"),
        ("Payment instructions", "payments"),
        ("Sponsors", "sponsors"),
        ("Website content", "committee_website"),
        ("Faculty", "faculty"),
        ("Welcoming speeches", "speeches"),
        ("Attendance", "attendance_dashboard"),
        ("Scientific competition", "scicom_dashboard"),
        ("Accepted submissions", "accepted_submissions_dashboard"),
        ("Exports", "committee_exports"),
    ]

    def url(route):
        if route in ("discounts", "payments", "programme", "sponsors", "faculty", "speeches"):
            return reverse("committee_manage", args=[route])
        return reverse(route)

    return [(title, url(route), current == route) for title, route in routes]
