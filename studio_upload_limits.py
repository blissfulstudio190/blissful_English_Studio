"""Shared attachment limits and the higher ceiling for eligible Reader uploads."""
UPLOAD_MAX_MB = 3
UPLOAD_MAX_BYTES = UPLOAD_MAX_MB * 1024 * 1024
READER_FILE_MAX = 6 * 1024 * 1024
STANDARD_READER_CHARS = 100_000
# Compressed PDFs can refer to the same stream on thousands of pages.
# Bound the expanded payload in memory independently of membership.
READER_TEXT_BYTES = 24 * 1024 * 1024


def check_reader_text(length, limit=STANDARD_READER_CHARS):
    if limit is not None and length > limit:
        raise ValueError('글자 수가 10만 자를 넘는 문서예요. 파일을 나눠 주세요.')


def check_reader_payload(size):
    if size > READER_TEXT_BYTES:
        raise ValueError('압축을 푼 문서 데이터가 너무 커요. 파일을 나눠 주세요.')


def base64_size(size):
    return 4 * ((size + 2) // 3)


UPLOAD_MAX_ENCODED = base64_size(UPLOAD_MAX_BYTES)
# JSON requests also carry formatted text with inline images (up to 1.5 MB).
REQUEST_MAX_BYTES = 7 * 1024 * 1024
