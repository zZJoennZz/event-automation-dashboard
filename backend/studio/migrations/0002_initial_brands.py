from django.db import migrations

def seed_brands(apps,schema_editor):
    Brand=apps.get_model("studio","Brand")
    for slug,name,location,tz in [
        ("himaya","Himaya Garden","Tucson, AZ","America/Phoenix"),
        ("teal","The Edible Arts Lab","Tacoma, WA","America/Los_Angeles"),
        ("living","Living to Create with Odette","Virtual / TBD","America/Los_Angeles"),
    ]:
        Brand.objects.using(schema_editor.connection.alias).get_or_create(slug=slug,defaults={
            "name":name,"location":location,"timezone":tz})

class Migration(migrations.Migration):
    dependencies=[("studio","0001_initial")]
    operations=[migrations.RunPython(seed_brands,migrations.RunPython.noop)]
