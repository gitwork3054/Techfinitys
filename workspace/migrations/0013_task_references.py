import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('workspace','0012_creative_roles')]

    operations = [
        migrations.CreateModel(
            name='TaskReference',
            fields=[
                ('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
                ('label',models.CharField(max_length=180,blank=True)),
                ('url',models.URLField(max_length=1800,blank=True)),
                ('attachment',models.FileField(upload_to='task_references/%Y/%m/',blank=True)),
                ('created_at',models.DateTimeField(auto_now_add=True)),
                ('added_by',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to='workspace.member')),
                ('task',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='creative_references',to='workspace.task')),
            ],
            options={'ordering':['-created_at']},
        ),
    ]
