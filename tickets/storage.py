from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


@deconstructible
class OrderDocumentStorage(FileSystemStorage):
    @property
    def location(self):
        return settings.ORDER_DOCUMENT_ROOT

    def url(self, name):
        return reverse("order_document", kwargs={"name": name})
