"""Generate recurring creative tasks once per month for all enabled client packages.

Schedule with Render Cron or invoke with: python manage.py generate_creative_monthly
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from workspace.models import CreativePlan
from workspace.creative_studio import generate_cycle


class Command(BaseCommand):
    help='Create current-month creative tasks for enabled content packages without duplicates'

    def handle(self,*args,**kwargs):
        current=timezone.localdate()
        created=0
        for plan_id in CreativePlan.objects.filter(enabled=True,updated_by__isnull=False,start_day__lte=current.day).values_list('pk',flat=True):
            with transaction.atomic():
                plan=CreativePlan.objects.select_for_update().select_related('project','updated_by','designer','editor').get(pk=plan_id)
                created+=generate_cycle(plan,current,plan.updated_by)
        self.stdout.write(self.style.SUCCESS(f'Created {created} recurring creative tasks'))
