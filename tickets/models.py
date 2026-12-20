import os
# models.py
import uuid
from datetime import date, datetime
from io import BytesIO
from django.urls import reverse

# pip install qrcode[pil]
import qrcode as qr_lib
from PIL import Image
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator, URLValidator
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .storage import OrderDocumentStorage
from jump_project import settings
from jump_project.settings import AUTH_USER_MODEL as User


class ImageForPage(models.Model):
    WORKSHOP = 'Workshop'
    SEMINAR = 'Seminar'
    SCICOM = 'Scicom'
    CATEGORY_CHOICES = [
        (WORKSHOP, 'Workshop'),
        (SEMINAR, 'Seminar'),
        (SCICOM, 'Scicom'),
    ]
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES, default=SEMINAR)
    image = models.ImageField(upload_to='images/', blank=True, null=True)

    def __str__(self):
        return f"{self.image}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        image_fields = [
            self.image,
        ]

        for image_field in image_fields:
            if image_field:
                self.compress_image(image_field)

    def compress_image(self, image_field):
        img = Image.open(image_field.path)

        if img.mode != 'RGB':
            img = img.convert('RGB')

        img.save(image_field.path, 'JPEG', quality=85, optimize=True)


class scicom_rules(models.Model):
    rule_name = models.TextField(blank=False, default="Sample Description")
    rule_description = models.TextField(blank=True, null=True, default="Sample Description")
    pdf_file = models.FileField(upload_to='scicom_pdfs/', blank=True, null=True)

    def __str__(self):
        return f"{self.rule_name}"

    def get_description_lines(self):
        if self.rule_description:
            return self.rule_description.splitlines()
        else:
            return []


def default_scicom_new_submission_deadline():
    return timezone.datetime(2026, 6, 6, 0, 0, tzinfo=timezone.get_fixed_timezone(420))


def default_scicom_presentation_submission_deadline():
    return timezone.datetime(2026, 6, 23, 23, 59, tzinfo=timezone.get_fixed_timezone(420))


class SciComSettings(models.Model):
    accepting_new_submissions = models.BooleanField(
        verbose_name="Accepting new submissions",
        default=False,
        help_text="When enabled, the Scientific Competition page will accept new submissions."
    )
    accepting_presentation_submissions = models.BooleanField(
        verbose_name="Accepting presentation submissions",
        default=False,
        help_text="When enabled, the Scientific Competition page will accept presentation materials "
                  "for accepted abstracts."
    )
    new_submission_deadline = models.DateTimeField(
        verbose_name="New submission deadline",
        default=default_scicom_new_submission_deadline,
        help_text="Deadline for accepting new Scientific Competition submissions."
    )
    presentation_submission_deadline = models.DateTimeField(
        verbose_name="Presentation submission deadline",
        default=default_scicom_presentation_submission_deadline,
        help_text="Deadline for accepting presentation materials from accepted abstracts."
    )

    def __str__(self):
        if self.accepting_presentation_submissions:
            status = "Accepting Presentation Submissions"
        elif self.accepting_new_submissions:
            status = "Accepting New Submissions"
        else:
            status = "Submissions Closed"
        return f"SciCom Settings ({status})"


@receiver(post_delete, sender=scicom_rules)
def delete_pdf_file(sender, instance, using, **kwargs):
    document = instance.pdf_file
    if not document:
        return

    def delete_if_unused():
        if not sender.objects.using(using).filter(pdf_file=document.name).exists():
            document.storage.delete(document.name)

    transaction.on_commit(delete_if_unused, using=using)


class qrcode(models.Model):
    link = models.URLField(blank=False,
                           default="https://www.example.com",
                           help_text="Enter a valid URL starting with http:// or https://")
    image = models.ImageField(upload_to="qrcode/", blank=False, null=False)

    def delete(self, *args, **kwargs):
        if self.image:
            if os.path.isfile(self.image.path):
                os.remove(self.image.path)
        super().delete(*args, **kwargs)


class PaymentMethod(models.Model):
    pay_method = models.TextField(blank=False, default="Sample Description")

    def __str__(self):
        return f"{self.pay_method}"


class workshops_page(models.Model):
    text_section_one = models.TextField(blank=False, default="Sample Description")
    text_section_two = models.TextField(blank=False, default="Sample Description")


