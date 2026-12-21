from getpass import getpass

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from road_intelligence.models import Organisation, Role, UserIdentity, UserRole


CAPABILITIES = {
    "report.create", "report.read", "report.update_material",
    "report.review", "report.verify", "report.reject", "report.mark_duplicate",
    "report.read_unassigned", "report.assign_unassigned",
    "evidence.upload", "evidence.read", "evidence.review",
    "import.create", "import.validate", "import.commit",
    "export.request", "export.read_sensitive",
    "analytics.read_official", "analytics.read_exploratory",
    "blackspot.run", "blackspot.read_metadata", "blackspot.read_inputs",
    "user.manage", "role.grant", "audit.read", "audit.manage",
    "data_subject_request.manage", "system.break_glass",
}


class Command(BaseCommand):
    help = "Create a SafeRoad UG user and optional role assignment (administrator operation)."

    def add_arguments(self, parser):
        parser.add_argument("--email")
        parser.add_argument("--phone")
        parser.add_argument("--full-name", required=True)
        parser.add_argument("--organisation-id")
        parser.add_argument("--role-code")
        parser.add_argument("--role-name")
        parser.add_argument("--capability", action="append", default=[])
        parser.add_argument("--global-role", action="store_true")

    def handle(self, *args, **options):
        email = options["email"].strip() if options["email"] else None
        phone = options["phone"].strip() if options["phone"] else None
        full_name = options["full_name"].strip()
        role_code = options["role_code"]
        capabilities = sorted(set(options["capability"]))

        if not email and not phone:
            raise CommandError("Supply at least --email or --phone.")
        if not full_name:
            raise CommandError("--full-name cannot be blank.")
        unknown = set(capabilities) - CAPABILITIES
        if unknown:
            raise CommandError(f"Unknown capabilities: {', '.join(sorted(unknown))}")
        if capabilities and not role_code:
            raise CommandError("--capability requires --role-code.")
        if options["global_role"] and not role_code:
            raise CommandError("--global-role requires --role-code.")
        if role_code and not options["organisation_id"] and not options["global_role"]:
            raise CommandError("Global role assignment requires the explicit --global-role flag.")
        if options["organisation_id"] and options["global_role"]:
            raise CommandError("Use either --organisation-id or --global-role, not both.")

        password = getpass("New password (minimum 12 characters): ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            raise CommandError("Passwords do not match.")

        user = UserIdentity(email=email, phone=phone, full_name=full_name)
        validate_password(password, user)
        user.password_hash = make_password(password)

        with transaction.atomic():
            if options["organisation_id"]:
                try:
                    user.organisation = Organisation.objects.get(
                        pk=options["organisation_id"], is_active=True
                    )
                except Organisation.DoesNotExist:
                    raise CommandError("Organisation not found or inactive.")

            user.save()

            if role_code:
                role = Role.objects.filter(code=role_code).first()
                if role is None:
                    role = Role.objects.create(
                        code=role_code,
                        name=options["role_name"] or role_code.replace("_", " ").title(),
                        capabilities=capabilities,
                    )
                elif capabilities and sorted(role.capabilities) != capabilities:
                    raise CommandError(
                        "Role already exists with a different capability bundle; no change made."
                    )

                UserRole.objects.create(
                    user=user,
                    role=role,
                    organisation=user.organisation if options["organisation_id"] else None,
                    granted_by=None,
                )

        self.stdout.write(self.style.SUCCESS(f"User created: {user.id}"))
