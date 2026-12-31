import io
import os
import tempfile
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, ImageChops, ImageDraw, ImageOps, UnidentifiedImageError


def photo_path(key, extension, thumbnail=False):
    if extension not in ('jpg', 'png'):
        raise ValueError('Invalid photo format')
    name = str(uuid.UUID(str(key))) + ('-thumb' if thumbnail else '') + '.' + extension
    return settings.PHOTO_STORAGE_DIR / name


def prepare_photo(upload):
    if upload.size > settings.PHOTO_MAX_UPLOAD_BYTES:
        raise ValidationError('The photo must be no larger than 5 MB.')
    try:
        raw = upload.read(settings.PHOTO_MAX_UPLOAD_BYTES + 1)
        if len(raw) > settings.PHOTO_MAX_UPLOAD_BYTES:
            raise ValidationError('The photo must be no larger than 5 MB.')
        with Image.open(io.BytesIO(raw), formats=('JPEG', 'PNG')) as source:
            if source.width * source.height > settings.PHOTO_MAX_PIXELS:
                raise ValidationError('The photo has too many pixels (maximum 20 megapixels).')
            if getattr(source, 'n_frames', 1) != 1:
                raise ValidationError('Animated images are not supported.')
            source_format = source.format
            source.verify()
        with Image.open(io.BytesIO(raw), formats=('JPEG', 'PNG')) as source:
            source.load()
            oriented = ImageOps.exif_transpose(source)
            extension = 'jpg' if source_format == 'JPEG' else 'png'
            image = oriented.convert('RGB' if extension == 'jpg' else 'RGBA')
            image.info.clear()
            full = io.BytesIO()
            options = {'quality': 90, 'optimize': True} if extension == 'jpg' else {'optimize': True}
            image.save(full, format='JPEG' if extension == 'jpg' else 'PNG', **options)
            return extension, full.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError('Upload a valid, non-animated JPEG or PNG image.') from exc


def write_photo_files(key, extension, full):
    settings.PHOTO_STORAGE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    written = []
    try:
        for path, content in ((photo_path(key, extension), full),):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
            written.append(path)
            with os.fdopen(fd, 'wb') as output:
                output.write(content)
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise


def delete_photo_files(key, extension):
    for thumbnail in (False, True):
        photo_path(key, extension, thumbnail).unlink(missing_ok=True)
    prefix = str(uuid.UUID(str(key)))
    for path in settings.PHOTO_STORAGE_DIR.glob(f'{prefix}-crop-*.png'):
        path.unlink(missing_ok=True)


def thumbnail_path(photo):
    """Use crop values in the cache key so database updates never serve an old crop."""
    x, y, zoom = photo.crop_x, photo.crop_y, photo.crop_zoom
    if not (0 <= x <= 1 and 0 <= y <= 1 and 1 <= zoom <= 4):
        raise ValueError('Invalid thumbnail framing')
    name = f'{uuid.UUID(str(photo.key))}-crop-{int(x * 1000)}-{int(y * 1000)}-{int(zoom * 100)}.png'
    return settings.PHOTO_STORAGE_DIR / name


def crop_box(width, height, crop_x, crop_y, zoom):
    side = min(width, height) / float(zoom)
    left = max(0.0, min(width - side, float(crop_x) * width - side / 2))
    top = max(0.0, min(height - side, float(crop_y) * height - side / 2))
    return left, top, left + side, top + side


def ensure_thumbnail(photo):
    path = thumbnail_path(photo)
    if path.is_file():
        return path
    with Image.open(photo_path(photo.key, photo.extension), formats=('JPEG', 'PNG')) as source:
        if source.width * source.height > settings.PHOTO_MAX_PIXELS:
            raise ValueError('Image is too large')
        source.load()
        image = source.convert('RGBA').resize((256, 256), Image.Resampling.LANCZOS, box=crop_box(source.width, source.height, photo.crop_x, photo.crop_y, photo.crop_zoom))
        mask = Image.new('L', (1024, 1024), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 1023, 1023), fill=255)
        mask = mask.resize((256, 256), Image.Resampling.LANCZOS)
        image.putalpha(ImageChops.multiply(image.getchannel('A'), mask))
        encoded = io.BytesIO()
        image.save(encoded, format='PNG', optimize=True)
    settings.PHOTO_STORAGE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix='.thumbnail-', suffix='.tmp', dir=settings.PHOTO_STORAGE_DIR)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(encoded.getvalue())
        try:
            os.replace(temp_name, path)
        except OSError:
            if not path.is_file():
                raise
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    return path
