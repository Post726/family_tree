import io
import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image, PngImagePlugin

from .models import Person, PersonPhoto
from .photos import crop_box, photo_path, thumbnail_path


def image_upload(format='PNG', size=(500, 300), filename='photo.png', metadata=False):
    image = Image.new('RGB', size, 'red')
    contents = io.BytesIO()
    options = {}
    if metadata and format == 'PNG':
        info = PngImagePlugin.PngInfo()
        info.add_text('private', 'sensitive metadata')
        options['pnginfo'] = info
    if metadata and format == 'JPEG':
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = 'sensitive metadata'
        options['exif'] = exif
    image.save(contents, format=format, **options)
    return SimpleUploadedFile(filename, contents.getvalue(), content_type='application/octet-stream')


class PhotoTests(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.override = override_settings(PHOTO_STORAGE_DIR=Path(self.directory.name) / 'private-photos')
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.user = User.objects.create_user('photo-user', password='long-enough-test-password')
        self.person = Person.objects.create(first_name='Photo subject')
        self.client.force_login(self.user)

    def upload(self, image):
        return self.client.post(reverse('photo_upload', args=[self.person.pk]), {'image': image})

    def test_upload_reencodes_strips_metadata_and_exposes_private_thumbnail(self):
        response = self.upload(image_upload(metadata=True, filename='not-an-image.txt'))
        photo = PersonPhoto.objects.get()
        self.assertRedirects(response, reverse('photo_crop', args=[photo.key]))
        self.assertTrue(photo.is_primary)
        self.assertEqual(photo.extension, 'png')
        self.assertNotIn('not-an-image', photo_path(photo.key, photo.extension).name)
        with Image.open(photo_path(photo.key, photo.extension)) as full:
            self.assertEqual(full.size, (500, 300))
            self.assertNotIn('private', full.info)
        full_response = self.client.get(reverse('photo_file', args=[photo.key]))
        self.assertEqual(full_response.status_code, 200)
        with Image.open(io.BytesIO(b''.join(full_response.streaming_content))) as served:
            self.assertEqual(served.size, (500, 300))
        full_response.close()
        response = self.client.get(reverse('photo_thumbnail', args=[photo.key]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        with Image.open(io.BytesIO(b''.join(response.streaming_content))) as thumbnail:
            self.assertEqual(thumbnail.size, (256, 256))
            self.assertEqual(thumbnail.getpixel((0, 0))[3], 0)
            self.assertEqual(thumbnail.getpixel((128, 128))[3], 255)
        response.close()
        self.assertTrue(thumbnail_path(photo).exists())
        tree = self.client.get(reverse('tree_data')).json()
        self.assertEqual(tree['people'][0]['thumbnail'], reverse('photo_thumbnail', args=[photo.key]))

    def test_jpeg_exif_is_removed_and_orientation_applied(self):
        self.assertEqual(self.upload(image_upload('JPEG', size=(400, 200), filename='image.jpg', metadata=True)).status_code, 302)
        photo = PersonPhoto.objects.get()
        with Image.open(photo_path(photo.key, photo.extension)) as image:
            self.assertEqual(image.size, (200, 400))
            self.assertFalse(image.getexif())

    def test_rejects_malformed_unsupported_and_oversized_images(self):
        for name, content in [('fake.png', b'not an image'), ('graphic.svg', b'<svg xmlns="http://www.w3.org/2000/svg"/>')]:
            response = self.upload(SimpleUploadedFile(name, content, content_type='image/png'))
            self.assertEqual(response.status_code, 400)
        with override_settings(PHOTO_MAX_PIXELS=10):
            self.assertEqual(self.upload(image_upload(size=(10, 10))).status_code, 400)
        with override_settings(PHOTO_MAX_UPLOAD_BYTES=100):
            response = self.upload(SimpleUploadedFile('large.png', b'x' * 101, content_type='image/png'))
            self.assertEqual(response.status_code, 413)
        frame = Image.new('RGBA', (8, 8), 'blue')
        animation = io.BytesIO()
        frame.save(animation, format='PNG', save_all=True, append_images=[Image.new('RGBA', (8, 8), 'red')], duration=100, loop=0)
        self.assertEqual(self.upload(SimpleUploadedFile('animated.png', animation.getvalue(), content_type='image/png')).status_code, 400)
        self.assertFalse(PersonPhoto.objects.exists())

    def test_files_and_mutations_require_active_account(self):
        self.upload(image_upload())
        photo = PersonPhoto.objects.get()
        urls = [reverse('photo_file', args=[photo.key]), reverse('photo_thumbnail', args=[photo.key]), reverse('photo_delete', args=[photo.key]), reverse('photo_crop', args=[photo.key])]
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_primary', args=[photo.key])).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_crop', args=[photo.key]), {'crop_x': '0.5', 'crop_y': '0.5', 'crop_zoom': '2'}).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_upload', args=[self.person.pk]), {'image': image_upload()}).status_code, 302)
        self.user.is_active = False
        self.user.save()
        self.client.force_login(self.user)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_primary', args=[photo.key])).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_crop', args=[photo.key]), {'crop_x': '0.5', 'crop_y': '0.5', 'crop_zoom': '2'}).status_code, 302)
        self.assertEqual(self.client.post(reverse('photo_upload', args=[self.person.pk]), {'image': image_upload()}).status_code, 302)

    def test_upload_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse('photo_upload', args=[self.person.pk]), {'image': image_upload()})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(PersonPhoto.objects.exists())

    def test_crop_requires_csrf_token(self):
        self.upload(image_upload())
        photo = PersonPhoto.objects.get()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse('photo_crop', args=[photo.key]), {'crop_x': '0.8', 'crop_y': '0.5', 'crop_zoom': '2'})
        self.assertEqual(response.status_code, 403)
        photo.refresh_from_db()
        self.assertEqual(float(photo.crop_x), 0.5)

    def test_primary_selection_and_confirmed_deletion(self):
        self.upload(image_upload())
        first = PersonPhoto.objects.get()
        self.upload(image_upload('JPEG', filename='second.jpg'))
        second = PersonPhoto.objects.exclude(pk=first.pk).get()
        self.assertFalse(second.is_primary)
        self.assertEqual(self.client.get(reverse('photo_primary', args=[second.key])).status_code, 405)
        self.client.post(reverse('photo_primary', args=[second.key]))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertFalse(first.is_primary)
        self.assertTrue(second.is_primary)
        self.assertEqual(self.client.get(reverse('tree_data')).json()['people'][0]['thumbnail'], reverse('photo_thumbnail', args=[second.key]))
        thumb_response = self.client.get(reverse('photo_thumbnail', args=[second.key]))
        thumb_response.close()
        paths = [photo_path(second.key, second.extension), thumbnail_path(second)]
        self.assertEqual(self.client.get(reverse('photo_delete', args=[second.key])).status_code, 200)
        self.assertTrue(all(path.exists() for path in paths))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('photo_delete', args=[second.key]))
        self.assertTrue(all(not path.exists() for path in paths))
        first.refresh_from_db()
        self.assertTrue(first.is_primary)

    def test_rolled_back_deletion_keeps_photo_files(self):
        from django.db import transaction
        self.upload(image_upload())
        photo = PersonPhoto.objects.get()
        path = photo_path(photo.key, photo.extension)
        try:
            with transaction.atomic():
                photo.delete()
                raise RuntimeError('rollback')
        except RuntimeError:
            pass
        self.assertTrue(PersonPhoto.objects.filter(key=photo.key).exists())
        self.assertTrue(path.exists())

    def test_failed_database_save_cleans_up_written_files(self):
        from unittest.mock import patch
        with patch.object(PersonPhoto, 'save', side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):
                self.upload(image_upload())
        self.assertFalse(PersonPhoto.objects.exists())
        photo_directory = Path(self.directory.name) / 'private-photos'
        self.assertEqual(list(photo_directory.iterdir()), [])

    def test_person_deletion_removes_all_photo_files(self):
        self.upload(image_upload())
        photo = PersonPhoto.objects.get()
        thumb_response = self.client.get(reverse('photo_thumbnail', args=[photo.key]))
        thumb_response.close()
        paths = [photo_path(photo.key, photo.extension), thumbnail_path(photo)]
        self.assertContains(self.client.get(reverse('person_delete', args=[self.person.pk])), 'photos and thumbnails')
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('person_delete', args=[self.person.pk]))
        self.assertFalse(PersonPhoto.objects.exists())
        self.assertTrue(all(not path.exists() for path in paths))

    def test_crop_coordinates_and_zoom_change_thumbnail_without_altering_photo(self):
        source = Image.new('RGB', (400, 200), 'red')
        for x in range(200, 400):
            for y in range(200):
                source.putpixel((x, y), (0, 0, 255))
        contents = io.BytesIO()
        source.save(contents, format='PNG')
        self.upload(SimpleUploadedFile('photo.png', contents.getvalue(), content_type='image/png'))
        photo = PersonPhoto.objects.get()
        original = photo_path(photo.key, photo.extension).read_bytes()
        self.assertEqual(crop_box(400, 200, .25, .5, 2), (50, 50, 150, 150))
        for x, expected in [('0.250', (255, 0, 0)), ('0.750', (0, 0, 255))]:
            response = self.client.post(reverse('photo_crop', args=[photo.key]), {'crop_x': x, 'crop_y': '0.500', 'crop_zoom': '2.00'})
            self.assertRedirects(response, reverse('person', args=[photo.person_id]))
            thumb = self.client.get(reverse('photo_thumbnail', args=[photo.key]))
            with Image.open(io.BytesIO(b''.join(thumb.streaming_content))) as image:
                self.assertEqual(image.getpixel((128, 128))[:3], expected)
                self.assertEqual(image.getpixel((0, 0))[3], 0)
            thumb.close()
        self.assertEqual(photo_path(photo.key, photo.extension).read_bytes(), original)

    def test_crop_validation_rejects_invalid_values(self):
        self.upload(image_upload())
        photo = PersonPhoto.objects.get()
        for value in ['5', '-1', 'NaN']:
            response = self.client.post(reverse('photo_crop', args=[photo.key]), {'crop_x': '0.5', 'crop_y': '0.5', 'crop_zoom': value})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context['form'].errors)
        photo.refresh_from_db()
        self.assertEqual(float(photo.crop_zoom), 1.0)

    def test_old_thumbnail_is_preserved_until_photo_deletion(self):
        self.upload(image_upload('JPEG', filename='photo.jpg'))
        photo = PersonPhoto.objects.get()
        legacy = photo_path(photo.key, photo.extension, True)
        legacy.write_bytes(b'legacy thumbnail')
        response = self.client.get(reverse('photo_thumbnail', args=[photo.key]))
        self.assertEqual(response['Content-Type'], 'image/png')
        response.close()
        self.assertEqual(legacy.read_bytes(), b'legacy thumbnail')
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('photo_delete', args=[photo.key]))
        self.assertFalse(legacy.exists())
