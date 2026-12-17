import uuid
from django.db import models


class TaskReference(models.Model):
    """Internal creative examples attached to a single assigned task."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey('workspace.Task', on_delete=models.CASCADE, related_name='creative_references')
    added_by = models.ForeignKey('workspace.Member', null=True, on_delete=models.SET_NULL)
    label = models.CharField(max_length=180, blank=True)
    url = models.URLField(max_length=1800, blank=True)
    attachment = models.FileField(upload_to='task_references/%Y/%m/', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
