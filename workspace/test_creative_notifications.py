"""Creative task updates notify the right reviewers exactly once."""
import json
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from .models import Member, ClientAccount, Project, Task, Notification, ClientAssignment


@override_settings(SECURE_SSL_REDIRECT=False)
class CreativeTaskNotificationTests(TestCase):
    def setUp(self):
        User=get_user_model()
        def member(name,role):
            return Member.objects.create(user=User.objects.create_user(name,password='demo1234'),role=role)
        self.admin=member('creative_notify_admin','admin')
        self.owner=member('creative_notify_owner','manager')
        self.manager=member('creative_notify_manager','manager')
        self.assigner=member('creative_notify_assigner','employee')
        self.editor=member('creative_notify_editor','video_editor')
        self.designer=member('creative_notify_designer','graphic_designer')
        self.other=member('creative_notify_other','employee')
        self.customer=member('creative_notify_customer','client')
        self.client_account=ClientAccount.objects.create(name='Notify project client',code='notify-creative')
        self.project=Project.objects.create(
            client=self.client_account,title='Reels and posts',manager=self.manager,owner=self.owner)
        self.task=Task.objects.create(
            client=self.client_account,project=self.project,created_by=self.assigner,
            assigned_to=self.editor,title='Reel 8',client_visible=False,status='todo')
        self.client.force_login(self.editor.user)

    def recipients(self):
        return set(Notification.objects.filter(title__contains='Reel 8').values_list('recipient_id',flat=True))

    def test_status_update_notifies_admin_manager_owner_assigner_once(self):
        result=self.client.post('/api/workspace/',json.dumps({
            'action':'task_status','id':str(self.task.pk),'status':'in_progress'
        }),content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)
        expected={self.admin.pk,self.manager.pk,self.owner.pk,self.assigner.pk}
        self.assertEqual(self.recipients(),expected)
        self.assertEqual(Notification.objects.filter(title__contains='Reel 8').count(),len(expected))
        rows=Notification.objects.filter(title__contains='Reel 8')
        self.assertTrue(all('#tasks'==x.link for x in rows))
        before=Notification.objects.count()
        result=self.client.post('/api/workspace/',json.dumps({
            'action':'task_status','id':str(self.task.pk),'status':'in_progress'
        }),content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(Notification.objects.count(),before)

    def test_comment_update_and_checklist_notify_leadership(self):
        result=self.client.post(f'/api/task-detail/{self.task.pk}/',
            json.dumps({'action':'add_comment','body':'First rough cut is ready','isInternal':True}),
            content_type='application/json')
        self.assertEqual(result.status_code,201,result.content)
        expected={self.admin.pk,self.manager.pk,self.owner.pk,self.assigner.pk}
        self.assertEqual(self.recipients(),expected)
        self.assertEqual(Notification.objects.count(),4)
        result=self.client.post(f'/api/task-detail/{self.task.pk}/',
            json.dumps({'action':'add_check','title':'Add captions'}),
            content_type='application/json')
        self.assertEqual(result.status_code,201,result.content)
        self.assertEqual(Notification.objects.count(),8)

    def test_deduplicates_manager_who_also_created_task(self):
        self.task.created_by=self.manager
        self.task.save(update_fields=['created_by'])
        result=self.client.post('/api/workspace/',json.dumps({
            'action':'task_status','id':str(self.task.pk),'status':'review'
        }),content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(self.recipients(),{self.admin.pk,self.manager.pk,self.owner.pk})
        self.assertEqual(Notification.objects.count(),3)

    def test_nonassigned_creative_cannot_trigger_notifications(self):
        self.client.force_login(self.designer.user)
        result=self.client.post('/api/workspace/',json.dumps({
            'action':'task_status','id':str(self.task.pk),'status':'completed'
        }),content_type='application/json')
        self.assertEqual(result.status_code,403,result.content)
        self.assertFalse(Notification.objects.exists())
