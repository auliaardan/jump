import datetime
import json
import re
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Prefetch, Q
from django.db.models import Min
from django.db.models import Sum
from django.http import FileResponse, Http404, HttpResponse
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import ListView, DetailView, TemplateView
from openpyxl.workbook import Workbook

from .public_pages import event_metadata
from .content import (contacts, countdown_for, faculty_context, public_speeches, public_sponsors,
                      text, venue_info, website_content)
from .forms import (
    PaymentProofForm,
    ManualTicketUploadForm,
    UserRegisterForm,
    SciComSubmissionForm,
    AcceptedAbstractForm,
    SciComDeadlineForm,
    get_scicom_media_deadline_label,
    get_scicom_presentation_deadline_label,
    is_scicom_media_submission_open,
    is_scicom_presentation_submission_open,
)
from .models import PaymentMethod, Order, Cart, CartItem, \
    DiscountCode, PaymentProof, scicom_rules, ImageForPage, Sponsor, SciComSubmission, \
    AcceptedAbstractSubmission, SciComSettings
from .models import Seminar, Ticket
from .models import TicketCategory, OrderItem
from django.utils.text import slugify

ACCEPTED_START = datetime.datetime(
    2025, 6, 5, 0, 0,
    tzinfo=timezone.get_current_timezone()
)


def get_scicom_settings():
    settings_obj, _ = SciComSettings.objects.get_or_create(pk=1)
    return settings_obj


@staff_member_required
def attendance_export_xlsx(request, seminar_id):
    seminar = get_object_or_404(Seminar, id=seminar_id)

    # OPTIONAL: respect current filters from attendance_detail (status + q)
    status = request.GET.get("status", "all")
    q = (request.GET.get("q", "") or "").strip()

    tickets = Ticket.objects.select_related(
        "order", "order__user",
        "order_item", "order_item__ticket_category", "order_item__ticket_category__seminar"
    ).filter(order_item__ticket_category__seminar=seminar).order_by("created_at")

    if status == "checked_in":
        tickets = tickets.filter(checked_in=True)
    elif status == "not_checked_in":
        tickets = tickets.filter(checked_in=False)

    if q:
        tickets = tickets.filter(
            Q(id__icontains=q) |
            Q(order__id__icontains=q) |
            Q(order__user__username__icontains=q) |
            Q(order__user__email__icontains=q) |
            Q(order_item__ticket_category__name__icontains=q)
        )

    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"

    ws.append([
        "ticket_id",
        "order_id",
        "username",
        "email",
        "category",
        "checked_in",
        "checked_in_at",
        "created_at",
    ])

    for t in tickets:
        ws.append([
            str(t.id),
            t.order.id if t.order_id else "",
            t.order.user.username if t.order_id and t.order.user_id else "",
            t.order.user.email if t.order_id and t.order.user_id else "",
            t.order_item.ticket_category.name if t.order_item_id else "",
            "YES" if t.checked_in else "NO",
            t.checked_in_at.replace(tzinfo=None) if t.checked_in_at else "",
            t.created_at.replace(tzinfo=None) if t.created_at else "",
        ])

    # Make the sheet a bit nicer (optional)
    for col in ["A", "B", "C", "D", "E", "F", "G", "H"]:
        ws.column_dimensions[col].width = 22

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    seminar_slug = slugify(seminar.title)
    filename = f"attendance-{seminar_slug}-{timezone.now().strftime('%Y%m%d-%H%M')}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'

    wb.save(response)
    return response


@login_required
def my_tickets(request):
    tickets = Ticket.objects.select_related(
        "order_item",
        "order_item__ticket_category",
        "order_item__ticket_category__seminar",
    ).filter(order__user=request.user).order_by("-created_at")

    return render(request, "tickets/my_tickets.html", {"tickets": tickets})


@staff_member_required
def attendance_dashboard(request):
    seminars = Seminar.objects.annotate(
        total_tickets=Count("ticket_categories__orderitem__tickets", distinct=True),
        checked_in=Count(
            "ticket_categories__orderitem__tickets",
            filter=Q(ticket_categories__orderitem__tickets__checked_in=True),
            distinct=True,
        ),
    ).order_by("-date")

    for s in seminars:
        s.not_yet = (s.total_tickets or 0) - (s.checked_in or 0)

    return render(request, "tickets/staff/attendance_dashboard.html", {
        "seminars": seminars,
    })


@staff_member_required
def attendance_detail(request, seminar_id):
    seminar = get_object_or_404(Seminar, id=seminar_id)

    status = request.GET.get("status", "all")  # all / checked_in / not_checked_in
    q = request.GET.get("q", "").strip()

    tickets = Ticket.objects.select_related(
        "order", "order__user",
        "order_item", "order_item__ticket_category", "order_item__ticket_category__seminar"
    ).filter(order_item__ticket_category__seminar=seminar).order_by("-checked_in_at", "-created_at")

    if status == "checked_in":
        tickets = tickets.filter(checked_in=True)
    elif status == "not_checked_in":
        tickets = tickets.filter(checked_in=False)

    if q:
        tickets = tickets.filter(
            Q(id__icontains=q) |
            Q(order__id__icontains=q) |
            Q(order__user__username__icontains=q) |
            Q(order__user__email__icontains=q) |
            Q(order_item__ticket_category__name__icontains=q)
        )

    total = Ticket.objects.filter(order_item__ticket_category__seminar=seminar).count()
    checked_in = Ticket.objects.filter(order_item__ticket_category__seminar=seminar, checked_in=True).count()
    not_checked_in = total - checked_in

    return render(request, "tickets/staff/attendance_detail.html", {
        "seminar": seminar,
        "tickets": tickets,
        "total": total,
        "checked_in": checked_in,
        "not_checked_in": not_checked_in,
        "status": status,
        "q": q,
    })


