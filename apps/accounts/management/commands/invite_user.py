"""
Issue an invitation from the command line — useful for testing the
registration flow before an email-sending system exists.

Usage:
    uv run manage.py invite_user --email jane@example.com --role tenant_admin
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import Invitation, Role


class Command(BaseCommand):
    help = "Issue an invitation (prints the token to use in POST /api/auth/register/)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument(
            "--role", required=True, choices=[r.value for r in Role]
        )
        parser.add_argument("--days-valid", type=int, default=7)

    def handle(self, *args, **options):
        invitation = Invitation.objects.create(
            email=options["email"],
            role=options["role"],
            expires_at=timezone.now() + timedelta(days=options["days_valid"]),
        )
        self.stdout.write(self.style.SUCCESS(f"Invitation created for {invitation.email}"))
        self.stdout.write(f"Role: {invitation.role}")
        self.stdout.write(f"Token: {invitation.token}")
        self.stdout.write(f"Expires: {invitation.expires_at}")
