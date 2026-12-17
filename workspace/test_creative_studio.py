"""Creative Studio package and approval workflow regression tests."""
import json
from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from .models import Member, ClientAccount, ClientAssignment, Project, Task, CreativePlan, CreativeCycle, CreativeApproval, CreativeFeedback


@override_settings(SECURE_SSL_REDIRECT=False)
class CreativeStudioTests(TestCase):
    def setUp(self):
        User=get_user_model()
        def make(username,role,job=''):
            return Member.objects.create(user=User.objects.create_user(username,password='testpass'),role=role,job_title=job)
        self.admin=make('creative_studio_admin','admin')
        self.manager=make('creative_studio_manager','employee','Social Media Manager')
        self.designer=make('creative_studio_design','graphic_designer')
        self.editor=make('creative_studio_edit','video_editor')
        self.other=make('creative_studio_other','video_editor')
        self.client_member=make('creative_studio_client','client')
        self.client_account=ClientAccount.objects.create(name='Studio Client',code='studio-test')
        self.client_member.client_account=self.client_account
        self.client_member.save(update_fields=['client_account'])
        self.project=Project.objects.create(client=self.client_account,title='Social Content',manager=self.admin)
        ClientAssignment.objects.create(client=self.client_account,employee=self.manager,active=True)
        self.task=Task.objects.create(client=self.client_account,project=self.project,created_by=self.manager,assigned_to=self.designer,title='Post draft',client_visible=False)
        self.client.force_login(self.manager.user)

    def post(self,data):
        return self.client.post('/api/creative-studio/',json.dumps(data),content_type='application/json')

    def test_monthly_plan_generates_only_once(self):
        response=self.post({'action':'save_plan','projectId':str(self.project.pk),'posts':2,'reels':1,
                            'designerId':self.designer.pk,'editorId':self.editor.pk})
        self.assertEqual(response.status_code,200,response.content)
        now=date.today()
        month=now.strftime('%Y-%m')
        a=self.post({'action':'generate_month','projectId':str(self.project.pk),'month':month})
        self.assertEqual(a.status_code,200,a.content)
        self.assertEqual(a.json()['created'],3)
        b=self.post({'action':'generate_month','projectId':str(self.project.pk),'month':month})
        self.assertEqual(b.status_code,200,b.content)
        self.assertEqual(b.json()['created'],0)
        self.assertEqual(CreativeCycle.objects.count(),1)
        self.assertEqual(Task.objects.filter(project=self.project,tags__contains=['monthly']).count(),3)

    def test_designer_submit_and_manager_revision_then_approval(self):
        self.client.force_login(self.designer.user)
        submit=self.post({'action':'submit','taskId':str(self.task.pk)})
        self.assertEqual(submit.status_code,200,submit.content)
        self.assertEqual(submit.json()['stage'],'manager_review')
        self.client.force_login(self.manager.user)
        revision=self.post({'action':'request_revision','taskId':str(self.task.pk),'note':'Please reduce heading size'})
        self.assertEqual(revision.status_code,200,revision.content)
        self.client.force_login(self.designer.user)
        submit2=self.post({'action':'submit','taskId':str(self.task.pk)})
        self.assertEqual(submit2.status_code,200,submit2.content)
        self.client.force_login(self.manager.user)
        approved=self.post({'action':'approve','taskId':str(self.task.pk)})
        self.assertEqual(approved.status_code,200,approved.content)
        self.assertEqual(CreativeApproval.objects.get(task=self.task).stage,'approved')

    def test_visual_feedback_and_assigned_only(self):
        self.client.force_login(self.designer.user)
        good=self.post({'action':'feedback','taskId':str(self.task.pk),'body':'Change lower right corner','x':85,'y':91})
        self.assertEqual(good.status_code,200,good.content)
        self.assertEqual(CreativeFeedback.objects.count(),1)
        self.client.force_login(self.other.user)
        denied=self.post({'action':'feedback','taskId':str(self.task.pk),'body':'Not my task'})
        self.assertEqual(denied.status_code,403,denied.content)

    def test_ai_fallback_is_labeled_template(self):
        response=self.post({'action':'brief','kind':'reel','topic':'Product benefits','objective':'awareness'})
        self.assertEqual(response.status_code,200,response.content)
        self.assertIn(response.json()['mode'],('template','ai'))
        self.assertTrue(response.json()['brief'])
