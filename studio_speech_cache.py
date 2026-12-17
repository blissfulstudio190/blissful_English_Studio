"""Private, bounded, non-backed-up speech cache. No original text is stored."""
from contextlib import contextmanager
from pathlib import Path
import fcntl
import hashlib
import hmac
import json
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import time

TTL = 30 * 86400
MAX_BYTES = 200 * 1024 * 1024
MIN_FREE = 200 * 1024 * 1024
MAX_METADATA_BYTES = 1_000_000
MAX_AUDIO_BYTES = 12_000_000
AUDIO_TYPES = ('audio/mpeg', 'audio/wav')
HEADER = struct.Struct('>I')


class SpeechCacheBusy(RuntimeError):
    pass


def cache_metadata(words, mime):
    if mime not in AUDIO_TYPES or not isinstance(words, list):
        raise ValueError('Invalid cache metadata')
    return json.dumps({'words': words, 'mime': mime}, separators=(',', ':')).encode()


def read_audio_file(stream):
    length = HEADER.unpack(stream.read(HEADER.size))[0]
    if length > MAX_METADATA_BYTES:
        raise ValueError('Invalid cache metadata')
    data = json.loads(stream.read(length))
    audio = stream.read(MAX_AUDIO_BYTES + 1)
    if not isinstance(data, dict) or not isinstance(data.get('words'), list):
        raise ValueError('Invalid cache metadata')
    if not audio or len(audio) > MAX_AUDIO_BYTES or data.get('mime') not in AUDIO_TYPES:
        raise ValueError('Invalid cache audio')
    return audio, data['words'], data['mime']


class SpeechCache:
    def __init__(self, db_path, secret):
        self.root = Path(db_path).resolve().parent / 'private-speech-cache'
        self.secret = secret.encode()
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.is_symlink():
            raise OSError('Unsafe speech cache')

    def prefix(self, owner):
        return hmac.new(self.secret, ('owner:' + owner).encode(), hashlib.sha256).hexdigest()

    def path(self, owner, text, options):
        key = hmac.new(self.secret, json.dumps(['tts-v1', text, list(options)], ensure_ascii=False).encode(),
                       hashlib.sha256).hexdigest()
        return self.root / (self.prefix(owner) + '-' + key + '.audio')

    @contextmanager
    def lock(self):
        with open(self.root / '.lock', 'a+b') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SpeechCacheBusy('음성 처리 중입니다. 잠시 후 다시 눌러 주세요.')
            yield

    def live_entries(self, now):
        """Collect size and age in one metadata read per file, ignoring symlinks."""
        for path in self.root.glob('*.audio'):
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                if now - info.st_mtime >= TTL:
                    path.unlink(missing_ok=True)
                else:
                    yield info.st_mtime, path, info.st_size
            except FileNotFoundError:
                # Account withdrawal can concurrently remove its own audio.
                continue

    def prune(self, needed=0):
        entries = list(self.live_entries(time.time()))
        total = sum(size for _, _, size in entries)
        free = shutil.disk_usage(self.root).free
        for _, path, size in sorted(entries):
            if total + needed <= MAX_BYTES and free >= MIN_FREE + needed:
                break
            path.unlink(missing_ok=True)
            total -= size
            free = shutil.disk_usage(self.root).free
        return total + needed <= MAX_BYTES and free >= MIN_FREE + needed

    def read(self, path):
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                return None
            if time.time() - info.st_mtime >= TTL:
                path.unlink(missing_ok=True)
                return None
            with path.open('rb') as stream:
                result = read_audio_file(stream)
            os.utime(path, None)
            return result
        except FileNotFoundError:
            return None
        except (OSError, ValueError, struct.error, TypeError):
            path.unlink(missing_ok=True)
            return None

    def store(self, path, audio, words, mime):
        meta = cache_metadata(words, mime)
        if len(meta) > MAX_METADATA_BYTES or not 0 < len(audio) <= MAX_AUDIO_BYTES:
            return False
        size = HEADER.size + len(meta) + len(audio)
        if not self.prune(size):
            return False
        fd, tmp = tempfile.mkstemp(prefix='.audio-', dir=self.root)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(HEADER.pack(len(meta)))
                stream.write(meta)
                stream.write(audio)
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return True

    def delete_owner(self, owner):
        for path in self.root.glob(self.prefix(owner) + '-*.audio'):
            path.unlink(missing_ok=True)


def compress_speech(raw):
    try:
        import imageio_ffmpeg
        result = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
             '-f', 'wav', '-i', 'pipe:0', '-map_metadata', '-1', '-ac', '1',
             '-codec:a', 'libmp3lame', '-b:a', '48k', '-f', 'mp3', 'pipe:1'],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=True)
        if result.stdout and len(result.stdout) < len(raw):
            return result.stdout, 'audio/mpeg'
    except (ImportError, OSError, subprocess.SubprocessError, RuntimeError):
        pass
    return raw, 'audio/wav'
