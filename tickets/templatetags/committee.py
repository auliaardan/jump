from django import template
from django.urls import reverse

register = template.Library()


@register.simple_tag
def committee_links(request):
    current = request.resolver_match.url_name
    if current in ("attendance_detail", "staff_checkin"):
        current = "attendance_dashboard"
    routes = [
        ("Overview", "admin_dashboard"),
        ("Orders & verification", "committee_orders"),
        ("Workshop capacity", "committee_capacity"),
        ("Attendance", "attendance_dashboard"),
        ("Scientific competition", "scicom_dashboard"),
        ("Accepted submissions", "accepted_submissions_dashboard"),
        ("Exports", "committee_exports"),
    ]
    return [(title, reverse(route), current == route) for title, route in routes]
