"""Dedicated drag-and-drop mutations with server-side assignment, tenant and scheduling checks."""
import json
from datetime import datetime, timedelta
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .models import Task, CalendarEvent, Notification, ClientAssignment
from .views import _context, _log
from .creative_studio import manager as can_manage_creative, scoped_project
from .shoot_schedule import _conflict


def can_move_task(member, task):
    if member.role in ('admin', 'manager'):
        return True
    if member.role in ('video_editor', 'graphic_designer'):
        return False  # Owners can update progress, but not change approved deadlines.
    if member.role == 'employee':
        if task.created_by_id == member.pk and can_manage_creative(member):
            return ClientAssignment.objects.filter(
                employee=member, client=task.client, active=True).exists()
        return task.assigned_to_id == member.pk and ClientAssignment.objects.filter(
            employee=member, client=task.client, active=True).exists()
    return False


@require_POST
def drag_drop(request):
    try:
        member = _context(request)
        if member.role == 'client':
            raise PermissionError('Clients cannot reschedule internal work')
        data = json.loads(request.body or '{}')
        if not isinstance(data, dict):
            raise ValueError('Invalid request')
        action = data.get('action')
        day = parse_date(data.get('date', ''))
        if day is None:
            raise ValueError('Drop onto a valid calendar date')
        if day < timezone.localdate() - timedelta(days=365) or day > timezone.localdate() + timedelta(days=730):
            raise ValueError('Date is outside the supported planning range')
        with transaction.atomic():
            if action == 'task_date':
                try:
                    task = Task.objects.select_for_update().select_related('client', 'project').get(pk=data.get('id'))
                except (Task.DoesNotExist, ValueError, TypeError):
                    raise ValueError('Task not found')
                if not can_move_task(member, task):
                    raise PermissionError('You cannot reschedule this task')
                if hasattr(task, 'shoot_booking'):
                    raise ValueError('Move this shoot using its calendar booking instead')
                old = task.due_at
                if old:
                    in_zone = timezone.localtime(old)
                    new_due = timezone.make_aware(datetime.combine(day, in_zone.time().replace(tzinfo=None)))
                else:
                    new_due = timezone.make_aware(datetime.combine(day, datetime.min.time().replace(hour=17)))
                if task.start_at and new_due < task.start_at:
                    raise ValueError('Due date cannot be before the task start date')
                if old and timezone.localtime(old) == new_due:
                    return JsonResponse({'ok': True, 'unchanged': True})
                task.due_at = new_due
                task.save(update_fields=['due_at', 'updated_at'])
                _log(member, 'Rescheduled task deadline', task, task.client, f'{task.title} → {day.isoformat()}')
                if task.assigned_to_id and task.assigned_to_id != member.pk:
                    Notification.objects.create(
                        recipient=task.assigned_to, client=task.client,
                        title=f'Task deadline changed: {task.title}'[:220],
                        body=f'New due date: {day.strftime("%d %b %Y")}', link='#calendar')
                return JsonResponse({'ok': True, 'date': day.isoformat()})
            if action == 'event_date':
                try:
                    event = CalendarEvent.objects.select_for_update().select_related('client', 'owner').get(pk=data.get('id'))
                except (CalendarEvent.DoesNotExist, ValueError, TypeError):
                    raise ValueError('Calendar event not found')
                if member.role not in ('admin', 'manager'):
                    if not (member.role == 'employee' and event.created_by_id == member.pk and event.client_id and
                            ClientAssignment.objects.filter(employee=member, client_id=event.client_id, active=True).exists()):
                        raise PermissionError('Only an authorised event organiser can move this event')
                old_start = timezone.localtime(event.start_at)
                new_start = timezone.make_aware(datetime.combine(day, old_start.time().replace(tzinfo=None)))
                if new_start < timezone.now() - timedelta(minutes=5):
                    raise ValueError('Cannot move an event into the past')
                if day == old_start.date():
                    return JsonResponse({'ok': True, 'unchanged': True})
                duration = (event.end_at - event.start_at) if event.end_at else None
                new_end = new_start + duration if duration else None
                booking = getattr(event, 'shoot_booking', None)
                if booking:
                    if booking.status != 'scheduled':
                        raise ValueError('Cancelled shoots cannot be dragged')
                    if not new_end:
                        raise ValueError('Shoot end time is missing')
                    if _conflict(booking.editor, new_start, new_end, booking.pk):
                        raise ValueError('The editor already has a shoot at that time')
                    booking.task.start_at = new_start
                    booking.task.due_at = new_end
                    booking.task.save(update_fields=['start_at', 'due_at', 'updated_at'])
                event.start_at = new_start
                event.end_at = new_end
                event.save(update_fields=['start_at', 'end_at'])
                _log(member, 'Rescheduled calendar event', event, event.client, f'{event.title} → {day.isoformat()}')
                ids = set(event.attendees.values_list('pk', flat=True))
                if event.owner_id:
                    ids.add(event.owner_id)
                ids.discard(member.pk)
                for recipient in event.attendees.model.objects.filter(pk__in=ids, is_active=True, user__is_active=True).exclude(role='client'):
                    Notification.objects.create(
                        recipient=recipient, client=event.client,
                        title=f'Event moved: {event.title}'[:220],
                        body=f'New date: {day.strftime("%d %b %Y")}', link='#calendar')
                return JsonResponse({'ok': True, 'date': day.isoformat()})
            raise ValueError('Unsupported drag action')
    except PermissionError as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
