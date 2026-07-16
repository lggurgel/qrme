import uuid

from django.db import models


class Job(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        PROCESSING = "processing"
        DONE = "done"
        ERROR = "error"

    class FileType(models.TextChoices):
        PDF = "pdf"
        IMAGE = "image"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    # Machine-readable key from jobs.errors.MESSAGES; lets clients localize.
    error_code = models.CharField(max_length=40, null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    original_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=5, choices=FileType.choices)
    page_count = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    # The raw upload, held only between enqueue and decode: the worker clears
    # it the moment processing finishes (success or failure). Stored in the DB
    # so web and worker need no shared filesystem (required for Railway).
    upload_data = models.BinaryField(null=True, blank=True, editable=False)

    def __str__(self):
        return f"{self.id} ({self.status})"


class QRResult(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="results")
    page_number = models.IntegerField()
    payload = models.TextField()
    # Payload classification from jobs.inspect: kind + typed fields for display.
    kind = models.CharField(max_length=10, default="text")
    fields = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number", "created_at"]


class DailyStat(models.Model):
    date = models.DateField(primary_key=True)
    files_processed = models.IntegerField(default=0)
    qr_codes_found = models.IntegerField(default=0)
    files_failed = models.IntegerField(default=0)
