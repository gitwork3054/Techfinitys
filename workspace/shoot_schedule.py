"""Assignment-scoped shoot scheduling, editor conflict checks and notifications."""
import json
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_http_methods

from .models import ShootBooking, Task, CalendarEvent, Member, Notification, ClientAssignment
from .views import _context, _log
from .creative_studio import manager, scoped_project


def _when(value):
    stamp = parse_datetime(str(value or ''))
    if stamp is None:
        raise ValueError('Enter a valid shoot date and time')
    if timezone.is_naive(stamp):
        stamp = timezone.make_aware(stamp,timezone.get_current_timezone())
    return stamp


def _short(value, limit, required=False):
    value = str(value or '').strip()
    if len(value)>limit or (required and not value):
        raise ValueError(f'Enter a value of 1–{limit} characters')
    return value


def _details(booking):
    e=booking.event
    return {
        'id':str(booking.pk),'taskId':str(booking.task_id),'eventId':str(booking.event_id),
        'projectId':str(booking.project_id),'projectName':booking.project.title,
        'clientName':booking.project.client.name,'editorId':booking.editor_id,
        'editorName':booking.editor.user.get_full_name() or booking.editor.user.username,
        'title':e.title,'startAt':e.start_at.isoformat(),
        'endAt':e.end_at.isoformat() if e.end_at else '',
        'location':booking.location,'contact':booking.contact,
        'requirements':booking.requirements,'status':booking.status,
    }


def _notify(booking, actor, action):
    task=booking.task
    ids={booking.editor_id,task.created_by_id}
    if booking.project.manager_id:ids.add(booking.project.manager_id)
    if booking.project.owner_id:ids.add(booking.project.owner_id)
    ids.discard(actor.pk)
    for recipient in Member.objects.filter(pk__in=ids,is_active=True,user__is_active=True).exclude(role='client'):
        Notification.objects.create(
            recipient=recipient,client=booking.project.client,
            title=f'Shoot {action}: {booking.event.title}'[:220],
            body=(f'{booking.event.start_at.astimezone(timezone.get_current_timezone()).strftime("%d %b %Y, %I:%M %p")} · {booking.location}')[:250],
            link='#calendar',
        )


def _conflict(editor, start, end, exclude=None):
    bookings=ShootBooking.objects.filter(
        editor=editor,status='scheduled',
        event__start_at__lt=end,event__end_at__gt=start,
    )
    if exclude:bookings=bookings.exclude(pk=exclude)
    return bookings.exists()


