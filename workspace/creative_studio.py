"""Compact Creative Studio API; existing Tasks and Projects remain authoritative."""
import calendar
import json
import os
from datetime import date, datetime, timedelta
from django.db import transaction, IntegrityError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .models import (
    Member, Task, Project, ClientAssignment, Notification,
    CreativePlan, CreativeCycle, CreativeApproval, CreativeFeedback, TaskReference,
)
from .views import _context, _log
from .creative_notifications import notify_creative_task_update

CREATIVE=('video_editor','graphic_designer')
def manager(member):
    return member.role in ('admin','manager') or (member.role=='employee' and (
        'social media manager' in (member.job_title or '').lower()
        or 'assign_creative_tasks' in (member.permissions or [])
    ))

def scoped_project(member, value):
    try:
        project=Project.objects.select_related('client').get(pk=value)
    except (Project.DoesNotExist, ValueError, TypeError):
        raise ValueError('Project not found')
    if member.role not in ('admin','manager') and not ClientAssignment.objects.filter(
        employee=member,client=project.client,active=True).exists():
        raise PermissionError('Project not assigned to you')
    return project

def task_for(member, value):
    try:
        task=Task.objects.select_related('project','client','created_by__user').get(pk=value)
    except (Task.DoesNotExist,ValueError,TypeError):
        raise ValueError('Task not found')
    if member.role=='client':
        if task.client_id != member.client_account_id or not CreativeApproval.objects.filter(task=task,stage='client_review').exists():
            raise PermissionError('Client review is not available')
    elif member.role in CREATIVE:
        if task.assigned_to_id != member.pk and not task.assignees.filter(pk=member.pk).exists():
            raise PermissionError('Only your assigned tasks are accessible')
    elif member.role=='employee':
        if not (task.created_by_id==member.pk or task.assigned_to_id==member.pk or task.assignees.filter(pk=member.pk).exists()):
            raise PermissionError('Task is not assigned to you')
    elif member.role not in ('admin','manager'):
        raise PermissionError('Access denied')
    return task

def notify(task, actor, message):
    if actor.role in CREATIVE:
        notify_creative_task_update(task,actor,'updated creative',message)
        return
    ids={x for x in (task.assigned_to_id,task.created_by_id,task.project.manager_id if task.project else None) if x}
    if task.creative_approval.stage=='client_review':
        ids.update(Member.objects.filter(role='client',client_account=task.client,is_active=True,user__is_active=True).values_list('pk',flat=True))
    ids.discard(actor.pk)
    for person in Member.objects.filter(pk__in=ids,is_active=True,user__is_active=True):
        Notification.objects.create(recipient=person,client=task.client,title=('Creative review: '+task.title)[:220],
                                    body=message[:260],link='#tasks')

def first_of_month(day):
    return date(day.year,day.month,1)

def month_after(day):
    return date(day.year+int(day.month==12),day.month%12+1,1)

def generate_cycle(plan,month,actor):
    # Caller holds a lock on the plan. Unique constraint guarantees one cycle.
    month=first_of_month(month)
    cycle,created=CreativeCycle.objects.get_or_create(plan=plan,month=month)
    if not created:
        return 0
    project=plan.project
    total=0
    for kind,count,owner in [('post',plan.post_count,plan.designer),('reel',plan.reel_count,plan.editor)]:
        for number in range(1,count+1):
            # Spread deadlines over the month, avoiding crowded single-day dates.
            last=calendar.monthrange(month.year,month.month)[1]
            due_day=max(1,min(last,round((number*last)/(count+1))))
            due_at=timezone.make_aware(datetime(month.year,month.month,due_day,17,0))
            Task.objects.create(client=project.client,project=project,created_by=actor,
                assigned_to=owner,title=f'{kind.title()} {number:02d} · {month.strftime("%b %Y")}',
                description=f'Monthly {kind} deliverable. Add the brief and creative references.',
                status='todo',priority='normal',due_at=due_at,tags=[kind,'monthly'],client_visible=False)
            total+=1
    return total

def plan_json(p):
    return {'projectId':str(p.project_id),'posts':p.post_count,'reels':p.reel_count,
            'designerId':p.designer_id,'editorId':p.editor_id,'enabled':p.enabled,
            'months':[x.month.isoformat() for x in p.cycles.order_by('-month')[:5]]}

def feedback_json(f):
    return {'id':str(f.pk),'author':f.author.user.get_full_name() or f.author.user.username,
            'body':f.body,'referenceId':str(f.reference_id or ''),'x':f.point_x,'y':f.point_y,
            'videoSecond':f.video_second,'createdAt':f.created_at.isoformat()}

