from django.conf import settings
from django.conf.urls.static import static
from django.urls import path
from django.views.generic import RedirectView

from . import committee, public_pages, views
from .views import SeminarDetailView, CartDetailView, RemoveFromCartView, AddToCartView, SeminarsView, \
    WorkshopView, CheckoutView, apply_discount, cart_item_count, ScicomView, baseView, SponsorsView, create_submission, \
    scicom_dashboard, export_scicom_submissions_excel, submit_accepted_abstract, accepted_submissions_dashboard, \
    toggle_scicom_submission_mode, update_scicom_deadlines

urlpatterns = [
                  path("privacy/", public_pages.privacy, name="privacy"),
                  path("sitemap.xml", public_pages.sitemap, name="sitemap"),
                  path("robots.txt", public_pages.robots, name="robots"),
                  path('', baseView.as_view(), name='seminar_list'),
                  path('faculties/', views.FacultyView.as_view(), name='faculties'),
                  path('registration/guidelines/', ScicomView.as_view(template_name='jump/guidelines.html'),
                       name='participant_guidelines'),
                  path('registration/', views.registration, name='registration'),
                  path('timeline/', RedirectView.as_view(url="/#timeline"), name='timeline_page'),
                  path('submission/create/', create_submission, name='create_submission'),
                  path('submission/accepted/', submit_accepted_abstract, name='submit_accepted_abstract'),
                  path('accepted/dashboard/', accepted_submissions_dashboard, name='accepted_submissions_dashboard'),
                  path('sponsors/', SponsorsView.as_view(), name='sponsors'),
                  path('cart_item_count/', cart_item_count, name='cart_item_count'),
                  path('seminar/<int:pk>/', SeminarDetailView.as_view(), name='seminar_detail'),
                  path('seminars/', SeminarsView.as_view(), name='seminar_page'),
                  path('workshops/', WorkshopView.as_view(), name='workshop_page'),
                  path('scientific_competition/', ScicomView.as_view(), name='scicom_page'),
                  path('cart/', CartDetailView.as_view(), name='cart_detail'),
                  path('programs/partial/', views.seminar_catalogue_partial, name='seminar_catalogue_partial'),
                  path('about_us/', RedirectView.as_view(url="/#about"), name='about_us'),
                  path('remove_from_cart/<int:item_id>/', RemoveFromCartView.as_view(), name='remove_from_cart'),
                  path('add_to_cart/<int:seminar_id>/', AddToCartView.as_view(), name='add_to_cart'),
                  path('checkout/', CheckoutView.as_view(), name='checkout'),
                  path('orders/<int:order_id>/invoice/', views.invoice, name='invoice'),
                  path('orders/<int:order_id>/document/', views.upload_order_document, name='upload_order_document'),
                  path('orders/<int:order_id>/cancel/', views.cancel_invoice, name='cancel_invoice'),
                  path('order-documents/<path:name>', views.order_document, name='order_document'),
                  path('apply_discount/', apply_discount, name='apply_discount'),
                  path('order_confirmed/', views.order_confirmed, name='order_confirmed'),
                  path('staff/website/', committee.website, name='committee_website'),
                  path('staff/manage/<slug:section>/', committee.manage, name='committee_manage'),
                  path('staff/orders/', views.admin_dashboard, {'section': 'orders'}, name='committee_orders'),
                  path('staff/capacity/', views.admin_dashboard, {'section': 'capacity'}, name='committee_capacity'),
                  path('staff/exports/', views.admin_dashboard, {'section': 'exports'}, name='committee_exports'),
                  path('admin_dashboard/', views.admin_dashboard, name='admin_dashboard'),
                  path('scicom_dashboard/', scicom_dashboard, name='scicom_dashboard'),
                  path('scicom_dashboard/toggle/', toggle_scicom_submission_mode,
                       name='toggle_scicom_submission_mode'),
                  path('scicom_dashboard/deadlines/', update_scicom_deadlines,
                       name='update_scicom_deadlines'),
                  path('confirm_order/<int:order_id>/', views.confirm_order_view, name='confirm_order'),
                  path('manual-ticket-upload/', views.manual_ticket_upload, name='manual_ticket_upload'),
                  path('export_orders/', views.export_orders_view, name='export_orders'),
                  path('export-orders/seminar/<int:seminar_id>/', views.export_orders_for_seminar_view,
                       name='export_orders_for_seminar'),
                  path('scicom/export/excel/', export_scicom_submissions_excel, name='export_scicom_excel'),
                  path('profile/', views.profile_view, name='profile'),
                  path('order_history/', views.order_history, name='order_history'),
                  path("ticket/booked/<uuid:ticket_id>/", views.ticket_booked_detail, name="ticket_booked_detail"),
                  path("staff/checkin/<uuid:ticket_id>/", views.staff_checkin, name="staff_checkin"),
                  path("staff/attendance/", views.attendance_dashboard, name="attendance_dashboard"),
                  path("staff/attendance/<int:seminar_id>/", views.attendance_detail, name="attendance_detail"),
                  path("my-tickets/", views.my_tickets, name="my_tickets"),
                  path("staff/attendance/<int:seminar_id>/export/", views.attendance_export_xlsx, name="attendance_export_xlsx"),
              ] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
