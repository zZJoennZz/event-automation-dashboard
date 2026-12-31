import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

class Command(BaseCommand):
    help = "Create a normal, non-admin user interactively. No password is passed on the command line."
    def add_arguments(self,parser):
        parser.add_argument("username")
    def handle(self,*args,**options):
        model=get_user_model()
        username=options["username"]
        user=model(username=username)
        try:
            user.full_clean(exclude=["password"])
        except ValidationError as error:
            raise CommandError(str(error)) from error
        password=getpass.getpass("Password: ")
        if password!=getpass.getpass("Confirm password: "):
            raise CommandError("Passwords do not match.")
        try:
            validate_password(password,user)
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from error
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS("User created. Grant brand access separately."))
