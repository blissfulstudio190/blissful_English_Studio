"""Shared attachment limits and the higher ceiling for eligible Reader uploads."""
UPLOAD_MAX_MB = 3
UPLOAD_MAX_BYTES = UPLOAD_MAX_MB * 1024 * 1024
READER_FILE_MAX = 6 * 1024 * 1024


def base64_size(size):
    return 4 * ((size + 2) // 3)


UPLOAD_MAX_ENCODED = base64_size(UPLOAD_MAX_BYTES)
# JSON requests also carry formatted text with inline images (up to 1.5 MB).
REQUEST_MAX_BYTES = 7 * 1024 * 1024
