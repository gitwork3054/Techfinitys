"""Drag/drop schedule mutations must preserve tenant security and linked shoot times."""
import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import (
    Member, ClientAccount, Project, ClientAssignment, Task,
    CalendarEvent, ShootBooking, Notification,
)


@override_settings(SECURE_SSL_REDIRECT=False)
class DragDropTests(TestCase):
    def setUp(self):
        User=get_user_model()
        def staff(name,role,job=''):
            return Member.objects.create(
                user=User.objects.create_user(name,password='testing123'),role=role,job_title=job)
        self.admin=staff('drag_admin','admin')
        self.social=staff('drag_social','employee','Social Media Manager')
        self.editor=staff('drag_editor','video_editor')
        self.outsider=staff('drag_other','employee')
        self.client_member=staff('drag_client_member','client')
        self.client_account=ClientAccount.objects.create(name='Drag Client',code='drag-client')
        self.client_member.client_account=self.client_account
        self.client_member.save(update_fields=['client_account'])
        ClientAssignment.objects.create(client=self.client_account,employee=self.social,active=True)
        self.project=Project.objects.create(client=self.client_account,title='Creative tasks')
        self.start=(timezone.now()+timedelta(days=7)).replace(hour=10,minute=0,second=0,microsecond=0)
        self.end=self.start+timedelta(hours=2)
        self.task=Task.objects.create(client=self.client_account,project=self.project,
            created_by=self.social,assigned_to=self.editor,title='Edit Reel',due_at=self.end,
            client_visible=False)
        self.event=CalendarEvent.objects.create(client=self.client_account,title='Shoot',
            event_type='shoot',owner=self.editor,created_by=self.social,
            start_at=self.start,end_at=self.end)
        self.event.attendees.add(self.editor)
        self.shoot_task=Task.objects.create(client=self.client_account,project=self.project,
            created_by=self.social,assigned_to=self.editor,title='Shoot',start_at=self.start,
            due_at=self.end,client_visible=False,tags=['shoot'])
        self.booking=ShootBooking.objects.create(
            task=self.shoot_task,event=self.event,editor=self.editor,project=self.project,
            location='Studio',updated_by=self.social)
        self.client.force_login(self.admin.user)

    def drag(self,action,pk,day):
        return self.client.post('/api/drag-drop/',json.dumps({
            'action':action,'id':str(pk),'date':day.isoformat(),
        }),content_type='application/json')

    def test_admin_moves_task_deadline_without_touching_status(self):
        new=(self.end+timedelta(days=2)).date()
        result=self.drag('task_date',self.task.pk,new)
        self.assertEqual(result.status_code,200,result.content)
        self.task.refresh_from_db()
        self.assertEqual(timezone.localtime(self.task.due_at).date(),new)
        self.assertEqual(self.task.status,'todo')
        self.assertTrue(Notification.objects.filter(recipient=self.editor,title__contains='deadline changed').exists())

    def test_creative_and_unrelated_employee_cannot_change_dates(self):
        day=(self.end+timedelta(days=2)).date()
        self.client.force_login(self.editor.user)
        self.assertEqual(self.drag('task_date',self.task.pk,day).status_code,403)
        self.client.force_login(self.outsider.user)
        self.assertEqual(self.drag('task_date',self.task.pk,day).status_code,403)
        self.client.force_login(self.client_member.user)
        self.assertEqual(self.drag('task_date',self.task.pk,day).status_code,403)

    def test_shoot_drag_updates_event_and_linked_task_together(self):
        new=(self.start+timedelta(days=4)).date()
        response=self.drag('event_date',self.event.pk,new)
        self.assertEqual(response.status_code,200,response.content)
        self.event.refresh_from_db()
        self.shoot_task.refresh_from_db()
        self.assertEqual(timezone.localtime(self.event.start_at).date(),new)
        self.assertEqual(self.shoot_task.start_at,self.event.start_at)
        self.assertEqual(self.shoot_task.due_at,self.event.end_at)
        self.assertTrue(Notification.objects.filter(recipient=self.editor,title__contains='Event moved').exists())
        reject=self.drag('task_date',self.shoot_task.pk,new)
        self.assertEqual(reject.status_code,400,reject.content)

    def test_invalid_date_and_other_client_event_denied(self):
        self.assertEqual(self.drag('task_date',self.task.pk,(timezone.now()-timedelta(days=600)).date()).status_code,400)
        self.client.force_login(self.outsider.user)
        self.assertEqual(self.drag('event_date',self.event.pk,(self.start+timedelta(days=3)).date()).status_code,403)