class seminars_page(models.Model):
    text_section_one = models.TextField(blank=False, default="Sample Description")
    text_section_two = models.TextField(blank=False, default="Sample Description")
    flyer_image = models.ImageField(upload_to='seminars_page/', blank=True, null=True)
    at_a_glance_text = models.TextField(blank=True, default="Sample Description")
    at_a_glance_image = models.ImageField(upload_to='seminars_page/', blank=True, null=True)
    venue_name = models.CharField(max_length=200, blank=True, default="Sample Description")
    venue_image = models.ImageField(upload_to='seminars_page/', blank=True, null=True)
    venue_booking_link = models.URLField(blank=True, null=True)
    register_seminar = models.ForeignKey(
        "Seminar",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="symposium_register_pages",
    )


class SymposiumFaculty(models.Model):
    topic = models.CharField(max_length=255, blank=True, default="")
    institution = models.CharField(max_length=200, blank=True, default="")
    scientific_category = models.CharField(max_length=120, blank=True, default="")
    role = models.CharField(max_length=120, blank=True, default="")
    is_published = models.BooleanField(default=False)

    symposium_page = models.ForeignKey(
        seminars_page, null=True, blank=True, editable=False,
        on_delete=models.SET_NULL,
        related_name="faculties",
    )
    name = models.CharField(max_length=120, blank=True)
    title = models.CharField(max_length=120, blank=True)
    image = models.ImageField(upload_to='seminars_page/faculties/')
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return self.name or f"Faculty {self.pk}"


class WelcomingSpeech(models.Model):
    category = models.CharField(max_length=120, blank=True, default="")
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    title = models.TextField(blank=False, default="Sample Description")
    image = models.ImageField(upload_to='about_us/', )
    name = models.TextField(blank=False, default="Sample Description")
    quote = models.TextField(blank=True, default="")
    speech = models.TextField(blank=False, default="Sample Description")

    def __str__(self):
        return f"{self.name}"

    def save(self, *args, **kwargs):
        uploaded = self.image and not self.image._committed
        super().save(*args, **kwargs)

        if uploaded:
            self.compress_image(self.image)

    def compress_image(self, image_field):
        img = Image.open(image_field.path)

        if img.mode != 'RGB':
            img = img.convert('RGB')

        img.save(image_field.path, 'JPEG', quality=85, optimize=True)


@receiver(post_delete, sender=WelcomingSpeech)
def delete_welcoming_image(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)


class Sponsor(models.Model):
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    LARGE = 'Large'
    MEDIUM = 'Medium'
    SMALL = 'Small'
    CATEGORY_CHOICES = [
        (LARGE, 'Large'),
        (MEDIUM, 'Medium'),
        (SMALL, 'Small'),
    ]

    name = models.TextField(blank=False, default="Sample Description")
    image = models.ImageField(upload_to='sponsor_images/', )
    banner = models.ImageField(upload_to='sponsor_banner_images/', blank=True, null=True)
    category = models.CharField(max_length=8, choices=CATEGORY_CHOICES, default=SMALL)
    youtube_video_id = models.CharField(max_length=20, blank=True, null=True,
                                        help_text="YouTube video ID for the sponsor")

    def __str__(self):
        return f"{self.name}"

    def save(self, *args, **kwargs):
        image_fields = [
            self.image,
            self.banner,
        ]
        uploads = [image for image in image_fields if image and not image._committed]
        super().save(*args, **kwargs)
        for image_field in uploads:
            self.compress_image(image_field)

    def compress_image(self, image_field):
        try:
            img = Image.open(image_field.path)
            if img.mode != 'RGB':
                img = img.convert('RGB')
            img.save(image_field.path, 'JPEG', quality=85, optimize=True)
        except IOError:
            pass


@receiver(post_delete, sender=Sponsor)
def delete_sponsor_image(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)


