from django.db import migrations


def create_missing_profiles(apps, schema_editor):
    """Users created before the post_save signal (e.g. with createsuperuser)
    may have no Profile; give each of them one."""
    User = apps.get_model("cactusocial_app", "User")
    Profile = apps.get_model("cactusocial_app", "Profile")
    for user in User.objects.filter(profile__isnull=True):
        Profile.objects.create(user=user)


class Migration(migrations.Migration):

    dependencies = [
        ("cactusocial_app", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_missing_profiles, migrations.RunPython.noop),
    ]