def seminar_catalogue_partial(request):
    """
    Returns ONLY the seminar catalogue grid (the include).
    Used by AJAX pagination + search.
    """
    search_query = request.GET.get('search', '').strip()
    category = request.GET.get('category', '').strip()  # optional future filter
    page_number = request.GET.get('page', 1)
    layout = request.GET.get('layout', '').strip()

    qs = programme(Seminar.objects.all(), search_query)
    if category in [Seminar.SEMINAR, Seminar.WORKSHOP]:
        qs = qs.filter(category=category)

    paginator = Paginator(qs, 4)  # show more items per page for nicer catalogue
    page_obj = paginator.get_page(page_number)

    template_name = 'tickets/partials/seminar_grid_wrapper.html'
    if layout == 'workshop':
        template_name = 'tickets/partials/workshop_cards_wrapper.html'

    html = render_to_string(
        template_name,
        {'seminar_list': page_obj},
        request=request
    )

    return HttpResponse(html)


@staff_member_required
def accepted_submissions_dashboard(request):
    """
    List all AcceptedAbstractSubmission records, showing:
    - ID
    - Abstract Title (pulled from the related SciComSubmission)
    - Author (user.nama_lengkap)
    - GDrive Link (clickable)
    - Submitted At (timestamp)
    """
    accepted_list = AcceptedAbstractSubmission.objects.select_related('user', 'abstract').all()
    return render(request, 'tickets/accepted_submissions_dashboard.html', {
        'accepted_list': accepted_list
    })


@login_required
def submit_accepted_abstract(request):
    scicom_settings = get_scicom_settings()
    if not scicom_settings.accepting_presentation_submissions or not is_scicom_presentation_submission_open():
        messages.error(request, "Pengumpulan presentasi sudah ditutup.")
        return redirect('scicom_page')

    if request.method == 'POST':
        form = AcceptedAbstractForm(request.POST, user=request.user)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.user = request.user
            sub.save()
            messages.success(request, "Terima kasih, abstrak diterima–link Anda telah tercatat.")
            return redirect('scicom_page')
    else:
        form = AcceptedAbstractForm(user=request.user)

    return render(request, 'tickets/submit_accepted_abstract.html', {
        'form': form,
        'scicom_presentation_deadline_label': get_scicom_presentation_deadline_label(),
    })


@login_required
def create_submission(request):
    scicom_settings = get_scicom_settings()
    if not scicom_settings.accepting_new_submissions or not is_scicom_media_submission_open():
        messages.error(request, "Pendaftaran Video dan Flyer Scientific Competition telah ditutup.")
        return redirect('scicom_page')

    if request.method == 'POST':
        form = SciComSubmissionForm(request.POST, instance=SciComSubmission(user=request.user))
        if form.is_valid():
            form.save()
            messages.success(request, "Your scientific competition entry has been received.")
            return redirect('seminar_list')
    else:
        kind = request.GET.get('type')
        entry_type = SciComSubmission.FLYER if kind == SciComSubmission.FLYER else SciComSubmission.VIDEO
        form = SciComSubmissionForm(initial={'submission_type': entry_type})
        form.instance.user = request.user

    return render(request, 'tickets/create_submission.html', {
        'form': form,
        'scicom_media_deadline_label': get_scicom_media_deadline_label(),
    })


class SponsorsView(ListView):
    model = Sponsor
    template_name = 'Sponsors.html'
    context_object_name = 'sponsors'

    def get_queryset(self):
        return public_sponsors()


class ScicomView(ListView):
    model = scicom_rules
    template_name = 'scicom.html'
    context_object_name = 'scicom_rules'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "website": website_content(self.request),
            "images": ImageForPage.objects.filter(category=ImageForPage.SCICOM),
            "scicom_settings": get_scicom_settings(),
            "scicom_media_deadline_label": get_scicom_media_deadline_label(),
            "scicom_presentation_deadline_label": get_scicom_presentation_deadline_label(),
            "is_scicom_media_submission_open": is_scicom_media_submission_open(),
            "is_scicom_presentation_submission_open": is_scicom_presentation_submission_open(),
        })
        return context


def upcoming_events():
    """Keep past events accessible from the timeline and historical purchases."""
    # MySQL DATE(CONVERT_TZ(...)) is NULL without named timezone tables.
    jakarta = ZoneInfo("Asia/Jakarta")
    midnight = datetime.datetime.combine(timezone.localdate(timezone=jakarta), datetime.time.min, jakarta)
    return Seminar.objects.filter(is_published=True).filter(
        Q(end_date__gte=midnight) | Q(end_date__isnull=True, date__gte=midnight)
    )


def programme(events, query):
    if query:
        events = events.filter(Q(title__icontains=query) | Q(short_title__icontains=query))
    categories = TicketCategory.objects.filter(is_published=True).order_by("display_order", "pk")
    return events.filter(is_published=True).annotate(
        min_price=Min("ticket_categories__price", filter=Q(ticket_categories__is_published=True))
    ).prefetch_related(
        Prefetch("ticket_categories", queryset=categories)
    ).order_by("display_order", "date", "pk")


def schedule(events):
    now = timezone.now()
    months = {}
    for event in events:
        month = timezone.localtime(event.date).replace(day=1)
        months.setdefault(month.strftime("%Y-%m"), month)
    dates = list(months.values())
    period = ""
    if dates:
        first, last = dates[0], dates[-1]
        if len(dates) > 1:
            period = first.strftime("%B" if first.year == last.year else "%B %Y") + " — "
        period += last.strftime("%B %Y")
    return {
        "events": events, "months": dates, "period": period,
        "next_event": next((event for event in events if event.date > now), None),
    }


def directory(request):
    query = request.GET.get("search", "").strip()
    events = programme(upcoming_events(), query)
    page = website_content(request)
    return {
        **schedule(sorted(events, key=lambda event: (event.date, event.pk))),
        "website": page,
        "workshop_intro": text(page and page.workshop_intro),
        "symposium_intro": text(page and page.symposium_intro),
        "search_query": query,
        "symposia": [event for event in events if event.category == Seminar.SEMINAR],
        "workshops": [event for event in events if event.category == Seminar.WORKSHOP],
    }


class WorkshopView(TemplateView):
    template_name = "Workshops.html"

    def get_context_data(self, **kwargs):
        return {
            **directory(self.request),
            "images": ImageForPage.objects.filter(category=ImageForPage.WORKSHOP),
        }


