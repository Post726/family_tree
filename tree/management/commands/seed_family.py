import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tree.models import Parentage, Partnership, Person, PersonAlias


class Command(BaseCommand):
    help = 'Load a family seed JSON file into an empty tree without changing accounts.'

    def add_arguments(self, parser):
        parser.add_argument('file', nargs='?', type=Path, default=settings.BASE_DIR / 'tree' / 'seed_data' / 'family_seed.json')

    def handle(self, *args, **options):
        try:
            payload = json.loads(options['file'].read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise CommandError('Unable to read a valid UTF-8 JSON seed file.') from exc
        if not isinstance(payload, dict) or set(payload) != {'people', 'parentages', 'partnerships'} or any(not isinstance(payload[key], list) for key in payload):
            raise CommandError('Seed must contain people, parentages and partnerships lists.')

        allowed_person = {'id', 'first_name', 'middle_name', 'last_name', 'maiden_name', 'aliases', 'birth_date', 'death_date', 'life_status', 'birth_location', 'biography', 'cause_of_death', 'medical_history', 'notes'}
        try:
            with transaction.atomic():
                if Person.objects.exists():
                    raise CommandError('The tree already contains people. Seed only an empty tree; no records were changed.')
                people = {}
                for row in payload['people']:
                    if not isinstance(row, dict) or set(row) - allowed_person or type(row.get('id')) is not int or row['id'] < 1 or row['id'] in people or any(not isinstance(value, str) for key, value in row.items() if key not in ('id', 'aliases')):
                        raise CommandError('Invalid or duplicate numeric person ID or person field in seed.')
                    aliases = row.get('aliases', [])
                    if not isinstance(aliases, list) or any(not isinstance(alias, str) or not alias.strip() or len(alias.strip()) > 200 for alias in aliases):
                        raise CommandError('Aliases must be nonempty strings of at most 200 characters.')
                    aliases = [alias.strip() for alias in aliases]
                    if len(set(aliases)) != len(aliases):
                        raise CommandError('A person cannot have duplicate aliases.')
                    person = Person(**{key: value for key, value in row.items() if key != 'aliases'})
                    person.full_clean()
                    person.save()
                    PersonAlias.objects.bulk_create([PersonAlias(person=person, name=alias) for alias in aliases])
                    people[row['id']] = person
                for row in payload['parentages']:
                    if not isinstance(row, dict) or set(row) - {'parent', 'child', 'kind'} or not all(type(row.get(k)) is int and row[k] in people for k in ('parent', 'child')) or ('kind' in row and not isinstance(row['kind'], str)):
                        raise CommandError('Invalid parentage or unknown person key in seed.')
                    relationship = Parentage(parent=people[row['parent']], child=people[row['child']], kind=row.get('kind', 'unknown'))
                    relationship.full_clean()
                    relationship.save()
                for row in payload['partnerships']:
                    if not isinstance(row, dict) or set(row) - {'a', 'b', 'status'} or not all(type(row.get(k)) is int and row[k] in people for k in ('a', 'b')) or ('status' in row and not isinstance(row['status'], str)):
                        raise CommandError('Invalid partnership or unknown person key in seed.')
                    relationship = Partnership(person_a=people[row['a']], person_b=people[row['b']], status=row.get('status', 'unknown'))
                    relationship.full_clean()
                    relationship.save()
        except ValidationError as exc:
            raise CommandError('Seed contains invalid person or relationship data; no records were changed.') from exc
        self.stdout.write(self.style.SUCCESS(f"Loaded {len(people)} people, {len(payload['parentages'])} parentages and {len(payload['partnerships'])} partnerships."))