class landing_page(models.Model):
    show_welcoming_speeches = models.BooleanField(default=True)
    show_faculty = models.BooleanField(default=True)
    show_venue = models.BooleanField(default=True)
    show_contacts = models.BooleanField(default=True)
    show_sponsors = models.BooleanField(default=True)
    show_booklet = models.BooleanField(default=True)

    header_section_one = models.TextField(blank=False, default="Sample Description")
    text_section_one = models.TextField(blank=False, default="Sample Description")
    image_section_one = models.ImageField(upload_to='landingpage_images/', )
    # Welcoming Message
    welcoming = models.ManyToManyField(WelcomingSpeech, blank=True)
    # Section 2
    header_section_two = models.CharField(max_length=100, blank=False, default="Sample Description")
    text_section_two = models.TextField(blank=False, default="Sample Description")
    image_section_two_left = models.ImageField(upload_to='landingpage_images/', )
    image_section_two_header_left = models.CharField(max_length=100, blank=False, default="Sample Description")
    image_section_two_text_left = models.CharField(max_length=100, blank=False, default="Sample Description")
    image_section_two_right = models.ImageField(upload_to='landingpage_images/', )
    image_section_two_header_right = models.CharField(max_length=100, blank=False, default="Sample Description")
    image_section_two_text_right = models.CharField(max_length=100, blank=False, default="Sample Description")
    # Section 3
    header_section_three = models.TextField(blank=False, default="Sample Description")
    text_section_three = models.TextField(blank=False, default="Sample Description")
    image_section_three_left = models.ImageField(upload_to='landingpage_images/', )
    image_section_three_right = models.ImageField(upload_to='landingpage_images/', )
    # Sponsor Images
    sponsor = models.ManyToManyField(Sponsor, blank=True)

    def save(self, *args, **kwargs):
        image_fields = [
            self.image_section_two_left,
            self.image_section_two_right,
            self.image_section_three_left,
            self.image_section_three_right
        ]
        uploads = [image for image in image_fields if image and not image._committed]
        super().save(*args, **kwargs)
        for image_field in uploads:
            self.compress_image(image_field)

    def compress_image(self, image_field):
        img = Image.open(image_field.path)

        if img.mode != 'RGB':
            img = img.convert('RGB')

        img.save(image_field.path, 'JPEG', quality=85, optimize=True)

    def delete(self, *args, **kwargs):
        # Delete image files when the instance is deleted
        image_fields = [
            self.image_section_one,
            self.image_section_two_left,
            self.image_section_two_right,
            self.image_section_three_left,
            self.image_section_three_right
        ]

        for image_field in image_fields:
            if image_field and os.path.isfile(image_field.path):
                os.remove(image_field.path)

        super().delete(*args, **kwargs)


class WhatsAppNumber(models.Model):
    name = models.CharField(max_length=100, blank=False, default="Contact Name")
    number = models.CharField(max_length=100, blank=False, default="62812345678", help_text="+62812345678 tanpa +")

    def __str__(self):
        return f"{self.name}: {self.number}"


class email_contact(models.Model):
    name = models.CharField(max_length=100, blank=False, default="Email Name")
    email = models.CharField(max_length=100, blank=False, default="admin@jakartaurologymedicalupdate.id",
                             help_text="contoh@gmail.com")

    def __str__(self):
        return f"{self.name}: {self.email}"


class about_us(models.Model):
    text_section_one = models.TextField(blank=False, default="Sample Description")
    header_section_two = models.CharField(max_length=100, blank=False, default="Sample Description")
    subheader_section_two_left = models.CharField(max_length=100, blank=False, default="Sample Description")
    text_section_two_left = models.TextField(blank=False, default="Sample Description")
    subheader_section_two_right = models.CharField(max_length=100, blank=False, default="Sample Description")
    text_section_two_right = models.TextField(blank=False, default="Sample Description")

    # Up to 5 images allowed
    image_section_two_1 = models.ImageField(upload_to='about_us_images/', blank=True, null=True)
    image_section_two_2 = models.ImageField(upload_to='about_us_images/', blank=True, null=True)
    image_section_two_3 = models.ImageField(upload_to='about_us_images/', blank=True, null=True)
    image_section_two_4 = models.ImageField(upload_to='about_us_images/', blank=True, null=True)
    image_section_two_5 = models.ImageField(upload_to='about_us_images/', blank=True, null=True)

    whatsapp_numbers = models.ManyToManyField(WhatsAppNumber, blank=True)
    email_contact = models.ManyToManyField(email_contact, blank=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        image_fields = [
            self.image_section_two_1,
            self.image_section_two_2,
            self.image_section_two_3,
            self.image_section_two_4,
            self.image_section_two_5,
        ]

        for image_field in image_fields:
            if image_field:
                self.compress_image(image_field)

    def compress_image(self, image_field):
        img = Image.open(image_field.path)

        if img.mode != 'RGB':
            img = img.convert('RGB')

        img.save(image_field.path, 'JPEG', quality=85, optimize=True)


# Ticket General
class Seminar(models.Model):
    SEMINAR = 'Seminar'
    WORKSHOP = 'Workshop'
    CATEGORY_CHOICES = [
        (SEMINAR, 'Seminar'),
        (WORKSHOP, 'Workshop'),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=False, default="Sample Description")
    image = models.ImageField(upload_to='seminar_images/', blank=True, null=True)
    date = models.DateTimeField()
    end_date = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=200, null=True, blank=True, default="RSCM")
    category = models.CharField(max_length=8, choices=CATEGORY_CHOICES, default=SEMINAR)

    short_title = models.CharField(max_length=120, blank=True, default="")
    subtitle = models.CharField(max_length=255, blank=True, default="")
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)
    registration_opens_at = models.DateTimeField(null=True, blank=True)
    registration_closes_at = models.DateTimeField(null=True, blank=True)

    @property
    def display_title(self):
        return self.short_title.strip() or self.title

    def clean(self):
        super().clean()
        opens, closes = self.registration_opens_at, self.registration_closes_at
        # Field validation reports invalid dates. Compare only complete datetime pairs.
        if isinstance(opens, datetime) and isinstance(closes, datetime):
            zone = timezone.get_default_timezone()
            if timezone.is_naive(opens):
                opens = timezone.make_aware(opens, zone)
            if timezone.is_naive(closes):
                closes = timezone.make_aware(closes, zone)
            if opens >= closes:
                raise ValidationError({"registration_closes_at": "Closing must be after opening."})

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        uploaded = self.image and not self.image._committed
        super().save(*args, **kwargs)
        if uploaded:
            self.compress_image()

    def compress_image(self):
        img = Image.open(self.image.path)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        img.save(self.image.path, 'JPEG', quality=85, optimize=True)

    @property
    def registration_status(self):
        now = timezone.now()
        if (not self.is_published or timezone.localdate(self.end_date or self.date) < timezone.localdate(now)
                or (self.registration_closes_at and now >= self.registration_closes_at)):
            return "Closed"
        if self.registration_opens_at and now < self.registration_opens_at:
            return "Scheduled"
        return "Open"

    @property
    def total_available_seats(self):
        return sum(category.available_seats for category in self.ticket_categories.all())

    @property
    def total_remaining_seats(self):
        return sum(category.remaining_seats for category in self.ticket_categories.all())