class SeminarsView(TemplateView):
    template_name = "Seminars.html"

    def get_context_data(self, **kwargs):
        page = website_content(self.request)
        return {
            **directory(self.request), "venue": venue_info(page),
            "symposium_details": text(page and page.symposium_details),
            "at_a_glance": text(page and page.at_a_glance_text),
            **faculty_context(),
        }


class baseView(TemplateView):
    template_name = "index.html"

    def get_context_data(self, **kwargs):
        page = website_content(self.request)

        now = timezone.now()
        photos = [getattr(page, f"about_image_{i}") for i in range(1, 6)] if page else []

        def enabled(field):
            return page is None or getattr(page, field)

        return {
            **directory(self.request),
            "calendar": schedule(Seminar.objects.filter(is_published=True).order_by("date", "pk")),
            "countdown": countdown_for(page, now),
            "photos": [photo for photo in photos if photo],
            **(faculty_context(page, featured=True) if enabled("show_faculty") else {}),
            **contacts(page if enabled("show_contacts") else None),
            "venue": venue_info(page) if enabled("show_venue") else None,
            "welcoming_speeches": public_speeches(page) if enabled("show_welcoming_speeches") else [],
            "sponsors": public_sponsors() if enabled("show_sponsors") else [],
            "competition": SciComSettings.objects.filter(pk=1).first(),
            "now": now,
        }


class FacultyView(TemplateView):
    template_name = "faculties.html"

    def get_context_data(self, **kwargs):
        return faculty_context()


def registration(request):
    return render(request, "jump/registration.html", directory(request))


def order_confirmed(request):
    return render(request, 'tickets/order_confirmed.html')


def register(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save()
            username = form.cleaned_data.get('username')
            messages.success(request, f'Your account has been created! You are now able to log in')
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'tickets/register.html', {'form': form})


class CheckoutView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        cart = Cart.objects.filter(user=request.user).first()
        if not cart or not cart.cartitem_set.exists():
            messages.error(request, "Your cart is empty.")
            return redirect('cart_detail')

        items = cart.cartitem_set.select_related("ticket_category__seminar")
        if any(not item.ticket_category.can_register for item in items):
            messages.error(request, "Remove unavailable tickets before checkout.")
            return redirect("cart_detail")
        total = sum(item.total_price() for item in items)
        return render(request, 'tickets/checkout.html', {'cart': cart, 'items': items, 'total': total})

    def post(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                cart = get_object_or_404(Cart.objects.select_for_update(), user=request.user)
                cart_items = list(
                    cart.cartitem_set.select_for_update().select_related("ticket_category__seminar").order_by("ticket_category_id")
                )

                if not cart_items:
                    messages.error(request, "Your cart is empty.")
                    return redirect('cart_detail')

                if any(not item.ticket_category.can_register for item in cart_items):
                    messages.error(request, "Registration changed. Remove unavailable tickets before checkout.")
                    return redirect("cart_detail")
                total = sum(item.total_price() for item in cart_items)
                discount_code = None
                if request.POST.get('discount_code_form') == "True":
                    code = request.POST.get('discount_code_name')
                    discount_code = DiscountCode.objects.select_for_update().filter(
                        code=code, discount_percentage__range=(0, 100)
                    ).first()
                    if not discount_code or not discount_code.is_valid():
                        messages.error(request, "The discount is no longer available. Please review your total.")
                        return redirect('checkout')
                    total = discount_code.apply_discount(total)

                method = PaymentMethod.objects.last()
                order = Order.objects.create(
                    user=request.user, invoice_total=round(total), discount_code=discount_code,
                    payment_instructions=method.pay_method if method else "",
                )

                # Create OrderItems from CartItems and update ticket categories
                for cart_item in cart_items:
                    ticket_category = cart_item.ticket_category
                    if cart_item.quantity < 1 or ticket_category.reserved_seats < cart_item.quantity:
                        raise ValueError("Not enough reserved seats to complete checkout.")

                    OrderItem.objects.create(
                        order=order,
                        ticket_category=ticket_category,
                        quantity=cart_item.quantity,
                        price=ticket_category.price,  # Store the price at time of purchase
                    )
                    TicketCategory.objects.filter(pk=ticket_category.pk).update(
                        booked_seats=F("booked_seats") + cart_item.quantity
                    )

                # CartItem's post_delete signal releases each hold exactly once.
                cart.cartitem_set.all().delete()

                if discount_code:
                    discount_code.used_count += 1
                    discount_code.save()

        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('cart_detail')

        return redirect('invoice', order_id=order.pk)


def invoice_page(request, order, form=None):
    items = list(order.orderitem_set.select_related("ticket_category__seminar").order_by("pk"))
    for item in items:
        item.line_total = item.price * item.quantity
    subtotal = sum(item.line_total for item in items)
    total = order.invoice_total
    documents = list(order.paymentproof_set.all())
    if total is None:
        # Legacy checkout stored its discounted total on the payment proof.
        total = subtotal
        if len(documents) == 1 and order.transaction_id != "Manual admin ticket upload":
            total = documents[0].price_paid
    context = {
        "order": order, "items": items, "subtotal": subtotal, "discount": subtotal - total,
        "total": total, "documents": documents, "form": form or PaymentProofForm(),
        "payment_instructions": order.payment_instructions,
    }
    if request.method == "GET" and request.GET.get("download") == "1":
        response = render(request, "tickets/invoice_download.html", context)
        response["Content-Disposition"] = f'attachment; filename="JUMP-invoice-{order.pk}.html"'
        return response
    return render(request, "tickets/invoice.html", context)


@login_required
@never_cache
@require_GET
def invoice(request, order_id):
    orders = Order.objects.select_related("user").prefetch_related("paymentproof_set")
    if not (request.user.is_active and request.user.is_staff):
        orders = orders.filter(user=request.user)
    return invoice_page(request, get_object_or_404(orders, pk=order_id))


@login_required
@never_cache
@require_GET
def order_document(request, name):
    documents = PaymentProof.objects.filter(proof=name)
    if not (request.user.is_active and request.user.is_staff):
        documents = documents.filter(order__user=request.user)
    document = documents.first()
    if not document:
        raise Http404
    try:
        return FileResponse(document.proof.open("rb"), as_attachment=True, content_type="application/octet-stream")
    except FileNotFoundError:
        raise Http404


@login_required
@never_cache
@require_POST
def upload_order_document(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), pk=order_id, user=request.user)
        if not order.can_upload_document:
            messages.info(request, "This order is no longer awaiting a document.")
            return redirect("invoice", order_id=order.pk)
        form = PaymentProofForm(request.POST, request.FILES)
        if not form.is_valid():
            return invoice_page(request, order, form)
        document = form.save(commit=False)
        document.order = order
        document.price_paid = order.invoice_total if document.document_type == PaymentProof.PAYMENT else 0
        document.save()

    if document.document_type == PaymentProof.PAYMENT:
        email = EmailMessage(
            "Your Order Confirmation",
            render_to_string("tickets/emails/payment_received.html", {
                "user": request.user, "order": order, "total": order.invoice_total,
            }),
            "admin@jakartaurologymedicalupdate.com", [request.user.email],
        )
        email.content_subtype = "html"
        email.send(fail_silently=True)
    messages.success(request, f"{document.get_document_type_display()} submitted for committee review.")
    return redirect("invoice", order_id=order.pk)


