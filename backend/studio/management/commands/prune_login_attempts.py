from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from studio.models import LoginAttempt

class Command(BaseCommand):
    help = "Prune expired login throttle counters."
    def handle(self,*args,**options):
        count,_=LoginAttempt.objects.filter(window_start__lt=timezone.now()-timedelta(days=1)).delete()
        self.stdout.write(f"Removed {count} counters.")