def workload():
    people=Member.objects.filter(role__in=CREATIVE,is_active=True,user__is_active=True).select_related('user')
    counts={row['assigned_to_id']:row['count'] for row in Task.objects.filter(
        assigned_to__in=people).exclude(status='completed').values('assigned_to_id').annotate(count=Count('pk'))}
    return [{'id':p.pk,'name':p.user.get_full_name() or p.user.username,
             'role':p.role,'openTasks':counts.get(p.pk,0)} for p in people]

def brief_draft(data):
    kind=data.get('kind','post')
    topic=str(data.get('topic','')).strip()[:150]
    objective=str(data.get('objective','awareness')).strip()[:160]
    if not topic:
        raise ValueError('Enter a topic first')
    # An honest editable fallback when no AI integration key is configured.
    fallback={'mode':'template','title':f'{topic} · {kind.title()}',
        'brief':f'Objective: {objective}. Create a polished {kind} about {topic}. Use the client brand kit, clear hierarchy, and a single strong CTA. Confirm all facts before publishing.',
        'visualDirection':'Use real brand assets, balanced spacing and clear contrast. Avoid crowded layouts.',
        'caption':f'{topic} — discover more. [Add brand-specific details and CTA]',
        'checklist':['Brand typography and colours','Correct dimensions and safe margins','Copy and factual review','Manager approval before publishing']}
    key=os.environ.get('OPENAI_API_KEY','').strip()
    if not key:
        return fallback
    try:
        import requests
        prompt=('Create concise JSON with keys title, brief, visualDirection, caption, checklist (array of 4 strings). '
                'Draft an original creative brief for '+kind+'. Topic: '+topic+'. Objective: '+objective+
                '. Avoid invented client details or unverifiable claims. Keep it professional and concise.')
        response=requests.post('https://api.openai.com/v1/chat/completions',timeout=12,headers={
            'Authorization':'Bearer '+key,'Content-Type':'application/json'},
            json={'model':os.environ.get('CREATIVE_BRIEF_MODEL','gpt-4o-mini'),
                  'messages':[{'role':'user','content':prompt}],
                  'response_format':{'type':'json_object'},'max_tokens':550})
        response.raise_for_status()
        answer=json.loads(response.json()['choices'][0]['message']['content'])
        if not isinstance(answer,dict) or not isinstance(answer.get('brief'),str):
            return fallback
        return {'mode':'ai',**{k:answer.get(k,fallback[k]) for k in fallback if k!='mode'}}
    except Exception:
        return fallback