class TicketCategory(models.Model):
    seminar = models.ForeignKey(Seminar, on_delete=models.CASCADE, related_name='ticket_categories')
    name = models.CharField(max_length=100, default="umum")  # e.g., 'Student', 'Consultant', 'GP'
    price = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    available_seats = models.IntegerField(default=1)
    reserved_seats = models.IntegerField(default=0)
    booked_seats = models.IntegerField(default=0)
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.seminar.title} - {self.name}"

    @property
    def remaining_seats(self):
        return self.available_seats - (self.reserved_seats + self.booked_seats)

    @property
    def can_register(self):
        return self.is_published and self.seminar.registration_status == "Open"

    def reserve_seats(self, quantity):
        if self.reserved_seats + quantity <= self.available_seats - self.booked_seats:
            self.reserved_seats += quantity
            self.save()
        else:
            raise ValueError("Cannot reserve more seats than available.")

    def release_seats(self, quantity):
        self.reserved_seats = max(self.reserved_seats - quantity, 0)
        self.save()


class DiscountCode(models.Model):
    code = models.CharField(max_length=50, unique=True)
    discount_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    usage_limit = models.PositiveIntegerField()
    used_count = models.PositiveIntegerField(default=0)

    def is_valid(self):
        now = timezone.now()
        return self.valid_from <= now <= self.valid_to and self.used_count < self.usage_limit

    def apply_discount(self, total):
        return total - (total * (self.discount_percentage / 100))

    def __str__(self):
        return self.code


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

    def __str__(self):
        return f'Cart for {self.user.username}'


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE)
    ticket_category = models.ForeignKey(TicketCategory, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.quantity} of {self.ticket_category.seminar.title} ({self.ticket_category.name})'

    def total_price(self):
        return self.quantity * self.ticket_category.price


@receiver(pre_save, sender=CartItem)
def track_initial_quantity(sender, instance, **kwargs):
    if instance.pk:
        instance._initial_quantity = CartItem.objects.get(pk=instance.pk).quantity
    else:
        instance._initial_quantity = 0


@receiver(post_save, sender=CartItem)
def reserve_seats_on_save(sender, instance, created, **kwargs):
    initial_quantity = getattr(instance, '_initial_quantity', 0)
    quantity_difference = instance.quantity - initial_quantity
    if quantity_difference > 0:
        instance.ticket_category.reserve_seats(quantity_difference)
    elif quantity_difference < 0:
        instance.ticket_category.release_seats(-quantity_difference)


@receiver(post_delete, sender=CartItem)
def release_seats_on_delete(sender, instance, **kwargs):
    instance.ticket_category.release_seats(instance.quantity)


