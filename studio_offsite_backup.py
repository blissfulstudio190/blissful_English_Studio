"""Keep an encrypted copy of the daily backup with a different company.

Works with S3-compatible storage. The file is encrypted before it leaves the server, and it
is read in small pieces, so its size does not matter to memory or disk space.

Restore on any computer with Python and `cryptography`:
  OFFSITE_BACKUP_PASSPHRASE=... python studio_offsite_backup.py copy.enc restored.sqlite3
"""
import hashlib
import hmac
import http.client
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

MAGIC = b'BLISSBK1'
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


def encrypt(source, passphrase):
    salt = os.urandom(16)
    box = cipher(passphrase, salt)
    yield MAGIC + salt
    index, piece = 0, source.read(CHUNK)
    while True:
        following = source.read(CHUNK)
        yield box.encrypt(nonce(index, not following), piece, MAGIC)
        if not following:
            return
        index, piece = index + 1, following


def decrypt(source, passphrase):
    head = source.read(len(MAGIC) + 16)
    if head[:len(MAGIC)] != MAGIC or len(head) != len(MAGIC) + 16:
        raise ValueError('Not a Blissful Studio outside backup.')
    box = cipher(passphrase, head[len(MAGIC):])
    index, piece = 0, source.read(CHUNK + TAG)
    while True:
        following = source.read(CHUNK + TAG)
        yield box.decrypt(nonce(index, not following), piece, MAGIC)
        if not following:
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
    size = encrypted_size(os.path.getsize(path))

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
    for name in (daily, monthly):
        if name == monthly and call('HEAD', name, missing=True):
            continue
        with open(path, 'rb') as source:
            call('PUT', name, encrypt(source, setting('OFFSITE_BACKUP_PASSPHRASE')))
        if call('HEAD', name).getheader('Content-Length') != str(size):
            raise OSError('Outside backup copy has the wrong size')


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
