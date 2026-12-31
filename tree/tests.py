from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from .models import Person, PersonAlias, Parentage, Partnership, UserPersonLink, validate_partial_date

class SecretFileSettingsTests(TestCase):
    def test_secret_file_configuration(self):
        import os
        import subprocess
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory

        project = Path(__file__).resolve().parent.parent
        with TemporaryDirectory() as temp:
            key_file = Path(temp) / 'secret_key'
            env = os.environ.copy()
            env.update(SECRET_KEY_FILE=str(key_file), DATA_DIR=temp)

            def check():
                return subprocess.run(
                    [sys.executable, str(project / 'manage.py'), 'check'],
                    cwd=project, env=env, capture_output=True, text=True,
                )

            result = check()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Cannot read the Django secret key file', result.stderr)
            key_file.write_text('too short', encoding='utf-8')
            result = check()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('at least 50 characters', result.stderr)
            key_file.write_bytes(b'\xff')
            self.assertIn('Cannot read the Django secret key file', check().stderr)
            key_file.write_text('a' * 60, encoding='utf-8')
            self.assertEqual(check().returncode, 0)

class DateTests(TestCase):
    def test_partial_dates(self):
        for date in ('1900', '1900-02', '2000-02-29'):
            validate_partial_date(date)
        for date in ('0000', '1900-02-29', '2024-13', '24-01'):
            with self.subTest(date=date), self.assertRaises(ValidationError): validate_partial_date(date)

class RelationshipTests(TestCase):
    def setUp(self):
        self.a = Person.objects.create(first_name='A')
        self.b = Person.objects.create(first_name='B')
        self.c = Person.objects.create(first_name='C')
    def test_rejects_cycle_and_self(self):
        Parentage.objects.create(parent=self.a, child=self.b)
        Parentage.objects.create(parent=self.b, child=self.c, kind='adoptive')
        for parent, child in ((self.c, self.a), (self.a, self.a)):
            with self.assertRaises(ValidationError): Parentage(parent=parent, child=child).full_clean()
    def test_partners_are_normalized_and_duplicates_rejected(self):
        p = Partnership(person_a=self.b, person_b=self.a)
        p.full_clean()
        p.save()
        with self.assertRaises(ValidationError): Partnership(person_a=self.a, person_b=self.b).full_clean()

class AccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('member', password='a-long-test-password')
        self.person = Person.objects.create(first_name='Private')
    def test_anonymous_denied_records_and_mutation(self):
        for url in (reverse('people'), reverse('person', args=[self.person.pk]), reverse('person_new'), reverse('relationships')):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.post(reverse('person_delete', args=[self.person.pk]))
        self.assertTrue(Person.objects.filter(pk=self.person.pk).exists())
    def test_registration_pending_and_disabled_access(self):
        response = self.client.post(reverse('register'), {'username': 'pending', 'password1': 'a-very-long-test-password-123', 'password2': 'a-very-long-test-password-123'})
        self.assertEqual(response.status_code, 200)
        pending = User.objects.get(username='pending')
        self.assertFalse(pending.is_active)
        self.assertFalse(self.client.login(username='pending', password='a-very-long-test-password-123'))
        self.client.force_login(self.user)
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.client.get(reverse('people')).status_code, 302)
    def test_approved_can_edit_and_delete_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('person', args=[self.person.pk])).status_code, 200)
        self.client.get(reverse('person_delete', args=[self.person.pk]))
        self.assertTrue(Person.objects.filter(pk=self.person.pk).exists())
        self.client.post(reverse('person_delete', args=[self.person.pk]))
        self.assertFalse(Person.objects.filter(pk=self.person.pk).exists())

    def test_shared_brand_assets_are_available_on_app_and_admin_pages(self):
        from django.contrib.staticfiles import finders

        for asset in ('tree/css/site.css', 'tree/css/admin.css', 'tree/images/tree-of-life.png', 'tree/images/botanical-corner.svg', 'tree/images/paper-grain.svg'):
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))
        response = self.client.get(reverse('login'))
        self.assertContains(response, '/static/tree/css/site.css')
        self.assertContains(response, '/static/tree/images/tree-of-life.png')
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse('admin:index')), '/static/tree/css/admin.css')

class FamilyTreeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('treeuser', password='long-enough-test-password')
        self.parent = Person.objects.create(first_name='Ada', last_name='Ancestor', medical_history='private medical information')
        self.focal = Person.objects.create(first_name='Alex', middle_name='M', last_name='Person')
        self.child = Person.objects.create(first_name='Charlie', last_name='Person')
        self.partner = Person.objects.create(first_name='Pat', last_name='Partner')
        self.other = Person.objects.create(first_name='Unrelated')
        Parentage.objects.create(parent=self.parent, child=self.focal, kind='adoptive')
        Parentage.objects.create(parent=self.focal, child=self.child)
        Partnership.objects.create(person_a=self.focal, person_b=self.partner)

    def test_tree_and_link_require_login(self):
        for url in (reverse('tree'), reverse('tree_data'), reverse('link_person')):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(reverse('link_person'), {'person': self.focal.pk}).status_code, 302)
        self.assertFalse(UserPersonLink.objects.exists())

    def test_default_link_scope_filters_and_partners(self):
        self.client.force_login(self.user)
        self.assertTrue(self.client.get(reverse('tree')).context['data']['show_all'])
        self.client.post(reverse('link_person'), {'person': self.focal.pk})
        response = self.client.get(reverse('tree'))
        self.assertEqual(response.context['data']['foci'], [self.focal.pk])
        data = response.context['data']
        self.assertEqual({p['id'] for p in data['people']}, {self.parent.pk, self.focal.pk, self.child.pk, self.partner.pk})
        self.assertEqual(data['parentages'][0]['kind'], 'Adoptive')
        self.assertNotContains(response, 'private medical information')
        self.assertEqual(data['omitted'], 1)
        response = self.client.get(reverse('tree'), {'person': self.focal.pk, 'filter': '1', 'ancestors': '1'})
        self.assertEqual({p['id'] for p in response.context['data']['people']}, {self.parent.pk, self.focal.pk, self.partner.pk})
        response = self.client.get(reverse('tree'), {'person': self.focal.pk, 'filter': '1', 'descendants': '1'})
        self.assertEqual({p['id'] for p in response.context['data']['people']}, {self.focal.pk, self.child.pk, self.partner.pk})
        response = self.client.get(reverse('tree'), {'person': self.focal.pk, 'filter': '1'})
        self.assertEqual({p['id'] for p in response.context['data']['people']}, {self.focal.pk, self.partner.pk})
        response = self.client.get(reverse('tree'), {'scope': 'all', 'person': self.other.pk})
        self.assertEqual(len(response.context['data']['people']), 5)
        self.assertEqual(response.context['data']['foci'], [])
        self.client.post(reverse('link_person'), {'person': ''})
        self.assertFalse(UserPersonLink.objects.filter(user=self.user).exists())

    def test_multiple_foci_and_clearing_scope(self):
        self.client.force_login(self.user)
        UserPersonLink.objects.create(user=self.user, person=self.focal)
        response = self.client.get(reverse('tree_data'), {'focus': [self.focal.pk, self.other.pk], 'filter': '1'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()['foci']), {self.focal.pk, self.other.pk})
        self.assertEqual({p['id'] for p in response.json()['people']}, {self.focal.pk, self.partner.pk, self.other.pk})
        self.assertEqual(response['Cache-Control'], 'no-store')
        cleared = self.client.get(reverse('tree_data'), {'scope': 'all', 'filter': '1'}).json()
        self.assertEqual(cleared['foci'], [])
        self.assertEqual(len(cleared['people']), 5)
        self.assertEqual(self.client.get(reverse('tree_data'), {'focus': '999999'}).status_code, 404)

    def test_structured_names_and_search(self):
        self.client.force_login(self.user)
        self.assertEqual(str(self.focal), 'Alex M Person')
        self.assertEqual(str(self.partner), 'Pat Partner')
        response = self.client.get(reverse('people'), {'q': 'Charlie'})
        self.assertContains(response, 'Charlie Person')
        self.assertNotContains(response, 'Pat Partner')
        self.assertContains(self.client.get(reverse('people'), {'q': 'Charlie Person'}), 'Charlie Person')
        response = self.client.post(reverse('person_new'), {'first_name': 'New', 'middle_name': 'Q', 'last_name': 'Person', 'life_status': 'unknown'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Person.objects.filter(first_name='New', middle_name='Q', last_name='Person').exists())

    def test_person_without_birth_or_death_dates_omits_date_fields(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('person', args=[self.focal.pk]))
        self.assertNotContains(response, '<dt>Birth</dt>')
        self.assertNotContains(response, '<dt>Death</dt>')
        self.focal.birth_date = '1988'
        self.focal.save()
        response = self.client.get(reverse('person', args=[self.focal.pk]))
        self.assertContains(response, '<dt>Birth</dt>')
        self.assertContains(response, '1988')

    def test_maiden_name_and_multiple_aliases_can_be_saved_and_searched(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('person_edit', args=[self.focal.pk]), {'first_name': 'Alex', 'last_name': 'Person', 'maiden_name': 'Former', 'aliases': 'Alias One\nAlias Two', 'life_status': 'unknown'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(list(self.focal.aliases.values_list('name', flat=True)), ['Alias One', 'Alias Two'])
        self.assertContains(self.client.get(reverse('people'), {'q': 'Former'}), 'Alex Person')
        self.assertContains(self.client.get(reverse('people'), {'q': 'Alias Two'}), 'Alex Person')
        self.assertContains(self.client.get(reverse('person', args=[self.focal.pk])), 'Alias One')

    def test_json_escapes_user_supplied_names(self):
        self.client.force_login(self.user)
        Person.objects.create(first_name='</script><script>alert(1)</script>')
        response = self.client.get(reverse('tree'))
        self.assertNotContains(response, '</script><script>alert(1)</script>')
        self.assertContains(response, '\\u003C/script\\u003E')

class SeedFamilyTests(TestCase):
    def run_seed(self, payload):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.core.management import call_command

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'seed.json'
            path.write_text(json.dumps(payload), encoding='utf-8')
            call_command('seed_family', str(path), verbosity=0)

    def test_seed_records_status_and_refuses_existing_tree(self):
        from django.core.management.base import CommandError
        payload = {
            'people': [{'id': 1, 'first_name': 'One', 'life_status': 'deceased', 'aliases': ['Alias A', 'Alias B']}, {'id': 2, 'first_name': 'Two'}, {'id': 3, 'first_name': 'Three'}],
            'parentages': [{'parent': 1, 'child': 3}],
            'partnerships': [{'a': 2, 'b': 1, 'status': 'divorced'}],
        }
        self.run_seed(payload)
        self.assertEqual(Person.objects.count(), 3)
        self.assertEqual(Person.objects.get(first_name='One').life_status, 'deceased')
        self.assertEqual(Person.objects.get(first_name='One').death_date, '')
        self.assertEqual(PersonAlias.objects.filter(person_id=1).count(), 2)
        self.assertGreater(Person.objects.create(first_name='Four').pk, 3)
        self.assertEqual(Parentage.objects.get().kind, 'unknown')
        self.assertEqual(Partnership.objects.get().status, 'divorced')
        user = User.objects.create_user('seedviewer', password='a-long-test-password')
        self.client.force_login(user)
        one = Person.objects.get(first_name='One')
        self.assertContains(self.client.get(reverse('person', args=[one.pk])), 'Deceased')
        response = self.client.get(reverse('tree'))
        self.assertEqual(response.context['data']['partnerships'][0]['status'], 'Divorced')
        with self.assertRaises(CommandError):
            self.run_seed(payload)
        self.assertEqual(Person.objects.count(), 4)

    def test_invalid_seed_rolls_back_all_changes(self):
        from django.core.management.base import CommandError
        payload = {'people': [{'id': 1, 'first_name': 'One'}], 'parentages': [{'parent': 1, 'child': 2}], 'partnerships': []}
        with self.assertRaises(CommandError):
            self.run_seed(payload)
        self.assertFalse(Person.objects.exists())