class Order(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    is_confirmed = models.BooleanField(default=False)
    confirmation_date = models.DateTimeField(null=True, blank=True)
    # Null identifies registrations created before invoice-first checkout, including manual issuance.
    payment_instructions = models.TextField(blank=True, default="", editable=False)
    invoice_total = models.DecimalField(max_digits=12, decimal_places=0, null=True, editable=False)
    discount_code = models.ForeignKey(DiscountCode, null=True, on_delete=models.SET_NULL, editable=False)
    cancelled_at = models.DateTimeField(null=True, editable=False)
    transaction_id = models.CharField(max_length=100, null=True, blank=True)

    def __str__(self):
        return f"Order #{self.id} by {self.user.username}"

    @property
    def can_upload_document(self):
        return (self.invoice_total is not None and not self.is_confirmed and not self.cancelled_at
                and not self.paymentproof_set.all())

    @property
    def registration_status(self):
        if self.cancelled_at:
            return "Cancelled"
        if self.is_confirmed:
            return "Confirmed"
        if self.can_upload_document:
            return "Awaiting document"
        return "Awaiting verification"

    @property
    def can_cancel(self):
        return (self.invoice_total is not None and not self.is_confirmed and not self.cancelled_at
                and not any(doc.document_type == PaymentProof.PAYMENT for doc in self.paymentproof_set.all()))

    @property
    def seminars(self):
        # Fetch seminars through OrderItems
        seminar_ids = self.orderitem_set.values_list('ticket_category__seminar_id', flat=True)
        return Seminar.objects.filter(id__in=seminar_ids).distinct()


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    ticket_category = models.ForeignKey(TicketCategory, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Store the price at the time of purchase
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.quantity} of {self.ticket_category.seminar.title} ({self.ticket_category.name})'


class PaymentProof(models.Model):
    PAYMENT = "payment"
    GUARANTEE = "guarantee"
    document_type = models.CharField(
        max_length=10, choices=[(PAYMENT, "Payment proof"), (GUARANTEE, "Guarantee letter")], default=PAYMENT,
    )
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    proof = models.FileField(
        upload_to='payment_proofs/', storage=OrderDocumentStorage(),
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'gif', 'webp', 'pdf'])
        ],
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    price_paid = models.DecimalField(max_digits=12, decimal_places=0, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(
            check=~models.Q(document_type="guarantee") | models.Q(price_paid=0),
            name="guarantee_has_zero_payment",
        )]

    def __str__(self):
        return f"Proof for {self.order.id}"


