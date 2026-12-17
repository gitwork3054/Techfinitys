"""Private, per-task moodboard/reference uploads and links for creative work."""
import ipaddress
from pathlib import Path
import mimetypes
from urllib.parse import urlsplit
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse, FileResponse, HttpResponse
from django.views.decorators.http import require_http_methods
from .models import Task, TaskReference
from .views import _context, _log

CREATIVE = ('video_editor','graphic_designer')
STAFF = ('admin','manager','employee') + CREATIVE
ALLOWED = {'.jpg','.jpeg','.png','.webp','.pdf','.mp4','.mov'}
MAX_BYTES = 20_000_000


def permitted(member, task):
    if member.role == 'client':
        from .models import CreativeApproval
        return (member.client_account_id == task.client_id and
                CreativeApproval.objects.filter(task=task,stage='client_review').exists())
    if member.role in ('admin','manager'):
        return True
    if member.role == 'employee' and task.created_by_id == member.pk and ('social media manager' in member.job_title.lower() or 'assign_creative_tasks' in (member.permissions or [])):
        return True
    if member.role in ('employee',) + CREATIVE:
        return task.assigned_to_id == member.pk or task.assignees.filter(pk=member.pk).exists()
    return False


def get_task(member, task_id):
    try:
        task = Task.objects.select_related('client').get(pk=task_id)
    except (Task.DoesNotExist, ValueError, ValidationError):
        raise ValueError('Task not found')
    if not permitted(member, task):
        raise PermissionError('Only assigned team members can access this reference')
    return task


def safe_url(value):
    if not value or len(value) > 1800:
        raise ValueError('Enter a reference URL up to 1800 characters')
    p = urlsplit(value)
    if p.scheme not in ('https','http') or not p.hostname or p.username or p.password:
        raise ValueError('Reference must be a normal https:// or http:// link')
    if p.hostname.lower() in ('localhost','localhost.localdomain') or p.hostname.lower().endswith('.local'):
        raise ValueError('Local links cannot be used')
    try:
        ip = ipaddress.ip_address(p.hostname)
        if not ip.is_global:
            raise ValueError('Private network links cannot be used')
    except ValueError as exc:
        if 'Private network' in str(exc):
            raise
    return value


def serial(row):
    return {'id':str(row.pk),'taskId':str(row.task_id),'label':row.label or (Path(row.attachment.name).name if row.attachment else row.url),
            'url':row.url,'downloadUrl':f'/api/task-references/{row.pk}/file/' if row.attachment else '',
            'type':'file' if row.attachment else 'link','createdAt':row.created_at.isoformat()}


@require_http_methods(['GET','POST'])
def task_references(request, task_id):
    try:
        member = _context(request)
        task = get_task(member, task_id)
        if request.method == 'GET':
            return JsonResponse({'references':[serial(row) for row in task.creative_references.all()[:60]],
                                 'canAdd':member.role in ('admin','manager','employee')})
        if member.role not in ('admin','manager','employee'):
            raise PermissionError('Only managers and social media staff can attach references')
        if task.creative_references.count() >= 60:
            raise ValueError('Maximum 60 references per task')
        file = request.FILES.get('file')
        url = (request.POST.get('url') or '').strip()
        if bool(file) == bool(url):
            raise ValueError('Provide either one file or one link')
        label = str(request.POST.get('label') or '').strip()[:180]
        if file:
            ext = Path(file.name).suffix.lower()
            if ext not in ALLOWED or not 0 < file.size <= MAX_BYTES:
                raise ValueError('Use JPG, PNG, WebP, PDF, MP4 or MOV up to 20 MB')
            if ext in {'.jpg','.jpeg','.png','.webp'}:
                from PIL import Image, UnidentifiedImageError
                try:
                    img=Image.open(file)
                    img.verify()
                    file.seek(0)
                except (OSError,ValueError,UnidentifiedImageError):
                    raise ValueError('Could not verify the image')
            if ext == '.pdf' and file.read(5) != b'%PDF-':
                raise ValueError('Invalid PDF')
            if ext in {'.mp4','.mov'}:
                header = file.read(16)
                if b'ftyp' not in header[4:12]:
                    raise ValueError('Invalid video container')
            file.seek(0)
            record=TaskReference.objects.create(task=task,added_by=member,attachment=file,label=label or Path(file.name).name)
        else:
            record=TaskReference.objects.create(task=task,added_by=member,url=safe_url(url),label=label or url[:160])
        _log(member,'Added creative task reference',task,task.client,record.label[:120])
        return JsonResponse({'ok':True,'reference':serial(record)},status=201)
    except PermissionError as e:
        return JsonResponse({'error':str(e)},status=403)
    except (ValueError,ValidationError) as e:
        return JsonResponse({'error':str(e)},status=400)


@require_http_methods(['GET'])
def download(request, reference_id):
    try:
        member=_context(request)
        ref=TaskReference.objects.select_related('task').get(pk=reference_id)
        get_task(member,ref.task_id)
        if not ref.attachment:
            return HttpResponse('File unavailable',status=404)
        stream=ref.attachment.open('rb')
        suffix=Path(ref.attachment.name).suffix.lower()
        inline = request.GET.get('preview')=='1' and suffix in {'.jpg','.jpeg','.png','.webp','.mp4','.mov'}
        mime=mimetypes.guess_type(ref.attachment.name)[0] or 'application/octet-stream'
        response=FileResponse(stream,as_attachment=not inline,filename=Path(ref.attachment.name).name,content_type=mime)
        response['Cache-Control']='private, no-store'
        response['X-Content-Type-Options']='nosniff'
        return response
    except (TaskReference.DoesNotExist,ValueError,ValidationError,FileNotFoundError,OSError):
        return HttpResponse('File not found',status=404)
    except PermissionError:
        return HttpResponse('Permission denied',status=403)