@require_http_methods(['GET','POST'])
def creative_studio(request):
    try:
        member=_context(request)
        if request.method=='GET':
            mode=request.GET.get('mode','')
            if mode=='client_reviews':
                if member.role!='client':
                    raise PermissionError('Client approvals only')
                reviews=CreativeApproval.objects.filter(stage='client_review',task__client_id=member.client_account_id).select_related('task__project')[:100]
                return JsonResponse({'reviews':[{
                    'taskId':str(r.task_id),'title':r.task.title,
                    'project':r.task.project.title if r.task.project else '',
                    'note':r.note,
                    'references':[{'label':ref.label or ref.url[:120],
                                   'type':'file' if ref.attachment else 'link',
                                   'url':f'/api/task-references/{ref.pk}/file/?preview=1' if ref.attachment else ref.url,
                                   'downloadUrl':f'/api/task-references/{ref.pk}/file/' if ref.attachment else ''}
                                  for ref in r.task.creative_references.all()[:8]],
                } for r in reviews]})
            if mode=='task':
                task=task_for(member,request.GET.get('taskId'))
                approval, _=CreativeApproval.objects.get_or_create(task=task)
                feedback=CreativeFeedback.objects.filter(task=task).select_related('author__user')[:100]
                return JsonResponse({'approval':{'stage':approval.stage,'note':approval.note,
                     'revisions':approval.revised_count},'feedback':[feedback_json(f) for f in feedback],
                     'canManage':manager(member),'canSubmit':member.role in CREATIVE,
                     'canClientReview':member.role=='client'})
            if not manager(member):
                return JsonResponse({'plans':[],'workload':[]})
            plans=CreativePlan.objects.filter(project__in=Project.objects.all()).select_related('project').prefetch_related('cycles')
            if member.role=='employee':
                plans=plans.filter(project__client__assignments__employee=member,
                                   project__client__assignments__active=True).distinct()
            return JsonResponse({'plans':[plan_json(p) for p in plans[:100]],
                                  'workload':workload(),'aiEnabled':bool(os.getenv('OPENAI_API_KEY'))})
        data=json.loads(request.body or '{}')
        if not isinstance(data,dict):
            raise ValueError('Invalid request')
        action=data.get('action')
        if action=='brief':
            if not manager(member):
                raise PermissionError('Only managers can draft creative briefs')
            return JsonResponse(brief_draft(data))
        if action in ('save_plan','generate_month'):
            if not manager(member):
                raise PermissionError('Only managers can configure recurring content')
            project=scoped_project(member,data.get('projectId'))
            with transaction.atomic():
                plan,_=CreativePlan.objects.select_for_update().get_or_create(project=project)
                if action=='save_plan':
                    posts=int(data.get('posts',8));reels=int(data.get('reels',6))
                    if posts<0 or reels<0 or posts+reels>80:
                        raise ValueError('Monthly package must have 1–80 deliverables')
                    if posts+reels<1:
                        raise ValueError('Enter at least one deliverable')
                    designer=Member.objects.filter(pk=data.get('designerId'),role='graphic_designer',is_active=True).first() if data.get('designerId') else None
                    editor=Member.objects.filter(pk=data.get('editorId'),role='video_editor',is_active=True).first() if data.get('editorId') else None
                    if posts and not designer or reels and not editor:
                        raise ValueError('Choose a designer for posts and an editor for reels')
                    plan.post_count=posts;plan.reel_count=reels;plan.designer=designer;plan.editor=editor
                    plan.enabled=bool(data.get('enabled',True));plan.updated_by=member;plan.save()
                    return JsonResponse({'ok':True,'plan':plan_json(plan)})
                month_date=date.fromisoformat(str(data.get('month'))+'-01')
                if month_date<first_of_month(timezone.localdate()) or month_date>month_after(month_after(timezone.localdate())):
                    raise ValueError('Generate current or next two months only')
                if not plan.enabled or not plan.updated_by_id:
                    raise ValueError('Configure and enable this monthly package first')
                generated=generate_cycle(plan,month_date,member)
                return JsonResponse({'ok':True,'created':generated,'alreadyGenerated':generated==0})
        if action in ('submit','approve','request_revision','send_client','client_approve','client_revision','feedback'):
            task=task_for(member,data.get('taskId'))
            with transaction.atomic():
                approval,_=CreativeApproval.objects.select_for_update().get_or_create(task=task)
                if action=='feedback':
                    body=str(data.get('body','')).strip()
                    if not 1<=len(body)<=1500:
                        raise ValueError('Feedback must be 1–1500 characters')
                    ref=None
                    if data.get('referenceId'):
                        ref=TaskReference.objects.filter(pk=data.get('referenceId'),task=task).first()
                        if not ref:
                            raise ValueError('Reference not found on this task')
                    def coord(key):
                        val=data.get(key)
                        if val in (None,''):return None
                        val=float(val)
                        if not 0<=val<=100:raise ValueError('Image pin must be between 0 and 100')
                        return val
                    seconds=data.get('videoSecond')
                    seconds=int(seconds) if seconds not in (None,'') else None
                    if seconds is not None and not 0<=seconds<=72000:
                        raise ValueError('Invalid video time')
                    entry=CreativeFeedback.objects.create(task=task,author=member,reference=ref,body=body,
                        point_x=coord('x'),point_y=coord('y'),video_second=seconds)
                    notify(task,member,'Feedback: '+body[:140])
                    return JsonResponse({'ok':True,'feedback':feedback_json(entry)})
                if action=='submit':
                    if member.role not in CREATIVE or approval.stage not in ('draft','revision'):
                        raise PermissionError('Only assigned creatives can submit drafts or revisions')
                    approval.stage='manager_review'
                elif action in ('approve','request_revision','send_client'):
                    if not manager(member):
                        raise PermissionError('Only project managers can approve or request revisions')
                    if approval.stage!='manager_review':
                        raise ValueError('Task is not awaiting manager review')
                    approval.stage={'approve':'approved','request_revision':'revision','send_client':'client_review'}[action]
                elif action in ('client_approve','client_revision'):
                    if member.role!='client' or approval.stage!='client_review':
                        raise PermissionError('Client approval is not available')
                    approval.stage='approved' if action=='client_approve' else 'revision'
                if approval.stage=='revision':
                    approval.revised_count+=1
                approval.reviewer=member
                approval.note=str(data.get('note','')).strip()[:2000]
                if approval.stage=='revision' and not approval.note:
                    raise ValueError('Provide specific revision feedback')
                approval.save()
                _log(member,'Creative approval updated',task,task.client,approval.stage)
                notify(task,member,f'{approval.get_stage_display()}: {approval.note[:120]}')
                return JsonResponse({'ok':True,'stage':approval.stage})
        raise ValueError('Unknown Creative Studio action')
    except PermissionError as error:
        return JsonResponse({'error':str(error)},status=403)
    except (ValueError,TypeError) as error:
        return JsonResponse({'error':str(error)},status=400)
