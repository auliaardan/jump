from django import forms
from django.contrib import admin

from .committee_forms import CONTENT_GROUPS, CONTENT_LABELS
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


class HomepageSelectionForm(forms.ModelForm):
    selected = forms.BooleanField(label="Show on homepage", required=False, initial=True,
                                  help_text="Only published entries appear when the section is enabled.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            page = WebsiteContent.objects.filter(pk=1).first()
            self.initial["selected"] = (getattr(page, self.association).filter(pk=self.instance.pk).exists()
                                        if page else self.association == "welcoming")

    @property
    def association(self):
        return "welcoming" if isinstance(self.instance, WelcomingSpeech) else "faculties"


class HomepageMemberAdmin(admin.ModelAdmin):
    form = HomepageSelectionForm

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if change and "selected" not in form.changed_data:
            return
        page, created = WebsiteContent.objects.select_for_update().get_or_create(pk=1)
        if created:
            page.welcoming.set(WelcomingSpeech.objects.all())
        relation = getattr(page, form.association)
        if form.cleaned_data["selected"]:
            relation.add(form.instance)
        else:
            relation.remove(form.instance)


@admin.register(WelcomingSpeech)
class WelcomingSpeechesAdmin(HomepageMemberAdmin):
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
class SymposiumFacultyAdmin(HomepageMemberAdmin):
    list_display = ("name", "title", "display_order", "is_published")



admin.site.register(Cart)
admin.site.register(CartItem)


@admin.register(WebsiteContent)
class WebsiteContentAdmin(admin.ModelAdmin):
    filter_horizontal = ("whatsapp_numbers", "email_contact")
    fieldsets = tuple((title, {"fields": fields}) for title, fields in CONTENT_GROUPS.values())

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name in CONTENT_LABELS:
            kwargs["label"] = CONTENT_LABELS[db_field.name]
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            # Without a website record all published speeches are shown.
            obj.welcoming.set(WelcomingSpeech.objects.all())

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not WebsiteContent.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