class SciComSubmission(models.Model):
    # Submission Types
    ABSTRACT = 'abstract'
    VIDEO = 'video'
    FLYER = 'flyer'
    SUBMISSION_TYPE_CHOICES = [
        (ABSTRACT, 'Paper Abstract'),
        (VIDEO, 'Educative Video'),
        (FLYER, 'Educative Flyer'),
    ]

    # Paper Types (only used if submission_type = ABSTRACT)
    ORIGINAL_ARTICLE = 'Original Article'
    CASE_REPORT = 'Case Report'
    PRIMARY_STUDY = 'Primary Study'
    SECONDARY_STUDY = 'Secondary Study'
    SYSTEMATIC_REVIEW = 'Systematic Review'
    META_ANALYSIS = 'Meta Analysis'
    PAPER_TYPE_CHOICES = [
        (ORIGINAL_ARTICLE, 'Original Article'),
        (CASE_REPORT, 'Case Report'),
        (PRIMARY_STUDY, 'Primary Study'),
        (SECONDARY_STUDY, 'Secondary Study'),
        (SYSTEMATIC_REVIEW, 'Systematic Review'),
        (META_ANALYSIS, 'Meta Analysis'),
    ]
    UROLOGIST = 'Urologist'
    RESIDENT = 'Resident'
    GENERAL_PRACTITIONER = 'General Practitioner'
    MEDICAL_STUDENT = 'Medical Student'
    OCCUPATION_CHOICES = [
        (UROLOGIST, 'Urologist'),
        (RESIDENT, 'Resident'),
        (GENERAL_PRACTITIONER, 'General Practitioner'),
        (MEDICAL_STUDENT, 'Medical Student'),
    ]

    # We still store "address" if you want that separate from CustomUser
    address = models.TextField(blank=False, null=False, default="Jakarta, Indonesia")

    occupation = models.CharField(
        max_length=20,
        choices=OCCUPATION_CHOICES,
        default=UROLOGIST
    )

    # Link to your CustomUser
    user = models.ForeignKey(
        User,  # "yourapp.CustomUser" also works
        on_delete=models.CASCADE,
        related_name='submissions'
    )

    # The "type" of this submission (Abstract, Video, or Flyer)
    submission_type = models.CharField(
        max_length=10,
        choices=SUBMISSION_TYPE_CHOICES,
        default=ABSTRACT
    )

    # For Abstract
    abstract_title = models.CharField(max_length=250, blank=True, null=True)
    paper_type = models.CharField(
        max_length=50,
        choices=PAPER_TYPE_CHOICES,
        blank=True,
        null=True,
        help_text="Only valid for Abstract submission"
    )
    abstract_authors = models.TextField(
        blank=True,
        null=True,
        help_text="List authors separated by commas",

    )
    abstract_text = models.TextField(blank=True, null=True)
    link_abstract = models.URLField(
        blank=True,
        null=True,
        help_text="Link to the full abstract or PDF (Google Drive, etc.)"
    )

    # For Educative Video
    video_title = models.CharField(max_length=250, blank=True, null=True)
    video_authors = models.TextField(
        blank=True,
        null=True,
        help_text="List authors separated by commas"
    )
    link_video = models.URLField(blank=True, null=True)

    # For Educative Flyer
    flyer_title = models.CharField(max_length=250, blank=True, null=True)
    flyer_authors = models.TextField(
        blank=True,
        null=True,
        help_text="List authors separated by commas"
    )
    link_flyer = models.URLField(blank=True, null=True)

    is_accepted = models.BooleanField(
        default=False,
        help_text="Tick to mark this abstract as accepted."
    )
    accepted_email_sent = models.BooleanField(
        default=False,
        help_text="Set when the acceptance email has been sent to the submitter."
    )
    confirmation_email_sent = models.BooleanField(
        default=False,
        help_text="Set when the submission confirmation email has been sent."
    )

    created_at = models.DateTimeField(auto_now_add=True)

    # --------------------------------
    # PROPERTIES to pull from user
    # --------------------------------
    @property
    def name(self):
        """Full name from the CustomUser (nama_lengkap)."""
        return self.user.nama_lengkap

    @property
    def affiliation(self):
        """Institution from the CustomUser."""
        return self.user.institution

    @property
    def email(self):
        """Email from the CustomUser (AbstractUser email field)."""
        return self.user.email

    @property
    def phone(self):
        """Phone from the CustomUser (Nomor_telpon)."""
        return self.user.Nomor_telpon

    # If you need to check if user "already registered" for a "Seminar"
    # We'll assume you have an Order model referencing TicketCategory -> Seminar
    @property
    def already_registered(self):
        """
        Checks if this user has a confirmed order (is_confirmed=True)
        for a Seminar (category='Seminar').
        """
        return Order.objects.filter(
            user=self.user,
            is_confirmed=True,
            orderitem__ticket_category__seminar__category='Seminar'
        ).exists()

    def __str__(self):
        # e.g. "abstract by John Doe" or "flyer by Jane"
        return f"{self.submission_type} by {self.name}"

    def clean(self):
        """Optional: Validation logic for required fields based on submission_type."""
        if self.submission_type == self.ABSTRACT:
            # Enforce required abstract fields
            required_fields = ['abstract_title', 'paper_type', 'abstract_authors', 'abstract_text']
            for field_name in required_fields:
                value = getattr(self, field_name)
                if not value:
                    raise ValidationError(
                        f"{field_name.replace('_', ' ').title()} is required for Abstract submissions.")

            # Check only the allowed paper types
            valid_paper_types = [choice[0] for choice in self.PAPER_TYPE_CHOICES]
            if self.paper_type and self.paper_type not in valid_paper_types:
                raise ValidationError("Invalid paper_type provided for Abstract submission.")

        elif self.submission_type == self.VIDEO:
            required_fields = ['video_title', 'video_authors', 'link_video']
            for field_name in required_fields:
                value = getattr(self, field_name)
                if not value:
                    raise ValidationError(f"{field_name.replace('_', ' ').title()} is required for Video submissions.")

        elif self.submission_type == self.FLYER:
            required_fields = ['flyer_title', 'flyer_authors', 'link_flyer']
            for field_name in required_fields:
                value = getattr(self, field_name)
                if not value:
                    raise ValidationError(f"{field_name.replace('_', ' ').title()} is required for Flyer submissions.")

    def save(self, *args, **kwargs):
        # run model validation
        self.clean()
        super().save(*args, **kwargs)


class SymposiumCountdown(models.Model):
    title = models.CharField(max_length=200, default="Symposium Countdown")
    date = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.date:%Y-%m-%d %H:%M}"