@login_required
@require_POST
def cancel_invoice(request, order_id):
    try:
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=order_id, user=request.user)
            if order.can_cancel:
                for item in order.orderitem_set.order_by("ticket_category_id"):
                    released = TicketCategory.objects.filter(
                        pk=item.ticket_category_id, booked_seats__gte=item.quantity,
                    ).update(booked_seats=F("booked_seats") - item.quantity)
                    if not released:
                        raise ValueError("Seat counts need committee review before cancellation.")
                if order.discount_code_id:
                    DiscountCode.objects.filter(pk=order.discount_code_id, used_count__gt=0).update(
                        used_count=F("used_count") - 1)
                order.cancelled_at = timezone.now()
                order.save(update_fields=["cancelled_at"])
                messages.success(request, "Invoice cancelled. Your seats have been released.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("invoice", order_id=order.pk)


@login_required
def apply_discount(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            if not isinstance(data, dict) or not isinstance(data.get('discount_code'), str):
                raise ValueError
        except ValueError:
            return JsonResponse({'success': False, 'message': 'Invalid discount request.'}, status=400)
        discount_code = data.get('discount_code', '')
        cart = get_object_or_404(Cart, user=request.user)
        items = cart.cartitem_set.select_related("ticket_category__seminar")
        if any(not item.ticket_category.can_register for item in items):
            return JsonResponse({"success": False, "message": "Remove unavailable tickets before checkout."}, status=400)
        total = sum(item.total_price() for item in items)

        try:
            discount = DiscountCode.objects.get(code=discount_code, discount_percentage__range=(0, 100))
            if discount.is_valid():
                new_total = discount.apply_discount(total)
                new_total = round(new_total)  # Round to the nearest integer

                # Format the total for display
                formatted_total = "Rp " + f"{int(new_total):,}".replace(",", ".")

                return JsonResponse({
                    'success': True,
                    'new_total_formatted': formatted_total,
                    'new_total_numeric': str(new_total)
                })
            else:
                return JsonResponse({'success': False, 'message': 'Invalid or expired discount code.'})
        except DiscountCode.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Invalid discount code.'})
    return JsonResponse({'success': False, 'message': 'Invalid request.'})


@staff_member_required
def admin_dashboard(request, section="overview"):
    headings = {"overview": "Overview", "orders": "Orders & verification",
                "capacity": "Workshop capacity", "exports": "Exports"}
    context = {"section": section, "heading": headings[section]}
    if section != "orders":
        context["seminars"] = Seminar.objects.prefetch_related(
            Prefetch("ticket_categories", queryset=TicketCategory.objects.order_by("display_order", "pk"))
        ).order_by("date", "pk")
    if section in ("capacity", "exports"):
        return render(request, "tickets/admin_dashboard.html", context)

    orders = (
        Order.objects.select_related('user')
        .prefetch_related('orderitem_set__ticket_category__seminar', 'paymentproof_set')
        .order_by('-created_at')
    )

    # Aggregate order items for each order
    for order in orders:
        # Aggregate order items by seminar and ticket category
        items_dict = {}
        for order_item in order.orderitem_set.all():
            seminar = order_item.ticket_category.seminar
            ticket_category = order_item.ticket_category
            key = (seminar.id, ticket_category.id)
            if key in items_dict:
                items_dict[key]['quantity'] += order_item.quantity
                items_dict[key]['total_price'] += order_item.quantity * order_item.price
            else:
                items_dict[key] = {
                    'seminar': seminar,
                    'ticket_category': ticket_category,
                    'quantity': order_item.quantity,
                    'total_price': order_item.quantity * order_item.price,
                }
        # Convert the aggregated items to a list
        order.aggregated_items = list(items_dict.values())
        order.calculated_total = sum(item['total_price'] for item in order.aggregated_items)

    return render(request, 'tickets/admin_dashboard.html', {
        **context,
        'orders': orders,
        'pending': sum(not order.is_confirmed and not order.cancelled_at for order in orders),
        'confirmed': sum(order.is_confirmed for order in orders),
        'proof_total': sum(proof.price_paid for order in orders if order.is_confirmed
                           for proof in order.paymentproof_set.all() if proof.document_type == PaymentProof.PAYMENT),
        'manual_ticket_form': ManualTicketUploadForm(),
    })


def _generate_missing_tickets(request, order):
    generated = 0
    for item in order.orderitem_set.all():
        existing_tickets = item.tickets.count()
        missing_tickets = max(item.quantity - existing_tickets, 0)
        for _ in range(missing_tickets):
            ticket = Ticket.objects.create(order=order, order_item=item)
            ticket_url = request.build_absolute_uri(
                reverse("ticket_booked_detail", kwargs={"ticket_id": ticket.id})
            )
            ticket.generate_qr(ticket_url)
            ticket.save()
            generated += 1
    return generated


def _send_order_confirmed_email(request, order):
    tickets = []
    for ticket in order.tickets.select_related(
        "order_item",
        "order_item__ticket_category",
        "order_item__ticket_category__seminar",
    ).all():
        tickets.append({
            "id": str(ticket.id),
            "category": ticket.order_item.ticket_category,
            "url": request.build_absolute_uri(
                reverse("ticket_booked_detail", kwargs={"ticket_id": ticket.id})
            ),
        })

    email_subject = "Konfirmasi Pesanan Anda"
    email_body = render_to_string("tickets/emails/order_confirmed.html", {
        "user": order.user,
        "order": order,
        "tickets": tickets,
    })

    email = EmailMessage(
        email_subject,
        email_body,
        "admin@jakartaurologymedicalupdate.com",
        [order.user.email],
    )
    email.content_subtype = "html"
    email.send()


@staff_member_required
@require_POST
def manual_ticket_upload(request):
    form = ManualTicketUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for error in form.non_field_errors():
            messages.error(request, error)
        for field, errors in form.errors.items():
            if field != '__all__':
                messages.error(request, f"{form.fields[field].label}: {' '.join(errors)}")
        return redirect('admin_dashboard')

    user = form.cleaned_data['user']
    submitted_ticket_category = form.cleaned_data['ticket_category']
    quantity = form.cleaned_data['quantity']
    payment_proof = form.cleaned_data['payment_proof']
    submitted_price_paid = form.cleaned_data.get('price_paid')

    try:
        with transaction.atomic():
            ticket_category = TicketCategory.objects.select_for_update().select_related('seminar').get(
                pk=submitted_ticket_category.pk
            )
            if ticket_category.remaining_seats < quantity:
                raise ValueError(
                    f"Only {ticket_category.remaining_seats} seat(s) remain for {ticket_category}."
                )

            order = Order.objects.create(
                user=user,
                is_confirmed=True,
                confirmation_date=timezone.now(),
                transaction_id="Manual admin ticket upload",
            )
            OrderItem.objects.create(
                order=order,
                ticket_category=ticket_category,
                quantity=quantity,
                price=ticket_category.price,
            )
            PaymentProof.objects.create(
                order=order,
                proof=payment_proof,
                price_paid=(
                    submitted_price_paid
                    if submitted_price_paid is not None
                    else ticket_category.price * quantity
                ),
            )
            ticket_category.booked_seats += quantity
            ticket_category.save(update_fields=['booked_seats'])
            _generate_missing_tickets(request, order)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect('admin_dashboard')
    except Exception as exc:
        messages.error(request, f"Could not upload tickets: {exc}")
        return redirect('admin_dashboard')

    try:
        _send_order_confirmed_email(request, order)
        messages.success(
            request,
            f"Uploaded {quantity} confirmed ticket(s) with payment proof for {user} and sent the confirmation email."
        )
    except Exception as exc:
        messages.error(
            request,
            f"Tickets were created, but the confirmation email could not be sent: {exc}"
        )

    return redirect('admin_dashboard')


@staff_member_required
def scicom_dashboard(request):
    scicom = SciComSubmission.objects.select_related('user').order_by('-created_at')
    scicom_settings = get_scicom_settings()
    context = {
        'scicom': scicom,
        'scicom_settings': scicom_settings,
        'deadline_form': SciComDeadlineForm(instance=scicom_settings),
        'scicom_media_deadline_label': get_scicom_media_deadline_label(),
        'scicom_presentation_deadline_label': get_scicom_presentation_deadline_label(),
    }
    return render(request, 'tickets/scicom_dashboard.html', context)


@staff_member_required
@require_POST
def update_scicom_deadlines(request):
    scicom_settings = get_scicom_settings()
    form = SciComDeadlineForm(request.POST, instance=scicom_settings)
    if form.is_valid():
        form.save()
        messages.success(request, "SciCom submission deadlines updated.")
    else:
        messages.error(request, "Please correct the deadline form errors and try again.")
    return redirect('scicom_dashboard')


@staff_member_required
@require_POST
def toggle_scicom_submission_mode(request):
    scicom_settings = get_scicom_settings()
    if scicom_settings.accepting_presentation_submissions:
        scicom_settings.accepting_presentation_submissions = False
        scicom_settings.accepting_new_submissions = True
        scicom_settings.save(update_fields=['accepting_presentation_submissions', 'accepting_new_submissions'])
        messages.success(request, "SciCom submissions are now open for new entries.")
        return redirect('scicom_dashboard')

    scicom_settings.accepting_presentation_submissions = True
    scicom_settings.accepting_new_submissions = False
    scicom_settings.save(update_fields=['accepting_presentation_submissions', 'accepting_new_submissions'])

    # Acceptance emails are being sent manually from another email account.
    # Keep this block disabled so switching to presentation submissions does not
    # send automated competition acceptance notifications or mark them as emailed.
    #
    # accepted_submissions = SciComSubmission.objects.filter(
    #     is_accepted=True,
    #     accepted_email_sent=False,
    # ).select_related('user')
    # sent_count = 0
    #
    # for submission in accepted_submissions:
    #     submission_title = (
    #         submission.abstract_title
    #         or submission.video_title
    #         or submission.flyer_title
    #         or "your submission"
    #     )
    #     email_body = render_to_string('tickets/emails/accepted_notification.html', {
    #         'name': submission.user.nama_lengkap,
    #         'abstract_title': submission_title,
    #         'type': submission.get_submission_type_display(),
    #         'submission_link': "https://jakartaurologymedicalupdate.com/submission/accepted/",
    #     })
    #     email_subject = "Announcement of Abstract Selection – JUMP 2026 Scientific Competition"
    #     email = EmailMessage(
    #         email_subject,
    #         email_body,
    #         'admin@jakartaurologymedicalupdate.com',
    #         [submission.user.email],
    #     )
    #     email.content_subtype = 'html'
    #     email.send(fail_silently=False)
    #     SciComSubmission.objects.filter(pk=submission.pk, accepted_email_sent=False).update(
    #         accepted_email_sent=True
    #     )
    #     sent_count += 1

    messages.success(request, "Presentation submissions enabled. Acceptance emails will be sent manually.")

    return redirect('scicom_dashboard')


@login_required
def profile_view(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'tickets/profile.html', {'orders': orders})


@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).prefetch_related(
        "orderitem_set__ticket_category__seminar", "paymentproof_set"
    ).order_by('-created_at')

    for order in orders:
        # Aggregate order items by seminar and ticket category
        items_dict = {}
        for order_item in order.orderitem_set.all():
            seminar = order_item.ticket_category.seminar
            ticket_category = order_item.ticket_category
            key = (seminar.id, ticket_category.id)
            if key in items_dict:
                items_dict[key]['quantity'] += order_item.quantity
            else:
                items_dict[key] = {
                    'seminar': seminar,
                    'ticket_category': ticket_category,
                    'quantity': order_item.quantity,
                }
        # Convert the aggregated items to a list
        order.aggregated_items = list(items_dict.values())

    return render(request, 'tickets/order_history.html', {'orders': orders})


class SeminarDetailView(DetailView):
    model = Seminar
    queryset = Seminar.objects.filter(is_published=True)
    template_name = 'tickets/ticket_detail.html'
    context_object_name = 'seminar'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(event_metadata(self.object))
        context["ticket_categories"] = self.object.ticket_categories.filter(is_published=True).order_by("display_order", "pk")
        context["past"] = not upcoming_events().filter(pk=self.object.pk).exists()
        return context


@login_required
def cart_item_count(request):
    cart, created = Cart.objects.get_or_create(user=request.user)
    item_count = cart.cartitem_set.aggregate(total_quantity=Sum('quantity'))['total_quantity'] or 0
    return JsonResponse({'item_count': item_count})


class CartDetailView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        cart_items = CartItem.objects.filter(cart__user=request.user).select_related("ticket_category__seminar")
        return render(request, "tickets/cart_detail.html", {
            "cart_items": cart_items,
            "total": sum(item.total_price() for item in cart_items),
        })


class RemoveFromCartView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            cart = get_object_or_404(Cart.objects.select_for_update(), user=request.user)
            items = cart.cartitem_set.select_for_update().select_related("ticket_category")
            get_object_or_404(items, pk=kwargs["item_id"]).delete()
        return redirect('cart_detail')


class AddToCartView(View):
    def post(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'success': False, 'message': 'not_authenticated'})

        try:
            quantity = int(request.POST.get("quantity", 1))
            category_id = int(request.POST.get("ticket_category_id", ""))
            if not 0 < category_id < 2**63 or quantity < 1:
                raise ValueError
        except ValueError:
            return JsonResponse({"success": False, "message": "Choose a category and a positive quantity."}, status=400)

        if not upcoming_events().filter(pk=kwargs["seminar_id"]).exists():
            return JsonResponse({"success": False, "message": "Registration is closed."}, status=400)

        with transaction.atomic():
            cart, _ = Cart.objects.select_for_update().get_or_create(user=request.user)
            ticket_category = get_object_or_404(
                TicketCategory.objects.select_for_update().select_related("seminar"), pk=category_id, seminar_id=kwargs["seminar_id"]
            )
            if not ticket_category.can_register:
                return JsonResponse({"success": False, "message": "Registration unavailable."}, status=400)
            if ticket_category.remaining_seats < quantity:
                return JsonResponse({"success": False, "message": "Not enough remaining seats"})
            cart_item, created = CartItem.objects.get_or_create(
                cart=cart, ticket_category=ticket_category, defaults={"quantity": quantity}
            )
            if not created:
                cart_item.quantity += quantity
                cart_item.save()
                ticket_category.refresh_from_db()

        response = {
            'success': True,
            'message': 'Added to cart successfully!',
            'quantity': cart_item.quantity,
            'remaining_seats': ticket_category.remaining_seats,
            'item_count': cart.cartitem_set.count()
        }
        return JsonResponse(response)


