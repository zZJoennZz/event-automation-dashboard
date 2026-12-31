"""Run on the authorized local Experience Studio host; never print tokens/codes."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs
from getpass import getpass
import time
import webbrowser
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import authenticate
from studio.models import Membership, ChatGPTConnection
from studio.integrations import chatgpt as ai

class Command(BaseCommand):
    help="Connect an owner's ChatGPT plan via official local loopback OAuth."

    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("brand")
        parser.add_argument("--new-account",action="store_true")
        parser.add_argument("--account",help="Select a saved registration by its local UUID.")
        parser.add_argument("--list",action="store_true")

    def handle(self,*args,**options):
        user=authenticate(username=options["username"],password=getpass("Experience Studio password: "))
        member=Membership.objects.filter(user=user,brand_id=options["brand"],role="owner").first() if user else None
        if not member:
            raise CommandError("Valid brand owner credentials required.")
        records=ChatGPTConnection.objects.filter(membership=member,membership_generation=member.generation).order_by("-updated_at")
        if options["list"]:
            for row in records:
                self.stdout.write(f"{row.id} | {row.email or 'ChatGPT account'} | {'active' if row.active else 'saved'}")
            return
        if options["new_account"] and options["account"]:
            raise CommandError("Choose either --new-account or --account.")
        previous=None
        if not options["new_account"]:
            if options["account"]:
                try:
                    previous=records.filter(pk=options["account"]).first()
                except Exception:
                    raise CommandError("Invalid saved account identifier.") from None
                if not previous:
                    raise CommandError("Saved account not found.")
            else:
                previous=records.first()
        callback={}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                parts=urlsplit(self.path)
                if parts.path!="/auth/callback" or self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}":
                    self.send_error(404);return
                values=parse_qs(parts.query,keep_blank_values=True)
                if not callback and all(len(v)==1 for v in values.values()):
                    candidate={k:v[0] for k,v in values.items()}
                    if candidate.get("state")==attempt["state"]:
                        callback.update(candidate)
                self.send_response(200);self.send_header("Content-Type","text/plain; charset=utf-8")
                self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer")
                self.end_headers();self.wfile.write(b"Return to the Experience Studio terminal to see the sign-in result.")
        try:
            ai.ensure_enabled()
            with HTTPServer(("127.0.0.1",0),Handler) as server:
                server.timeout=1
                attempt=ai.authorization_attempt(f"http://127.0.0.1:{server.server_port}/auth/callback",previous)
                self.stdout.write("Opening your browser for OpenAI authorization. Do not copy or share the callback URL.")
                if not webbrowser.open(attempt["url"]):
                    self.stdout.write("Open this authorization URL on this local computer only:")
                    self.stdout.write(attempt["url"])
                deadline=time.monotonic()+180
                while not callback and time.monotonic()<deadline:
                    server.handle_request()
                if not callback:
                    raise ai.AIError("timeout","Sign-in timed out; try again.")
            client,identity,data=ai.exchange(attempt,callback,previous)
            row=ai.save_connection(member,client,identity,data)
            self.stdout.write(self.style.SUCCESS("ChatGPT plan authorized for this owner and brand. Return to Email in Experience Studio."))
        except ai.AIError as error:
            raise CommandError(str(error)) from None
