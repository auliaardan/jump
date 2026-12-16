from django.contrib import admin

from .models import Seminar, Order, PaymentProof, WebsiteContent, Cart, CartItem, \
    WhatsAppNumber, email_contact, PaymentMethod, DiscountCode, WelcomingSpeech, TicketCategory, scicom_rules, qrcode, \
    Sponsor, ImageForPage, SciComSubmission, SciComSettings, SymposiumFaculty


@admin.register(TicketCategory)
class TicketCategoryAdmin(admin.ModelAdmin):
    readonly_fields = ("is_published",)


admin.site.register(scicom_rules)
admin.site.register(Order)
admin.site.register(qrcode)
admin.site.register(PaymentProof)
admin.site.register(PaymentMethod)
admin.site.register(DiscountCode)
admin.site.register(ImageForPage)



@admin.register(SciComSettings)
class SciComSettingsAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'accepting_new_submissions',
        'accepting_presentation_submissions',
        'new_submission_deadline',
        'presentation_submission_deadline',
    )
    list_editable = (
        'accepting_new_submissions',
        'accepting_presentation_submissions',
        'new_submission_deadline',
        'presentation_submission_deadline',
    )
    fields = (
        'accepting_new_submissions',
        'accepting_presentation_submissions',
        'new_submission_deadline',
        'presentation_submission_deadline',
    )

    def has_add_permission(self, request):
        return not SciComSettings.objects.exists()


@admin.register(SciComSubmission)
class SciComSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'submission_type',
        'abstract_title',
        'created_at',
        'is_accepted',
    )
    list_filter = ('submission_type', 'is_accepted')
    list_editable = ('is_accepted',)
    search_fields = ('user__nama_lengkap', 'abstract_title', 'abstract_authors')

    actions = ['mark_as_accepted']

    @admin.action(description='Mark selected abstracts as accepted')
    def mark_as_accepted(self, request, queryset):
        """
           For each SciComSubmission in the queryset that is not yet accepted,
            flip is_accepted=True and save(). Acceptance emails are sent manually.
        """
        accepted_count = 0
        # Only process those still False → avoid resending to already‐accepted rows
        for submission in queryset.filter(is_accepted=False):
            submission.is_accepted = True
            submission.save()  # acceptance emails are sent manually
            accepted_count += 1
        # Let the admin know how many were updated
        self.message_user(
            request,
            f"✅ {accepted_count} abstract(s) marked as accepted. Acceptance emails will be sent manually."
        )


class TicketCategoryInline(admin.TabularInline):
    model = TicketCategory
    readonly_fields = ("is_published",)
    extra = 1


@admin.register(Seminar)
class SeminarAdmin(admin.ModelAdmin):
    readonly_fields = ("is_published", "registration_opens_at", "registration_closes_at")
    list_display = ('title', 'date', 'end_date', 'location', 'category')
    inlines = [TicketCategoryInline]


@admin.register(WelcomingSpeech)
class WelcomingSpeechesAdmin(admin.ModelAdmin):
    list_display = ('name', 'title', 'display_order', 'is_published')


@admin.register(Sponsor)
class SponsorAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'display_order', 'is_published')


@admin.register(WhatsAppNumber)
class WhatsAppNumberAdmin(admin.ModelAdmin):
    list_display = ['name', 'number']


@admin.register(email_contact)
class PhoneNumberAdmin(admin.ModelAdmin):
    list_display = ['name', 'email']


@admin.register(SymposiumFaculty)
class SymposiumFacultyAdmin(admin.ModelAdmin):
    list_display = ("name", "title", "display_order", "is_published")



admin.site.register(Cart)
admin.site.register(CartItem)


@admin.register(WebsiteContent)
class WebsiteContentAdmin(admin.ModelAdmin):
    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "faculties":
            kwargs["label"] = "Show on homepage"
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    filter_horizontal = ("welcoming", "faculties", "whatsapp_numbers", "email_contact")
    fieldsets = (
        ("Hero and About JUMP", {"fields": (
            "hero_description", "about_intro", "about_heading",
            "about_left_heading", "about_left_text", "about_right_heading", "about_right_text",
            "about_image_1", "about_image_2", "about_image_3", "about_image_4", "about_image_5",
        )}),
        ("Programme", {"fields": (
            "symposium_intro", "symposium_details", "flyer_image", "at_a_glance_text",
            "at_a_glance_image", "workshop_intro", "workshop_details",
        )}),
        ("Registration and science", {"fields": (
            "registration_description", "registration_instructions", "scientific_intro", "scientific_details",
        )}),
        ("Visitor information", {"fields": (
            "venue_name", "venue_address", "venue_image", "venue_maps_url", "venue_booking_url",
            "booklet_url", "whatsapp_numbers", "email_contact",
        )}),
        ("Selections", {"fields": ("welcoming", "faculties"),
                        "description": "Select homepage speeches and faculty. Only published entries appear."}),
        ("Homepage visibility", {"fields": (
            "show_welcoming_speeches", "show_faculty", "show_venue", "show_contacts",
            "show_sponsors", "show_booklet",
        )}),
        ("Countdown", {"fields": ("countdown_mode", "countdown_title", "countdown_target")}),
    )

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not WebsiteContent.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