@staff_member_required
@require_POST
def confirm_order_view(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), pk=order_id)
        if order.cancelled_at:
            return redirect("admin_dashboard")
        if not order.is_confirmed and order.invoice_total is not None:
            # Bind approval to the document the reviewer actually saw.
            document = order.paymentproof_set.first()
            if not document or str(document.pk) != request.POST.get("document_id"):
                messages.error(request, "Open the current document before confirming this order.")
                return redirect("committee_orders")
        generated = _generate_missing_tickets(request, order)
        if order.is_confirmed and not generated:
            return redirect("admin_dashboard")
        if not order.is_confirmed:
            order.is_confirmed = True
            order.confirmation_date = timezone.now()
            order.save(update_fields=["is_confirmed", "confirmation_date"])

    try:
        _send_order_confirmed_email(request, order)
        messages.success(request, "Order confirmed and confirmation email sent.")
    except Exception as e:
        messages.error(request, f"Failed to send email: {e}")

    return redirect("admin_dashboard")


@login_required
def ticket_booked_detail(request, ticket_id):
    # Emailed links and QR codes open this page, often on a signed-out device.
    staff = request.user.is_active and request.user.is_staff
    tickets = Ticket.objects.all() if staff else Ticket.objects.filter(order__user=request.user)
    ticket = get_object_or_404(tickets, id=ticket_id)

    return render(request, "tickets/ticket_booked_detail.html", {
        "ticket": ticket,
        "order": ticket.order,
        "item": ticket.order_item,
    })


