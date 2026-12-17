from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('workspace', '0011_task_status_options')]

    operations = [
        migrations.AlterField(
            model_name='member', name='role',
            field=models.CharField(max_length=20, choices=[
                ('client','Client'), ('employee','Employee'),
                ('video_editor','Video Editor'), ('graphic_designer','Graphic Designer'),
                ('manager','Office Manager'), ('admin','Super Admin')
            ]),
        ),
    ]
