"""Creative operations: recurring package rules, approvals and visual feedback."""
import uuid
from django.db import models


class CreativePlan(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    project=models.OneToOneField('workspace.Project',on_delete=models.CASCADE,related_name='creative_plan')
    post_count=models.PositiveSmallIntegerField(default=8)
    reel_count=models.PositiveSmallIntegerField(default=6)
    start_day=models.PositiveSmallIntegerField(default=1)
    enabled=models.BooleanField(default=True)
    designer=models.ForeignKey('workspace.Member',null=True,blank=True,on_delete=models.SET_NULL,related_name='creative_design_plans')
    editor=models.ForeignKey('workspace.Member',null=True,blank=True,on_delete=models.SET_NULL,related_name='creative_video_plans')
    updated_by=models.ForeignKey('workspace.Member',null=True,on_delete=models.SET_NULL)
    updated_at=models.DateTimeField(auto_now=True)


class CreativeCycle(models.Model):
    plan=models.ForeignKey(CreativePlan,on_delete=models.CASCADE,related_name='cycles')
    month=models.DateField()
    generated_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['plan','month'],name='tf_one_creative_cycle_per_month')]


class CreativeApproval(models.Model):
    task=models.OneToOneField('workspace.Task',on_delete=models.CASCADE,related_name='creative_approval')
    stage=models.CharField(max_length=30,default='draft',choices=[
        ('draft','Draft'),('manager_review','Manager review'),('revision','Revision requested'),
        ('client_review','Client review'),('approved','Approved'),
    ])
    reviewer=models.ForeignKey('workspace.Member',null=True,blank=True,on_delete=models.SET_NULL,related_name='creative_reviews')
    note=models.TextField(blank=True)
    revised_count=models.PositiveSmallIntegerField(default=0)
    updated_at=models.DateTimeField(auto_now=True)


class CreativeFeedback(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    task=models.ForeignKey('workspace.Task',on_delete=models.CASCADE,related_name='creative_feedback')
    author=models.ForeignKey('workspace.Member',on_delete=models.CASCADE)
    reference=models.ForeignKey('workspace.TaskReference',null=True,blank=True,on_delete=models.SET_NULL)
    body=models.CharField(max_length=1500)
    point_x=models.FloatField(null=True,blank=True)
    point_y=models.FloatField(null=True,blank=True)
    video_second=models.PositiveIntegerField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['created_at']
