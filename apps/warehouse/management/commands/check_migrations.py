from django.core.management.base import BaseCommand, CommandError

from apps.warehouse.core.services.migration_check import (
    check_migrations,
    format_report,
)


class Command(BaseCommand):
    help = "Fail on conflicting, stale or missing migrations (run by plain `just`)"

    def handle(self, *args, **options):
        problems = check_migrations()
        if problems:
            raise CommandError(format_report(problems))
        self.stdout.write(self.style.SUCCESS("Migrations OK"))
