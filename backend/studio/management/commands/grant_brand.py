import uuid
from django.db import transaction
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from studio.models import Brand, Membership

class Command(BaseCommand):
    help = "Grant, change or revoke a user's brand membership. Run only by an authorized deployment administrator."
    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("brand")
        parser.add_argument("role",choices=[*Membership.Role.values,"revoke"])
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"])
            brand=Brand.objects.get(pk=options["brand"])
        except (get_user_model().DoesNotExist,Brand.DoesNotExist) as error:
            raise CommandError("User or brand does not exist.") from error
        if options["role"]=="revoke":
            Membership.objects.filter(user=user,brand=brand).delete()
            self.stdout.write("Membership revoked.")
        else:
            with transaction.atomic():
                member,created=Membership.objects.select_for_update().get_or_create(user=user,brand=brand,defaults={"role":options["role"]})
                if not created and member.role!=options["role"]:
                    member.role=options["role"]
                    member.generation=uuid.uuid4()
                    member.save(update_fields=["role","generation"])
            self.stdout.write(self.style.SUCCESS(f"Membership configured: {user.username} / {brand.slug} / {options['role']}"))
