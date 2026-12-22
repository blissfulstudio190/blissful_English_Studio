"""One size limit for member and teacher files, shared by every upload route."""
UPLOAD_MAX_MB = 3
UPLOAD_MAX_BYTES = UPLOAD_MAX_MB * 1024 * 1024
# Base64 text for the largest accepted file.
UPLOAD_MAX_ENCODED = 4 * ((UPLOAD_MAX_BYTES + 2) // 3)
# JSON requests also carry formatted text with inline images (up to 1.5 MB).
REQUEST_MAX_BYTES = 7 * 1024 * 1024
