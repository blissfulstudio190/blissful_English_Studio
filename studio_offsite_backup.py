"""Keep an encrypted copy of the daily backup with a different company.

Works with S3-compatible storage. The file is encrypted before it leaves the server, and it
is read in bounded pieces. Compressible copies use an anonymous temporary file;
older uncompressed copies remain restorable with this script.

Restore on any computer with Python and `cryptography`:
  OFFSITE_BACKUP_PASSPHRASE=... python studio_offsite_backup.py copy.enc restored.sqlite3
"""
import gzip
import hashlib
import hmac
import http.client
import os
import sys
import shutil
import tempfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

MAGIC = b'BLISSBK1'
COMPRESSED_MAGIC = b'BLISSBK2'
CHUNK = 1024 * 1024
TAG = 16
SETTINGS = ('OFFSITE_BACKUP_URL', 'OFFSITE_BACKUP_KEY_ID', 'OFFSITE_BACKUP_SECRET', 'OFFSITE_BACKUP_PASSPHRASE')


def setting(name):
    return os.environ.get(name, '').strip()


def enabled():
    return all(map(setting, SETTINGS))


def cipher(passphrase, salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(passphrase) < 20:
        raise ValueError('Use an OFFSITE_BACKUP_PASSPHRASE of at least 20 characters.')
    return AESGCM(hashlib.scrypt(passphrase.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32))


def nonce(index, last):
    # The salt gives every file its own key, so counting pieces never repeats a nonce.
    # The last piece is marked, so a shortened copy cannot pass as a whole one.
    return index.to_bytes(11, 'big') + bytes([last])


def encrypted_size(size):
    return len(MAGIC) + 16 + size + TAG * max(1, -(-size // CHUNK))


def encrypt(source, passphrase, *, magic=MAGIC):
    salt = os.urandom(16)
    box = cipher(passphrase, salt)
    yield magic + salt
    index, piece = 0, source.read(CHUNK)
    while True:
        following = source.read(CHUNK)
        yield box.encrypt(nonce(index, not following), piece, magic)
        if not following:
            return
        index, piece = index + 1, following


def decrypt(source, passphrase):
    """Read both original BLISSBK1 and compressed BLISSBK2 encrypted backups."""
    head = source.read(len(MAGIC) + 16)
    magic = head[:len(MAGIC)]
    if magic not in (MAGIC, COMPRESSED_MAGIC) or len(head) != len(MAGIC) + 16:
        raise ValueError('Not a Blissful Studio outside backup.')
    box = cipher(passphrase, head[len(MAGIC):])
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if magic == COMPRESSED_MAGIC else None
    index, piece = 0, source.read(CHUNK + TAG)
    while True:
        following = source.read(CHUNK + TAG)
        plain = box.decrypt(nonce(index, not following), piece, magic)
        if decoder is None:
            yield plain
        else:
            # Limit each decompressed piece, including highly compressible databases.
            while plain:
                yield decoder.decompress(plain, CHUNK)
                plain = decoder.unconsumed_tail
            if decoder.unused_data:
                raise ValueError('Unexpected data after compressed backup.')
        if not following:
            if decoder is not None and not decoder.eof:
                raise ValueError('Incomplete compressed backup.')
            return
        index, piece = index + 1, following


def signed_headers(method, url, region, key_id, secret, current):
    """AWS Signature Version 4. The body travels over HTTPS and carries its own encryption tags."""
    stamp = current.strftime('%Y%m%dT%H%M%SZ')
    scope = f'{stamp[:8]}/{region}/s3/aws4_request'
    headers = {'host': url.netloc, 'x-amz-content-sha256': 'UNSIGNED-PAYLOAD', 'x-amz-date': stamp}
    names = ';'.join(headers)
    canonical = '\n'.join([method, url.path, '', *(f'{k}:{v}' for k, v in headers.items()), '', names, 'UNSIGNED-PAYLOAD'])
    text = '\n'.join(['AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = ('AWS4' + secret).encode()
    for part in scope.split('/'):
        key = hmac.digest(key, part.encode(), 'sha256')
    signature = hmac.new(key, text.encode(), 'sha256').hexdigest()
    return {**headers, 'Authorization': f'AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={names}, Signature={signature}'}


def copy_names(day):
    """Seven daily copies replace one another. The first copy of each month stays."""
    return f'daily-{day.isoweekday()}.sqlite3.enc', f'month-{day:%Y-%m}.sqlite3.enc'


def upload(path, day, *, connect=http.client.HTTPSConnection):
    """Send today's copies and confirm that each arrived whole."""
    base = urlsplit(setting('OFFSITE_BACKUP_URL').rstrip('/'))
    if base.scheme != 'https' or not base.hostname or base.query or base.username or not base.path.strip('/'):
        raise ValueError('OFFSITE_BACKUP_URL must look like https://storage-address/bucket-name')
    region = setting('OFFSITE_BACKUP_REGION') or 'auto'
    original_size = os.path.getsize(path)
    size = encrypted_size(original_size)

    def call(method, name, body=None, missing=False):
        url = base._replace(path=quote(base.path + '/' + name))
        headers = signed_headers(method, url, region, setting('OFFSITE_BACKUP_KEY_ID'),
                                 setting('OFFSITE_BACKUP_SECRET'), datetime.now(timezone.utc))
        if body is not None:
            headers.update({'Content-Length': str(size), 'Content-Type': 'application/octet-stream'})
        connection = connect(url.netloc, timeout=30)
        try:
            connection.request(method, url.path, body=body, headers=headers)
            response = connection.getresponse()
            response.read(4096)
            if missing and response.status == 404:
                return None
            if response.status != 200:
                raise OSError(f'Outside backup storage answered HTTP {response.status}')
            return response
        finally:
            connection.close()

    daily, monthly = copy_names(day)
    # Use an anonymous private temporary file to know the exact encrypted
    # Content-Length before the PUT. Never remove or modify the retained snapshot.
    # If local compression fails or does not save space, use the proven v1 format.
    with open(path, 'rb') as original:
        compressed = None
        try:
            try:
                compressed = tempfile.TemporaryFile(mode='w+b')
                with gzip.GzipFile(fileobj=compressed, mode='wb', compresslevel=3, mtime=0) as output:
                    shutil.copyfileobj(original, output, length=CHUNK)
                compressed_size = compressed.tell()
            except OSError:
                compressed_size = original_size
            use_compressed = compressed is not None and compressed_size < original_size
            source = compressed if use_compressed else original
            magic = COMPRESSED_MAGIC if use_compressed else MAGIC
            size = encrypted_size(compressed_size if use_compressed else original_size)
            for name in (daily, monthly):
                if name == monthly and call('HEAD', name, missing=True):
                    continue
                source.seek(0)
                call('PUT', name, encrypt(source, setting('OFFSITE_BACKUP_PASSPHRASE'), magic=magic))
                if call('HEAD', name).getheader('Content-Length') != str(size):
                    raise OSError('Outside backup copy has the wrong size')
        finally:
            if compressed is not None:
                compressed.close()


def restore(source, target):
    target = Path(target)
    with open(source, 'rb') as sealed, open(target, 'xb') as out:
        try:
            for piece in decrypt(sealed, setting('OFFSITE_BACKUP_PASSPHRASE')):
                out.write(piece)
        except BaseException:
            target.unlink(missing_ok=True)
            raise


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    restore(*sys.argv[1:])
    print('Restored', sys.argv[2])
