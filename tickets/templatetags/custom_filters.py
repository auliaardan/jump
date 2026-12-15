from django import template

from tickets.content import text, web_link, website_content

register = template.Library()
register.filter("editorial_text", text)


@register.filter
def range_filter(value):
    return range(value)


@register.filter
def idr_format(value):
    try:
        value = float(value)
        return "Rp {:,.0f}".format(value).replace(",", ".")
    except (ValueError, TypeError):
        return value

@register.filter(name='add_class')
def add_class(field, css):
    existing_classes = field.field.widget.attrs.get('class', '')
    if existing_classes:
        new_classes = existing_classes + ' ' + css
    else:
        new_classes = css
    field.field.widget.attrs['class'] = new_classes
    return field

@register.filter
def endswith(value, suffix):
    if not value:  # handle None or empty
        return False
    return str(value).endswith(suffix)

@register.simple_tag
def event_booklet(request):
    page = website_content(request)
    return web_link(page.booklet_url) if page and page.show_booklet else ""
