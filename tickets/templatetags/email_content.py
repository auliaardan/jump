from django import template
from django.conf import settings

from tickets.models import SciComSettings

register = template.Library()


@register.simple_tag
def email_site():
    return f"https://{settings.SITE_DOMAIN.rstrip('/')}"


@register.simple_tag
def presentation_deadline():
    return SciComSettings.objects.filter(pk=1).values_list("presentation_submission_deadline", flat=True).first()
