"""One notification per relevant reviewer when a creative employee updates an assigned task."""
from django.db import transaction
from .models import Member, Notification

CREATIVE_ROLES = ('video_editor', 'graphic_designer')


def notify_creative_task_update(task, actor, action, detail=''):
    if actor.role not in CREATIVE_ROLES:
        return 0
    # A manager/creator only receives updates on the relevant task; admins
    # receive all creative work updates. No client accounts are notified.
    ids = set(Member.objects.filter(
        role='admin', is_active=True, user__is_active=True
    ).values_list('pk', flat=True))
    if task.created_by_id:
        ids.add(task.created_by_id)
    if task.project_id:
        project = task.project
        ids.update(x for x in (project.manager_id, project.owner_id) if x)
    ids.discard(actor.pk)
    receivers = Member.objects.filter(
        pk__in=ids, is_active=True, user__is_active=True
    ).exclude(role='client')
    author = actor.user.get_full_name() or actor.user.username
    project_name = task.project.title if task.project else task.client.name
    event_title = f'{author} {action}: {task.title}'[:220]
    info = f'{project_name} · {detail or action}'[:260]
    link = f'#tasks'  # Always available for managers and admins.
    for member in receivers:
        # .create() fires the existing post_save push delivery signal, unlike bulk_create.
        Notification.objects.create(
            recipient=member, client=task.client,
            title=event_title, body=info, link=link,
        )
    return receivers.count()
