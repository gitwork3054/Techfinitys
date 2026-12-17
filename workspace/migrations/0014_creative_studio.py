import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies=[('workspace','0013_task_references')]
    operations=[
        migrations.CreateModel(name='CreativePlan',fields=[
            ('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
            ('post_count',models.PositiveSmallIntegerField(default=8)),
            ('reel_count',models.PositiveSmallIntegerField(default=6)),
            ('start_day',models.PositiveSmallIntegerField(default=1)),
            ('enabled',models.BooleanField(default=True)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('designer',models.ForeignKey(null=True,blank=True,on_delete=django.db.models.deletion.SET_NULL,related_name='creative_design_plans',to='workspace.member')),
            ('editor',models.ForeignKey(null=True,blank=True,on_delete=django.db.models.deletion.SET_NULL,related_name='creative_video_plans',to='workspace.member')),
            ('updated_by',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to='workspace.member')),
            ('project',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='creative_plan',to='workspace.project')),
        ]),
        migrations.CreateModel(name='CreativeCycle',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('month',models.DateField()),
            ('generated_at',models.DateTimeField(auto_now_add=True)),
            ('plan',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='cycles',to='workspace.creativeplan')),
        ]),
        migrations.AddConstraint(model_name='creativecycle',constraint=models.UniqueConstraint(fields=('plan','month'),name='tf_one_creative_cycle_per_month')),
        migrations.CreateModel(name='CreativeApproval',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('stage',models.CharField(max_length=30,default='draft',choices=[('draft','Draft'),('manager_review','Manager review'),('revision','Revision requested'),('client_review','Client review'),('approved','Approved')])),
            ('note',models.TextField(blank=True)),
            ('revised_count',models.PositiveSmallIntegerField(default=0)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('reviewer',models.ForeignKey(null=True,blank=True,on_delete=django.db.models.deletion.SET_NULL,related_name='creative_reviews',to='workspace.member')),
            ('task',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='creative_approval',to='workspace.task')),
        ]),
        migrations.CreateModel(name='CreativeFeedback',fields=[
            ('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
            ('body',models.CharField(max_length=1500)),
            ('point_x',models.FloatField(null=True,blank=True)),
            ('point_y',models.FloatField(null=True,blank=True)),
            ('video_second',models.PositiveIntegerField(null=True,blank=True)),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('author',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='workspace.member')),
            ('reference',models.ForeignKey(null=True,blank=True,on_delete=django.db.models.deletion.SET_NULL,to='workspace.taskreference')),
            ('task',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='creative_feedback',to='workspace.task')),
        ],options={'ordering':['created_at']}),
    ]