class AcceptedAbstractSubmission(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    abstract = models.ForeignKey(
        SciComSubmission,
        on_delete=models.CASCADE,
        limit_choices_to={'submission_type': SciComSubmission.ABSTRACT}
    )
    ppt_link = models.URLField(
        help_text="Link to the PowerPoint presentation",
        blank=True
    )
    poster_link = models.URLField(
        help_text="Link to the E-Poster",
        blank=True
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Accepted Abstract #{self.id} by {self.user.nama_lengkap}"


class Ticket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    order = models.ForeignKey('Order', on_delete=models.CASCADE, related_name='tickets')
    order_item = models.ForeignKey('OrderItem', on_delete=models.CASCADE, related_name='tickets')

    attendee_name = models.CharField(max_length=255, blank=True, null=True)  # optional
    checked_in = models.BooleanField(default=False)
    checked_in_at = models.DateTimeField(blank=True, null=True)

    qr_image = models.ImageField(upload_to="tickets/qr/", blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def mark_checked_in(self):
        """Return True only for the request that recorded first attendance."""
        updated = Ticket.objects.filter(pk=self.pk, checked_in=False).update(
            checked_in=True, checked_in_at=timezone.now(),
        )
        self.refresh_from_db(fields=["checked_in", "checked_in_at"])
        return bool(updated)

    def get_absolute_url(self):
        return reverse("ticket_booked_detail", kwargs={"ticket_id": self.id})

    def generate_qr(self, absolute_ticket_url: str):
        qr = qr_lib.QRCode(box_size=10, border=3)
        qr.add_data(absolute_ticket_url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        filename = f"ticket-{self.id}.png"
        self.qr_image.save(filename, ContentFile(buffer.getvalue()), save=False)


class EditionQuerySet(models.QuerySet):
    def bulk_create(self, *args, **kwargs):
        # An upsert could otherwise unpublish the active edition without taking the lock.
        raise ValidationError("Save conference editions individually.")

    def update(self, **kwargs):
        if "is_published" in kwargs:
            raise ValidationError("Change publication through an edition instance.")
        return super().update(**kwargs)


class ConferenceEdition(models.Model):
    year = models.PositiveSmallIntegerField(
        unique=True, validators=[MinValueValidator(1000), MaxValueValidator(9999)],
    )
    name = models.CharField(max_length=200)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_published = models.BooleanField(default=False)
    logo = models.ImageField(upload_to="conference_editions/logos/", blank=True)
    hero_artwork = models.ImageField(upload_to="conference_editions/hero/", blank=True)
    venue_name = models.CharField(max_length=200, blank=True, default="")
    venue_address = models.TextField(blank=True, default="")
    booklet_url = models.URLField(max_length=1000, blank=True, default="")

    objects = EditionQuerySet.as_manager()

    class Meta:
        ordering = ["-year"]

    def __str__(self):
        return f"{self.name} ({self.year})"

    def clean(self):
        super().clean()
        if self.name and not self.name.strip():
            raise ValidationError({"name": "Enter a conference name."})
        if (isinstance(self.start_date, date) and isinstance(self.end_date, date)
                and self.end_date < self.start_date):
            raise ValidationError({"end_date": "End date cannot precede start date."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.full_clean()
        if self.pk is not None:
            # Serialize publication changes with activation. The UPDATE locks the edition second.
            settings = ConferenceSiteSettings.objects.select_for_update().get(pk=1)
            if settings.active_edition_id == self.pk and not self.is_published:
                raise ValidationError({"is_published": "Switch editions before unpublishing."})
        return super().save(*args, **kwargs)


class SiteSettingsQuerySet(models.QuerySet):
    """The migration owns the single row. Only activate() may change it."""

    def update(self, **kwargs):
        raise ValidationError("Use ConferenceSiteSettings.activate().")

    def bulk_create(self, *args, **kwargs):
        raise ValidationError("The site configuration already exists.")

    def delete(self):
        raise ValidationError("The site configuration is permanent.")


class ConferenceSiteSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    active_edition = models.ForeignKey(
        ConferenceEdition, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )

    objects = SiteSettingsQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(check=models.Q(id=1), name="tickets_single_site_settings"),
        ]

    @classmethod
    def load(cls):
        """Read the migration-created row without creating anything on GET."""
        return cls.objects.get(pk=1)

    @classmethod
    @transaction.atomic
    def activate(cls, edition_id):
        # Always lock configuration first, then the target edition.
        config = cls.objects.select_for_update().get(pk=1)
        edition = ConferenceEdition.objects.select_for_update().get(pk=edition_id)
        if not edition.is_published:
            raise ValidationError({"active_edition": "Publish the edition before activation."})
        config.active_edition = edition
        config._save_activation()
        return config

    def _save_activation(self):
        super().save(update_fields=["active_edition"])

    def save(self, *args, **kwargs):
        raise ValidationError("Use ConferenceSiteSettings.activate().")

    def delete(self, *args, **kwargs):
        raise ValidationError("The site configuration is permanent.")


class WebsiteContentQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if {"pk", "id"} & kwargs.keys():
            raise ValidationError("The website content identity is fixed.")
        return super().update(**kwargs)

    def bulk_create(self, *args, **kwargs):
        raise ValidationError("Use the single website content form.")


class WebsiteContent(models.Model):
    class Mode(models.TextChoices):
        AUTOMATIC = "automatic", "Automatic"
        CUSTOM = "custom", "Custom"
        HIDDEN = "hidden", "Hidden"

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    hero_description = models.TextField(blank=True, default="")
    about_intro = models.TextField(blank=True, default="")
    about_heading = models.CharField(max_length=100, blank=True, default="")
    about_left_heading = models.CharField(max_length=100, blank=True, default="")
    about_left_text = models.TextField(blank=True, default="")
    about_right_heading = models.CharField(max_length=100, blank=True, default="")
    about_right_text = models.TextField(blank=True, default="")
    about_image_1 = models.ImageField(upload_to="website/about/", blank=True)
    about_image_2 = models.ImageField(upload_to="website/about/", blank=True)
    about_image_3 = models.ImageField(upload_to="website/about/", blank=True)
    about_image_4 = models.ImageField(upload_to="website/about/", blank=True)
    about_image_5 = models.ImageField(upload_to="website/about/", blank=True)

    symposium_intro = models.TextField(blank=True, default="")
    symposium_details = models.TextField(blank=True, default="")
    flyer_image = models.ImageField(upload_to="website/symposium/", blank=True)
    at_a_glance_text = models.TextField(blank=True, default="")
    at_a_glance_image = models.ImageField(upload_to="website/symposium/", blank=True)
    workshop_intro = models.TextField(blank=True, default="")
    workshop_details = models.TextField(blank=True, default="")
    registration_description = models.TextField(blank=True, default="")
    registration_instructions = models.TextField(blank=True, default="")
    scientific_intro = models.TextField(blank=True, default="")
    scientific_details = models.TextField(blank=True, default="")

    venue_name = models.CharField(max_length=200, blank=True, default="")
    venue_address = models.TextField(blank=True, default="")
    venue_image = models.ImageField(upload_to="website/venue/", blank=True)
    web_urls = [URLValidator(schemes=["http", "https"])]
    venue_maps_url = models.URLField(max_length=1000, blank=True, default="", validators=web_urls)
    venue_booking_url = models.URLField(max_length=1000, blank=True, default="", validators=web_urls)
    booklet_url = models.URLField(max_length=1000, blank=True, default="", validators=web_urls)

    welcoming = models.ManyToManyField(WelcomingSpeech, blank=True)
    faculties = models.ManyToManyField(SymposiumFaculty, blank=True)
    whatsapp_numbers = models.ManyToManyField(WhatsAppNumber, blank=True)
    email_contact = models.ManyToManyField(email_contact, blank=True)
    show_welcoming_speeches = models.BooleanField(default=True)
    show_faculty = models.BooleanField(default=True)
    show_venue = models.BooleanField(default=True)
    show_contacts = models.BooleanField(default=True)
    show_sponsors = models.BooleanField(default=True)
    show_booklet = models.BooleanField(default=True)

    countdown_mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.AUTOMATIC)
    countdown_title = models.CharField(max_length=200, blank=True, default="")
    countdown_target = models.DateTimeField(blank=True, null=True, help_text="Jakarta time (WIB)")

    objects = WebsiteContentQuerySet.as_manager()

    class Meta:
        verbose_name_plural = "website content"
        constraints = [models.CheckConstraint(check=models.Q(id=1), name="tickets_single_website_content")]

    def __str__(self):
        return "Website content"

    def clean(self):
        super().clean()
        if self.countdown_mode == self.Mode.CUSTOM and not self.countdown_target:
            raise ValidationError({"countdown_target": "Set a target for the custom countdown."})

    def save(self, *args, **kwargs):
        if self.pk != 1:
            raise ValidationError("Only website content record 1 is allowed.")
        self.full_clean()
        return super().save(*args, **kwargs)
