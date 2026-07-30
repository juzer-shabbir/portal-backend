from django.db import models


class TenantSettings(models.Model):
    """
    Singleton settings row for the CURRENT tenant schema — each tenant has
    exactly one of these, configuring limits/branding/support for its own
    portal. Lives in TENANT_APPS (not the public control plane), so every
    tenant's settings are completely independent of every other tenant's.
    """

    allowed_file_extensions = models.CharField(
        max_length=500,
        default=".pdf,.doc,.docx,.ppt,.pptx,.mp4,.mov,.jpg,.jpeg,.png",
        help_text="Comma-separated, e.g. '.pdf,.docx,.mp4'",
    )
    max_upload_size_mb = models.PositiveIntegerField(default=25)

    # Branding — a Tenant Admin can upload their own organization's logo,
    # shown in place of the default mark throughout their portal.
    logo_url = models.CharField(max_length=1000, blank=True)

    # Support contact — if set, users see a WhatsApp help button that
    # opens a chat with this number in a new tab/the WhatsApp app. Stored
    # in international format without symbols, e.g. "14155552671".
    whatsapp_number = models.CharField(max_length=20, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "tenant_settings"

    def __str__(self):
        return f"Settings (max {self.max_upload_size_mb}MB, {self.allowed_file_extensions})"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def extensions_list(self):
        return [e.strip().lower() for e in self.allowed_file_extensions.split(",") if e.strip()]
