from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from .models import Person, Parentage, Partnership, validate_partial_date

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
            env.update(SECRET_KEY_FILE=str(key_file), DATA_DIR=temp, SECRET_KEY='ignored-old-setting' * 4)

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
        self.a = Person.objects.create(name='A')
        self.b = Person.objects.create(name='B')
        self.c = Person.objects.create(name='C')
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
        self.person = Person.objects.create(name='Private')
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
