from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('workspace', '0010_zoho_import_links')]

    operations = [
        migrations.AlterField(
            model_name='task',
            name='status',
            field=models.CharField(
                max_length=20, default='todo',
                choices=[
                    ('todo', 'To do'),
                    ('in_progress', 'In progress'),
                    ('review', 'In review'),
                    ('testing', 'To be Tested'),
                    ('on_hold', 'On Hold'),
                    ('blocked', 'Blocked'),
                    ('completed', 'Completed'),
                ],
            ),
        ),
    ]