@staff_member_required
@require_POST
def staff_checkin(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id)

    was_already_checked_in = not ticket.mark_checked_in()

    return render(request, "tickets/checkin_result.html", {
        "ticket": ticket,
        "was_already_checked_in": was_already_checked_in,
    })


@staff_member_required
def export_orders_view(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"

    # 1) Add "Email" to your headers:
    headers = [
        'Username', 'Email', 'Nama Lengkap', 'NIK', 'NPWP', 'Institution',
        'No. Telfon', 'Order ID', 'Created At', 'Confirmed',
        'Confirmation Date', 'Seminars', 'Total Price', 'Invoice total', 'Document type', 'Registration status'
    ]
    ws.append(headers)

    # 2) Iterate over *all* orders:
    all_orders = Order.objects.prefetch_related("paymentproof_set")

    for order in all_orders:
        created_at_naive = order.created_at.replace(tzinfo=None) if order.created_at else None
        confirmation_date_naive = (
            order.confirmation_date.replace(tzinfo=None)
            if order.confirmation_date
            else None
        )

        # -- Aggregate seminars & tickets, same as before --
        items_dict = {}
        for order_item in order.orderitem_set.all():
            seminar = order_item.ticket_category.seminar
            ticket_category = order_item.ticket_category
            key = (seminar.id, ticket_category.id)
            if key in items_dict:
                items_dict[key]['quantity'] += order_item.quantity
            else:
                items_dict[key] = {
                    'seminar_title': seminar.title,
                    'seminar_date': seminar.date.strftime('%Y-%m-%d'),
                    'ticket_category_name': ticket_category.name,
                    'quantity': order_item.quantity,
                }

        # Create a single string describing all seminars & categories
        seminars_list = []
        for item in items_dict.values():
            seminars_list.append(
                f"{item['seminar_title']} ({item['seminar_date']}) - "
                f"{item['ticket_category_name']} - "
                f"Quantity: {item['quantity']}"
            )
        seminars_str = "; ".join(seminars_list)

        documents = list(order.paymentproof_set.all())
        payment_proof = next((doc for doc in documents if doc.document_type == PaymentProof.PAYMENT), None)
        price_paid = float(payment_proof.price_paid) if payment_proof else 0.0

        user = order.user
        full_name = user.nama_lengkap
        phone_number = user.Nomor_telpon
        nik = user.nik
        institution = user.institution
        email = user.email  # <--- retrieve from user model

        # 3) Append data including "Email" to the row:
        ws.append([
            user.username,
            email,
            full_name,
            nik,
            user.npwp,
            institution,
            phone_number,
            order.id,
            created_at_naive,
            'Yes' if order.is_confirmed else 'No',
            confirmation_date_naive,
            seminars_str,
            price_paid,
            order.invoice_total,
            ", ".join(doc.get_document_type_display() for doc in documents),
            order.registration_status,
        ])

    # Optional number formatting for the price (the 12th column now)
    for row in ws.iter_rows(min_row=2, min_col=12, max_col=12):  # 12 = 'L' column if starting at 'A' = 1
        for cell in row:
            cell.number_format = '#,##0'

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="order_report.xlsx"'
    wb.save(response)

    return response


@staff_member_required
def export_orders_for_seminar_view(request, seminar_id):
    from django.shortcuts import get_object_or_404
    seminar = get_object_or_404(Seminar, pk=seminar_id)

    # 1) Filter all Orders that have any OrderItem referencing this seminar
    orders_for_seminar = (
        Order.objects
        .filter(orderitem__ticket_category__seminar=seminar)
        .prefetch_related("paymentproof_set")
        .distinct()
    )

    wb = Workbook()
    ws = wb.active
    sanitized_title = re.sub(r'[\/:*?"<>|]', '', f"Orders for {seminar.title}")
    ws.title = sanitized_title

    # 2) Same headers (including "Email"):
    headers = [
        'Username', 'Email', 'Nama Lengkap', 'NIK', 'NPWP', 'Institution',
        'No. Telfon', 'Order ID', 'Created At', 'Confirmed',
        'Confirmation Date', 'Seminars', 'Total Price', 'Invoice total', 'Document type', 'Registration status'
    ]
    ws.append(headers)

    for order in orders_for_seminar:
        created_at_naive = (
            order.created_at.replace(tzinfo=None) if order.created_at else None
        )
        confirmation_date_naive = (
            order.confirmation_date.replace(tzinfo=None)
            if order.confirmation_date
            else None
        )

        # --- same item aggregation logic as before ---
        items_dict = {}
        for order_item in order.orderitem_set.all():
            seminar_item = order_item.ticket_category.seminar
            ticket_category = order_item.ticket_category
            key = (seminar_item.id, ticket_category.id)
            if key in items_dict:
                items_dict[key]['quantity'] += order_item.quantity
            else:
                items_dict[key] = {
                    'seminar_title': seminar_item.title,
                    'seminar_date': seminar_item.date.strftime('%Y-%m-%d'),
                    'ticket_category_name': ticket_category.name,
                    'quantity': order_item.quantity,
                }

        seminars_list = []
        for item in items_dict.values():
            seminars_list.append(
                f"{item['seminar_title']} ({item['seminar_date']}) "
                f"- {item['ticket_category_name']} "
                f"- Quantity: {item['quantity']}"
            )
        seminars_str = "; ".join(seminars_list)

        documents = list(order.paymentproof_set.all())
        payment_proof = next((doc for doc in documents if doc.document_type == PaymentProof.PAYMENT), None)
        price_paid = float(payment_proof.price_paid) if payment_proof else 0.0

        user = order.user

        ws.append([
            user.username,
            user.email,
            user.nama_lengkap,
            user.nik,
            user.npwp,
            user.institution,
            user.Nomor_telpon,
            order.id,
            created_at_naive,
            'Yes' if order.is_confirmed else 'No',
            confirmation_date_naive,
            seminars_str,
            price_paid,
            order.invoice_total,
            ", ".join(doc.get_document_type_display() for doc in documents),
            order.registration_status,
        ])

    # Optional: format the total price column
    for row in ws.iter_rows(min_row=2, min_col=12, max_col=12):
        for cell in row:
            cell.number_format = '#,##0'

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    filename = f"orders_for_{seminar.title.replace(' ', '_')}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    wb.save(response)

    return response


@staff_member_required
def export_scicom_submissions_excel(request):
    # Create a new workbook
    workbook = Workbook()

    # We will create three querysets:
    abstracts = SciComSubmission.objects.filter(submission_type=SciComSubmission.ABSTRACT).select_related('user')
    videos = SciComSubmission.objects.filter(submission_type=SciComSubmission.VIDEO).select_related('user')
    flyers = SciComSubmission.objects.filter(submission_type=SciComSubmission.FLYER).select_related('user')

    # ---------------------------------------------------
    # 1) ABSTRACT Submissions (first sheet)
    # ---------------------------------------------------
    abstract_ws = workbook.active  # The first sheet is active by default
    abstract_ws.title = "Abstract Submissions"

    # Columns we want for abstracts
    abstract_columns = [
        "ID",
        "Name",
        "Occupation",
        "Email",
        "Phone",
        "Affiliation",
        "Address",
        "Already Registered?",
        "Created At",
        "Abstract Title",
        "Paper Type",
        "Abstract Authors",
        "Abstract Text",
        "Link Abstract",
    ]

    # Write the header row
    row_num = 1
    for col_num, column_title in enumerate(abstract_columns, start=1):
        cell = abstract_ws.cell(row=row_num, column=col_num, value=column_title)

    # Populate data rows for abstracts
    for submission in abstracts:
        row_num += 1
        # Convert booleans or other fields to readable strings
        registered_str = "Yes" if submission.already_registered else "No"
        occupation_str = submission.get_occupation_display()

        abstract_ws.cell(row=row_num, column=1, value=submission.id)
        abstract_ws.cell(row=row_num, column=2, value=submission.name)
        abstract_ws.cell(row=row_num, column=3, value=occupation_str)
        abstract_ws.cell(row=row_num, column=4, value=submission.email)
        abstract_ws.cell(row=row_num, column=5, value=submission.phone)
        abstract_ws.cell(row=row_num, column=6, value=submission.affiliation)
        abstract_ws.cell(row=row_num, column=7, value=submission.address)
        abstract_ws.cell(row=row_num, column=8, value=registered_str)
        # format created_at
        created_str = submission.created_at.strftime("%Y-%m-%d %H:%M:%S")
        abstract_ws.cell(row=row_num, column=9, value=created_str)

        abstract_ws.cell(row=row_num, column=10, value=submission.abstract_title)
        abstract_ws.cell(row=row_num, column=11, value=submission.paper_type)
        abstract_ws.cell(row=row_num, column=12, value=submission.abstract_authors)
        abstract_ws.cell(row=row_num, column=13, value=submission.abstract_text)
        abstract_ws.cell(row=row_num, column=14, value=submission.link_abstract)

    # ---------------------------------------------------
    # 2) VIDEO Submissions (second sheet)
    # ---------------------------------------------------
    video_ws = workbook.create_sheet("Video Submissions")

    # Columns for video
    video_columns = [
        "ID",
        "Name",
        "Occupation",
        "Email",
        "Phone",
        "Affiliation",
        "Address",
        "Already Registered?",
        "Created At",
        "Video Title",
        "Video Authors",
        "Link Video",
    ]

    # Header
    row_num = 1
    for col_num, column_title in enumerate(video_columns, start=1):
        cell = video_ws.cell(row=row_num, column=col_num, value=column_title)

    # Populate data for videos
    for submission in videos:
        row_num += 1
        registered_str = "Yes" if submission.already_registered else "No"
        occupation_str = submission.get_occupation_display()
        created_str = submission.created_at.strftime("%Y-%m-%d %H:%M:%S")

        video_ws.cell(row=row_num, column=1, value=submission.id)
        video_ws.cell(row=row_num, column=2, value=submission.name)
        video_ws.cell(row=row_num, column=3, value=occupation_str)
        video_ws.cell(row=row_num, column=4, value=submission.email)
        video_ws.cell(row=row_num, column=5, value=submission.phone)
        video_ws.cell(row=row_num, column=6, value=submission.affiliation)
        video_ws.cell(row=row_num, column=7, value=submission.address)
        video_ws.cell(row=row_num, column=8, value=registered_str)
        video_ws.cell(row=row_num, column=9, value=created_str)

        video_ws.cell(row=row_num, column=10, value=submission.video_title)
        video_ws.cell(row=row_num, column=11, value=submission.video_authors)
        video_ws.cell(row=row_num, column=12, value=submission.link_video)

    # ---------------------------------------------------
    # 3) FLYER Submissions (third sheet)
    # ---------------------------------------------------
    flyer_ws = workbook.create_sheet("Flyer Submissions")

    flyer_columns = [
        "ID",
        "Name",
        "Occupation",
        "Email",
        "Phone",
        "Affiliation",
        "Address",
        "Already Registered?",
        "Created At",
        "Flyer Title",
        "Flyer Authors",
        "Link Flyer",
    ]

    row_num = 1
    for col_num, column_title in enumerate(flyer_columns, start=1):
        cell = flyer_ws.cell(row=row_num, column=col_num, value=column_title)

    for submission in flyers:
        row_num += 1
        registered_str = "Yes" if submission.already_registered else "No"
        occupation_str = submission.get_occupation_display()
        created_str = submission.created_at.strftime("%Y-%m-%d %H:%M:%S")

        flyer_ws.cell(row=row_num, column=1, value=submission.id)
        flyer_ws.cell(row=row_num, column=2, value=submission.name)
        flyer_ws.cell(row=row_num, column=3, value=occupation_str)
        flyer_ws.cell(row=row_num, column=4, value=submission.email)
        flyer_ws.cell(row=row_num, column=5, value=submission.phone)
        flyer_ws.cell(row=row_num, column=6, value=submission.affiliation)
        flyer_ws.cell(row=row_num, column=7, value=submission.address)
        flyer_ws.cell(row=row_num, column=8, value=registered_str)
        flyer_ws.cell(row=row_num, column=9, value=created_str)

        flyer_ws.cell(row=row_num, column=10, value=submission.flyer_title)
        flyer_ws.cell(row=row_num, column=11, value=submission.flyer_authors)
        flyer_ws.cell(row=row_num, column=12, value=submission.link_flyer)

    # ---------------------------------------------------
    # Generate Response
    # ---------------------------------------------------
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    filename = "scicom_submissions_multi_" + datetime.datetime.now().strftime("%Y%m%d") + ".xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'

    workbook.save(response)
    return response
