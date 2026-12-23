"""Shoot scheduling and editor-only visibility regression tests."""
import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import Member, ClientAccount, ClientAssignment, Project, ShootBooking, Task, CalendarEvent, Notification


@override_settings(SECURE_SSL_REDIRECT=False)
class ShootScheduleTests(TestCase):
    def setUp(self):
        User=get_user_model()
        def make(name,role,job=''):
            return Member.objects.create(user=User.objects.create_user(name,password='demo1234'),role=role,job_title=job)
        self.manager=make('shoot_manager','employee','Social Media Manager')
        self.editor=make('shoot_editor','video_editor')
        self.other=make('shoot_editor_other','video_editor')
        self.designer=make('shoot_designer','graphic_designer')
        self.client_user=make('shoot_client_user','client')
        self.client_account=ClientAccount.objects.create(name='Shoot Client',code='shoot-client')
        self.client_user.client_account=self.client_account
        self.client_user.save(update_fields=['client_account'])
        self.project=Project.objects.create(client=self.client_account,title='Video Campaign')
        ClientAssignment.objects.create(client=self.client_account,employee=self.manager,active=True)
        self.start=(timezone.now()+timedelta(days=3)).replace(second=0,microsecond=0)
        self.end=self.start+timedelta(hours=2)
        self.client.force_login(self.manager.user)

    def request(self,payload):
        return self.client.post('/api/shoot-schedule/',json.dumps(payload),content_type='application/json')

    def payload(self,**changes):
        d={'action':'schedule','projectId':str(self.project.pk),'editorId':self.editor.pk,
           'title':'Store launch shoot','location':'Client studio, Vadodara',
           'contact':'Production coordinator','requirements':'Capture b-roll and product closeups',
           'startAt':self.start.isoformat(),'endAt':self.end.isoformat()}
        d.update(changes)
        return d

    def test_schedule_creates_task_calendar_and_notification(self):
        response=self.request(self.payload())
        self.assertEqual(response.status_code,201,response.content)
        booking=ShootBooking.objects.get(pk=response.json()['shoot']['id'])
        self.assertEqual(booking.editor_id,self.editor.pk)
        self.assertEqual(booking.task.assigned_to_id,self.editor.pk)
        self.assertEqual(booking.event.owner_id,self.editor.pk)
        self.assertEqual(booking.event.event_type,'shoot')
        self.assertFalse(booking.task.client_visible)
        self.assertTrue(Notification.objects.filter(recipient=self.editor,title__contains='Shoot scheduled').exists())
        self.client.force_login(self.editor.user)
        mine=self.client.get('/api/shoot-schedule/')
        self.assertEqual(mine.status_code,200,mine.content)
        self.assertEqual(len(mine.json()['shoots']),1)
        home=self.client.get('/api/workspace/')
        self.assertEqual(home.status_code,200,home.content)
        self.assertEqual(len(home.json()['tasks']),1)
        self.assertEqual(len(home.json()['events']),1)
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get('/api/shoot-schedule/').json()['shoots'],[])
        self.assertEqual(self.client.get('/api/workspace/').json()['events'],[])
        self.client.force_login(self.client_user.user)
        self.assertEqual(self.client.get('/api/workspace/').json()['events'],[])
        self.assertEqual(self.client.get('/api/shoot-schedule/').status_code,403)

    def test_editor_time_conflict_prevents_double_booking(self):
        a=self.request(self.payload())
        self.assertEqual(a.status_code,201,a.content)
        clash=self.request(self.payload(title='Conflicting shoot'))
        self.assertEqual(clash.status_code,400,clash.content)
        self.assertEqual(ShootBooking.objects.count(),1)
        self.assertEqual(Task.objects.count(),1)
        self.assertEqual(CalendarEvent.objects.count(),1)

    def test_reschedule_and_cancel_preserve_linked_records(self):
        original=self.request(self.payload())
        self.assertEqual(original.status_code,201,original.content)
        identifier=original.json()['shoot']['id']
        updated_start=self.start+timedelta(days=2)
        updated_end=updated_start+timedelta(hours=3)
        new=self.request(self.payload(action='reschedule',id=identifier,
            title='New planned shoot',startAt=updated_start.isoformat(),endAt=updated_end.isoformat()))
        self.assertEqual(new.status_code,200,new.content)
        self.assertEqual(ShootBooking.objects.count(),1)
        self.assertEqual(Task.objects.count(),1)
        self.assertEqual(CalendarEvent.objects.count(),1)
        booking=ShootBooking.objects.get(pk=identifier)
        self.assertEqual(booking.event.start_at,updated_start)
        self.assertEqual(booking.task.due_at,updated_end)
        cancelled=self.request({'action':'cancel','id':identifier})
        self.assertEqual(cancelled.status_code,200,cancelled.content)
        booking.refresh_from_db()
        self.assertEqual(booking.status,'cancelled')
        self.client.force_login(self.editor.user)
        self.assertEqual(self.client.get('/api/workspace/').json()['events'],[])
        self.assertEqual(Task.objects.count(),1)

    def test_nonmanager_cannot_schedule(self):
        self.client.force_login(self.editor.user)
        self.assertEqual(self.request(self.payload()).status_code,403)
        self.client.force_login(self.designer.user)
        self.assertEqual(self.client.get('/api/shoot-schedule/').status_code,403)
        self.assertEqual(self.request(self.payload()).status_code,403)
