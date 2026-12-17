"""Creative role permissions, manager hand-off and task reference security."""
import io
import json
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import ClientAccount, ClientAssignment, Member, Project, Task, TaskReference


@override_settings(SECURE_SSL_REDIRECT=False)
class CreativeWorkflowTests(TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage=override_settings(MEDIA_ROOT=self.tmp.name)
        self.storage.enable()
        self.addCleanup(self.storage.disable)
        User=get_user_model()
        def make(name, role, job=''):
            return Member.objects.create(user=User.objects.create_user(name,password='demo1234'),role=role,job_title=job)
        self.manager=make('creative_manager','employee','Social Media Manager')
        self.editor=make('creative_editor','video_editor')
        self.designer=make('creative_designer','graphic_designer')
        self.other=make('creative_other','video_editor')
        self.customer=make('creative_customer','client')
        self.client_account=ClientAccount.objects.create(name='Creative Client',code='creative-client')
        self.project=Project.objects.create(client=self.client_account,title='Social campaign')
        ClientAssignment.objects.create(client=self.client_account,employee=self.manager,active=True)
        self.client.force_login(self.manager.user)

    def assign(self,role='reel',recipient=None):
        return self.client.post('/api/workspace/',json.dumps({
            'action':'assign_creative_task','projectId':str(self.project.pk),
            'kind':role,'assignedTo':(recipient or self.editor).pk,
            'title':'Reel draft','description':'Use warm lighting', 'priority':'normal'
        }),content_type='application/json')

    def test_social_manager_assigns_reel_and_editor_sees_only_own_task(self):
        response=self.assign()
        self.assertEqual(response.status_code,201,response.content)
        task=Task.objects.get(pk=response.json()['id'])
        self.assertEqual(task.assigned_to_id,self.editor.pk)
        self.assertFalse(task.client_visible)
        self.client.force_login(self.editor.user)
        own=self.client.get('/api/workspace/')
        self.assertEqual(own.status_code,200,own.content)
        self.assertEqual([t['id'] for t in own.json()['tasks']],[str(task.pk)])
        self.client.force_login(self.other.user)
        other=self.client.get('/api/workspace/')
        self.assertEqual(other.status_code,200,other.content)
        self.assertEqual(other.json()['tasks'],[])
        denied=self.client.post('/api/workspace/',json.dumps({
            'action':'task_status','id':str(task.pk),'status':'completed'
        }),content_type='application/json')
        self.assertEqual(denied.status_code,403,denied.content)

    def test_role_mismatch_and_nonmanager_rejected(self):
        r=self.assign('reel',self.designer)
        self.assertEqual(r.status_code,400,r.content)
        self.client.force_login(self.other.user)
        r=self.assign()
        self.assertEqual(r.status_code,403,r.content)

    def test_reference_link_and_uploaded_image_are_assignment_protected(self):
        response=self.assign()
        self.assertEqual(response.status_code,201,response.content)
        tid=response.json()['id']
        reference=self.client.post(f'/api/task-references/{tid}/',{
            'url':'https://www.instagram.com/reel/example/','label':'Reference reel'
        })
        self.assertEqual(reference.status_code,201,reference.content)
        pic=io.BytesIO()
        Image.new('RGB',(12,12),(20,150,185)).save(pic,format='PNG')
        upload=self.client.post(f'/api/task-references/{tid}/',{
            'file':SimpleUploadedFile('sample.png',pic.getvalue(),content_type='image/png'),
            'label':'Visual style'
        })
        self.assertEqual(upload.status_code,201,upload.content)
        file_url=upload.json()['reference']['downloadUrl']
        self.client.force_login(self.editor.user)
        self.assertEqual(self.client.get(f'/api/task-references/{tid}/').status_code,200)
        self.assertEqual(self.client.get(file_url).status_code,200)
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(f'/api/task-references/{tid}/').status_code,403)
        self.assertEqual(self.client.get(file_url).status_code,403)
        self.client.force_login(self.customer.user)
        self.assertEqual(self.client.get(file_url).status_code,403)

    def test_editor_attendance_and_leave_are_personal_and_writable(self):
        from .models import Attendance, LeaveRequest
        self.client.force_login(self.editor.user)
        clock=self.client.post('/api/operations/',json.dumps({
            'action':'clock_in','mode':'remote'
        }),content_type='application/json')
        self.assertEqual(clock.status_code,200,clock.content)
        begin=self.client.post('/api/operations/',json.dumps({'action':'start_break'}),content_type='application/json')
        self.assertEqual(begin.status_code,200,begin.content)
        resume=self.client.post('/api/operations/',json.dumps({'action':'end_break'}),content_type='application/json')
        self.assertEqual(resume.status_code,200,resume.content)
        finish=self.client.post('/api/operations/',json.dumps({'action':'clock_out'}),content_type='application/json')
        self.assertEqual(finish.status_code,200,finish.content)
        self.assertEqual(Attendance.objects.filter(employee=self.editor).count(),1)
        leave=self.client.post('/api/operations/',json.dumps({
            'action':'request_leave','type':'casual','startDate':'2027-03-01',
            'endDate':'2027-03-02','reason':'Personal leave'
        }),content_type='application/json')
        self.assertEqual(leave.status_code,200,leave.content)
        self.assertEqual(LeaveRequest.objects.filter(employee=self.editor).count(),1)
        my_data=self.client.get('/api/operations/')
        self.assertEqual(my_data.status_code,200,my_data.content)
        self.assertEqual(len(my_data.json()['attendance']),1)
        self.assertEqual(len(my_data.json()['leaves']),1)
        self.assertEqual(my_data.json()['salesLeads'],[])
        self.client.force_login(self.other.user)
        other_data=self.client.get('/api/operations/')
        self.assertEqual(other_data.status_code,200,other_data.content)
        self.assertEqual(other_data.json()['attendance'],[])
        self.assertEqual(other_data.json()['leaves'],[])
        denied=self.client.post('/api/operations/',json.dumps({
            'action':'review_leave','id':str(leave.json()['id']),'status':'approved'
        }),content_type='application/json')
        self.assertEqual(denied.status_code,403,denied.content)

    def test_designer_can_request_leave(self):
        self.client.force_login(self.designer.user)
        result=self.client.post('/api/operations/',json.dumps({
            'action':'request_leave','type':'annual',
            'startDate':'2027-04-01','endDate':'2027-04-01'
        }),content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)

    def test_creatives_cannot_read_other_ops_or_create_tasks(self):
        self.client.force_login(self.editor.user)
        operations=self.client.get('/api/operations/')
        self.assertEqual(operations.status_code,200,operations.content)
        self.assertEqual(operations.json()['salesLeads'],[])
        prohibited=self.client.post('/api/workspace/',json.dumps({
            'action':'save_task','clientId':str(self.client_account.pk),'title':'Other task'
        }),content_type='application/json')
        self.assertEqual(prohibited.status_code,403,prohibited.content)
