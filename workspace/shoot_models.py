"""Scheduled video shoots are linked to both an editor task and a calendar event."""
import uuid
from django.db import models


class ShootBooking(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.OneToOneField('workspace.Task', on_delete=models.CASCADE, related_name='shoot_booking')
    event = models.OneToOneField('workspace.CalendarEvent', on_delete=models.CASCADE, related_name='shoot_booking')
    project = models.ForeignKey('workspace.Project', on_delete=models.CASCADE, related_name='shoot_bookings')
    editor = models.ForeignKey('workspace.Member', on_delete=models.PROTECT, related_name='shoot_bookings')
    location = models.CharField(max_length=350)
    contact = models.CharField(max_length=180, blank=True)
    requirements = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='scheduled', choices=[
        ('scheduled', 'Scheduled'), ('cancelled', 'Cancelled'),
    ])
    updated_by = models.ForeignKey('workspace.Member', null=True, on_delete=models.SET_NULL)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-event__start_at']
