import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('workspace','0014_creative_studio')]
    operations = [
        migrations.CreateModel(
            name='ShootBooking',
            fields=[
                ('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
                ('location',models.CharField(max_length=350)),
                ('contact',models.CharField(max_length=180,blank=True)),
                ('requirements',models.TextField(blank=True)),
                ('status',models.CharField(max_length=20,default='scheduled',choices=[('scheduled','Scheduled'),('cancelled','Cancelled')])),
                ('updated_at',models.DateTimeField(auto_now=True)),
                ('editor',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='shoot_bookings',to='workspace.member')),
                ('event',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='shoot_booking',to='workspace.calendarevent')),
                ('project',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='shoot_bookings',to='workspace.project')),
                ('task',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='shoot_booking',to='workspace.task')),
                ('updated_by',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to='workspace.member')),
            ],
            options={'ordering':['-event__start_at']},
        ),
    ]
