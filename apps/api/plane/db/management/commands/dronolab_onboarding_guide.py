# Dronolab: choose the page shown publicly, without an account, at /onboarding-guide.
#
#   python manage.py dronolab_onboarding_guide --page <page id>
#   python manage.py dronolab_onboarding_guide --unpublish

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from plane.app.views.page.onboarding_guide import eligible_guide_pages
from plane.license.models import InstanceConfiguration
from plane.utils.dronolab import ONBOARDING_GUIDE_KEY, OPEN_WORKSPACE


class Command(BaseCommand):
    help = "Publish one page, read-only and without an account, at /onboarding-guide"

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--page", help="Id of the page (the last part of its URL)")
        group.add_argument("--unpublish", action="store_true", help="Stop publishing the guide")

    def handle(self, *args, **options):
        if options["unpublish"]:
            InstanceConfiguration.objects.filter(key=ONBOARDING_GUIDE_KEY).update(value="")
            self.stdout.write("onboarding guide unpublished")
            return

        try:
            page = eligible_guide_pages().filter(pk=options["page"]).first()
        except (ValidationError, ValueError):
            raise CommandError(f"{options['page']} is not a page id")
        if page is None:
            raise CommandError(f"No public, unarchived page {options['page']} in the {OPEN_WORKSPACE} workspace")

        InstanceConfiguration.objects.update_or_create(
            key=ONBOARDING_GUIDE_KEY,
            defaults={"value": str(page.id), "category": "DRONOLAB", "is_encrypted": False},
        )
        self.stdout.write(f"onboarding guide is now '{page.name}', public at /onboarding-guide")
