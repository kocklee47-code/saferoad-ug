from django.core.management.base import BaseCommand, CommandError

from road_intelligence.models import Organisation, ORG_TYPES


class Command(BaseCommand):
    help = "Create an initial SafeRoad UG organisation (administrator operation)."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True)
        parser.add_argument("--org-type", choices=[x[0] for x in ORG_TYPES], default="other")
        parser.add_argument("--short-code")

    def handle(self, *args, **options):
        name = options["name"].strip()
        if not name:
            raise CommandError("--name cannot be blank.")
        organisation = Organisation.objects.create(
            name=name,
            org_type=options["org_type"],
            short_code=options["short_code"],
        )
        self.stdout.write(self.style.SUCCESS(f"Organisation created: {organisation.id}"))