@require_http_methods(['GET','POST'])
def shoot_schedule(request):
    try:
        member=_context(request)
        if request.method=='GET':
            if member.role=='video_editor':
                qs=ShootBooking.objects.filter(editor=member)
            elif manager(member):
                qs=ShootBooking.objects.all()
                if member.role=='employee':
                    qs=qs.filter(project__client__assignments__employee=member,
                                 project__client__assignments__active=True)
            else:
                raise PermissionError('Only video editors and social media managers can view shoots')
            qs=qs.select_related('event','project__client','editor__user','task').distinct()
            return JsonResponse({'shoots':[_details(s) for s in qs[:150]]})
        if not manager(member):
            raise PermissionError('Only social media managers can schedule shoots')
        payload=json.loads(request.body or '{}')
        if not isinstance(payload,dict):
            raise ValueError('Invalid request')
        action=payload.get('action','schedule')
        with transaction.atomic():
            if action in ('reschedule','cancel'):
                try:
                    booking=ShootBooking.objects.select_for_update().select_related('event','project__client','task','editor').get(pk=payload.get('id'))
                except (ShootBooking.DoesNotExist,ValueError,TypeError):
                    raise ValueError('Shoot not found')
                scoped_project(member,booking.project_id)
                if action=='cancel':
                    if booking.status!='cancelled':
                        booking.status='cancelled'
                        booking.updated_by=member
                        booking.save(update_fields=['status','updated_by','updated_at'])
                        booking.task.status='on_hold'
                        booking.task.start_at=None
                        booking.task.due_at=None
                        booking.task.save(update_fields=['status','start_at','due_at','updated_at'])
                        _log(member,'Cancelled shoot',booking.task,booking.project.client,booking.event.title)
                        _notify(booking,member,'cancelled')
                    return JsonResponse({'ok':True,'shoot':_details(booking)})
                project=booking.project
            elif action=='schedule':
                booking=None
                project=scoped_project(member,payload.get('projectId'))
            else:
                raise ValueError('Unknown shoot action')
            editor=Member.objects.filter(pk=payload.get('editorId'),role='video_editor',
                                         is_active=True,user__is_active=True).first()
            if editor is None:
                raise ValueError('Select an active Video Editor')
            title=_short(payload.get('title'),220,True)
            location=_short(payload.get('location'),350,True)
            requirements=_short(payload.get('requirements'),4000)
            contact=_short(payload.get('contact'),180)
            start=_when(payload.get('startAt'))
            end=_when(payload.get('endAt'))
            if end<=start or end-start>timedelta(hours=24):
                raise ValueError('Shoot end time must be after start and within 24 hours')
            if start < timezone.now()-timedelta(minutes=5):
                raise ValueError('Choose a future shoot date')
            if _conflict(editor,start,end,booking.pk if booking else None):
                raise ValueError('This editor already has a shoot during the selected time')
            note='Shoot location: '+location
            if contact:note+='\nOn-site contact: '+contact
            if requirements:note+='\nBrief: '+requirements
            if booking is None:
                task=Task.objects.create(
                    client=project.client,project=project,title='Shoot · '+title[:210],
                    description=note,created_by=member,assigned_to=editor,
                    start_at=start,due_at=end,priority='normal',
                    status='todo',client_visible=False,tags=['shoot','reel'],
                )
                event=CalendarEvent.objects.create(
                    client=project.client,title='Shoot · '+title[:210],event_type='shoot',
                    description=note,start_at=start,end_at=end,
                    owner=editor,created_by=member,
                )
                event.attendees.add(editor)
                booking=ShootBooking.objects.create(task=task,event=event,project=project,
                    editor=editor,location=location,contact=contact,
                    requirements=requirements,updated_by=member)
                action_label='scheduled'
            else:
                previous_editor_id=booking.editor_id
                previously_cancelled=booking.status=='cancelled'
                event=booking.event
                event.title='Shoot · '+title[:210]
                event.start_at=start;event.end_at=end;event.description=note;event.owner=editor
                event.save(update_fields=['title','start_at','end_at','description','owner'])
                event.attendees.set([editor])
                task=booking.task
                task.title=event.title;task.description=note;task.assigned_to=editor
                task.start_at=start;task.due_at=end
                if previously_cancelled:
                    task.status='todo'
                task.save(update_fields=['title','description','assigned_to','start_at','due_at','status','updated_at'] if previously_cancelled
                          else ['title','description','assigned_to','start_at','due_at','updated_at'])
                booking.editor=editor;booking.location=location;booking.contact=contact
                booking.requirements=requirements;booking.status='scheduled';booking.updated_by=member
                booking.save()
                action_label='rescheduled'
                if previous_editor_id!=editor.pk and previous_editor_id!=member.pk:
                    former=Member.objects.filter(pk=previous_editor_id,is_active=True,user__is_active=True).first()
                    if former:
                        Notification.objects.create(recipient=former,client=project.client,
                            title=f'Shoot reassigned: {event.title}'[:220],
                            body='This shoot has been assigned to a different editor.',
                            link='#calendar')
            _log(member,'Shoot '+action_label,booking.task,project.client,event.title)
            _notify(booking,member,action_label)
            return JsonResponse({'ok':True,'shoot':_details(booking)},status=201 if action=='schedule' else 200)
    except PermissionError as e:
        return JsonResponse({'error':str(e)},status=403)
    except (ValueError,TypeError) as e:
        return JsonResponse({'error':str(e)},status=400)
