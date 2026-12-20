"""Staff-only presentation and editing for the existing conference models."""
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .committee_forms import (
    CONTENT_GROUPS, TIERS, CategoryForms, CompetitionImageForm, EmailForm, EventForm, FacultyForm,
    DiscountForm, PaymentForm, GuidelineForm, PhoneForm, SpeechForm, SponsorForm, content_form,
)
from .models import ImageForPage, Seminar, TicketCategory, WebsiteContent, WelcomingSpeech

SCIENCE_SECTIONS = {
    "guidelines": ("Submission guidelines", "guideline", GuidelineForm),
    "gallery": ("Scientific competition gallery", "image", CompetitionImageForm),
}
SECTIONS = {
    **SCIENCE_SECTIONS,
    "discounts": ("Discount codes", "discount code", DiscountForm),
    "payments": ("Payment instructions", "payment instructions", PaymentForm),
    "programme": ("Programme management", "event", EventForm),
    "sponsors": ("Sponsors", "sponsor", SponsorForm),
    "faculty": ("Faculty", "faculty member", FacultyForm),
    "speeches": ("Welcoming speeches", "speech", SpeechForm),
    "phones": ("WhatsApp contacts", "contact", PhoneForm),
    "emails": ("Email contacts", "contact", EmailForm),
}
ASSOCIATIONS = {"faculty": "faculties", "speeches": "welcoming", "phones": "whatsapp_numbers",
                "emails": "email_contact"}


def current_content(*, lock):
    rows = WebsiteContent.objects.all()
    if lock:
        rows = rows.select_for_update()
    page = rows.filter(pk=1).first()
    return page or WebsiteContent()


def save_content(page):
    # With no singleton the homepage shows all published speeches. Preserve
    # that selection when the first edit concerns an unrelated section.
    creating = page._state.adding
    page.save()
    if creating:
        page.welcoming.set(WelcomingSpeech.objects.all())


@staff_member_required
@require_http_methods(["GET", "POST"])
def website(request):
    group = request.GET.get("edit")
    context = {"heading": "Website content", "groups": CONTENT_GROUPS}
    if group is not None or request.method == "POST":
        if group not in CONTENT_GROUPS:
            raise Http404
        title, _ = CONTENT_GROUPS[group]
        with transaction.atomic():
            page = current_content(lock=request.method == "POST")
            form = content_form(group)(request.POST if request.method == "POST" else None,
                                       request.FILES or None, instance=page)
            if form.is_valid():
                form.save(commit=False)
                save_content(page)
                form.save_m2m()
                messages.success(request, f"{title} saved.")
                return redirect("committee_website")
            context.update(form=form, editor_title=title, group=group, noun="changes")
    return render(request, "committee/website.html", context)


@staff_member_required
@require_http_methods(["GET", "POST"])
def manage(request, section):
    if section not in SECTIONS:
        raise Http404
    heading, noun, form_class = SECTIONS[section]
    model = form_class._meta.model
    rows = model.objects.all()
    if section == "gallery":
        rows = rows.filter(category=ImageForPage.SCICOM)
    association = ASSOCIATIONS.get(section)
    context = {"heading": heading, "noun": noun, "section": section, "tiers": TIERS,
               "association": association}
    edit = request.GET.get("edit")
    if edit is not None or request.method == "POST":
        creating = edit == "new"
        if not creating and (not edit or not edit.isdecimal() or len(edit) > 18):
            raise Http404
        with transaction.atomic():
            data = request.POST if request.method == "POST" else None
            editable = rows.select_for_update() if data is not None else rows
            if section == "payments":
                instance = editable.last() or model(pay_method="")
                if creating != (instance.pk is None) or (not creating and str(instance.pk) != edit):
                    raise Http404
            else:
                instance = model() if creating else get_object_or_404(editable, pk=edit)
            if data is not None and "confirm_remove" in data:
                if creating or section not in SCIENCE_SECTIONS or data["confirm_remove"] != str(instance.pk):
                    raise Http404
                instance.delete()
                messages.success(request, f"{noun.capitalize()} removed.")
                return redirect("committee_manage", section=section)
            if data is not None and "publication" in data:
                if creating or not hasattr(instance, "is_published") or data["publication"] not in ("publish", "unpublish"):
                    raise Http404
                model.objects.filter(pk=instance.pk).update(is_published=data["publication"] == "publish")
                messages.success(request, "Publication status updated.")
                return redirect("committee_manage", section=section)

            if section in SCIENCE_SECTIONS:
                context["current_file"] = instance.pdf_file if section == "guidelines" else instance.image
            form = form_class(data, request.FILES or None, instance=instance)
            if creating and section in ("phones", "emails"):
                form.initial.update({field: "" for field in form.fields})
            categories = None
            if section == "programme":
                category_rows = TicketCategory.objects.order_by("display_order", "pk")
                if data is not None:
                    category_rows = category_rows.select_for_update()
                categories = CategoryForms(data, instance=instance, prefix="categories", queryset=category_rows)
            if association:
                page = current_content(lock=request.method == "POST")
                if data is not None:
                    selected = "selected" in data
                elif creating:
                    selected = True
                elif page._state.adding:
                    selected = section == "speeches"
                else:
                    selected = getattr(page, association).filter(pk=instance.pk).exists()
                context["selected"] = selected

            valid = form.is_valid()
            if categories is not None:
                valid = categories.is_valid() and valid
            if valid:
                record = form.save()
                if categories is not None:
                    categories.save()
                if association:
                    if page._state.adding:
                        save_content(page)
                    relation = getattr(page, association)
                    if selected:
                        relation.add(record)
                    else:
                        relation.remove(record)
                messages.success(request, f"{noun.capitalize()} saved.")
                return redirect("committee_manage", section=section)
            context.update(form=form, categories=categories,
                           editor_title=("Add " if creating else "Edit ") + noun)

    if section in ("discounts", "payments"):
        return render(request, "committee/finance.html", {
            **context, "records": rows.order_by("-pk") if section == "discounts" else rows.order_by("-pk")[:1],
        })
    if section in SCIENCE_SECTIONS:
        return render(request, "committee/science.html", {**context, "records": rows.order_by("pk")})
    if section == "programme":
        records = Seminar.objects.order_by("display_order", "date", "pk").prefetch_related(
            Prefetch("ticket_categories", queryset=TicketCategory.objects.order_by("display_order", "pk"))
        )
    elif section == "sponsors":
        records = model.objects.order_by("category", "display_order", "pk")
        for sponsor in records:
            sponsor.tier = dict(TIERS).get(sponsor.category)
    else:
        ordering = "display_order" if section in ("faculty", "speeches") else "name"
        records = model.objects.order_by(ordering, "pk")
        page = WebsiteContent.objects.filter(pk=1).first()
        if page:
            context["selection"] = set(getattr(page, association).values_list("pk", flat=True))
        elif section == "speeches":
            context["selection"] = set(records.values_list("pk", flat=True))
    return render(request, "committee/manage.html", {**context, "records": records})
