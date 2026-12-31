from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload


class PhotoSizeLimitHandler(FileUploadHandler):
    """Reject file data before the standard handlers can spool oversized uploads."""

    def __init__(self, request=None):
        super().__init__(request)
        self.total = 0

    def receive_data_chunk(self, raw_data, start):
        self.total += len(raw_data)
        if self.total > settings.PHOTO_MAX_UPLOAD_BYTES:
            self.request.photo_upload_too_large = True
            raise StopUpload(connection_reset=False)
        return raw_data

    def file_complete(self, file_size):
        return None
