"""Dedicated participant pages share the same navigation and active section."""
from django import template
from django.urls import reverse
from django.utils import timezone

from tickets.models import SciComSettings

register = template.Library()


@register.inclusion_tag("jump/participant_nav.html")
def participant_navigation(request):
    current = request.resolver_match.url_name

    def link(label, route, *related, fragment=""):
        return label, reverse(route) + fragment, current in (route, *related)

    registration = [
        link("Browse tickets", "registration", "seminar_detail"),
        link("Cart", "cart_detail"),
        link("Checkout", "checkout"),
        link("My Purchase", "order_history", "order_confirmed", "invoice", "upload_order_document"),
        link("My Tickets", "my_tickets", "ticket_booked_detail"),
    ]
    science = [link("Guidelines", "scicom_page", fragment="#scicom-rules")]
    settings = SciComSettings.objects.filter(pk=1).first()
    now = timezone.now()
    if settings and settings.accepting_new_submissions and now < settings.new_submission_deadline:
        science.append(link("New submission", "create_submission"))
    if settings and settings.accepting_presentation_submissions and now < settings.presentation_submission_deadline:
        science.append(link("Accepted presentations", "submit_accepted_abstract"))

    if request.user.is_authenticated:
        account = [
            link("My profile", "profile", "complete_profile"),
            link("Change password", "password_change", "password_change_done"),
        ]
    else:
        account = [
            link("Sign in", "login"),
            link("Create account", "signup"),
            link("Reset password", "password_reset", "password_reset_done",
                 "password_reset_confirm", "password_reset_complete"),
        ]
    return {"groups": [("Registration", registration), ("Scientific competition", science), ("Account", account)]}
