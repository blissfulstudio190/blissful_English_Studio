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
import time

from studio_speech_cache_format import (
    HEADER, MAX_AUDIO_BYTES, MAX_METADATA_BYTES, cache_metadata, read_audio_file, replace_audio,
)

TTL = 30 * 86400
MAX_BYTES = 200 * 1024 * 1024
MIN_FREE = 200 * 1024 * 1024


class SpeechCacheBusy(RuntimeError):
    pass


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

        def fits():
            return total + needed <= MAX_BYTES and shutil.disk_usage(self.root).free >= MIN_FREE + needed

        for _, path, size in sorted(entries):
            if fits():
                return True
            path.unlink(missing_ok=True)
            total -= size
        return fits()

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
        replace_audio(path, meta, audio)
        return True

    def delete_owner(self, owner):
        for path in self.root.glob(self.prefix(owner) + '-*.audio'):
            path.unlink(missing_ok=True)


from studio_media_budget import media_worker


def compress_speech(raw):
    with media_worker.lease() as acquired:
        return _compress_speech(raw) if acquired else (raw, 'audio/wav')


def _compress_speech(raw):
    try:
        import imageio_ffmpeg
        result = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
             '-threads', '1', '-f', 'wav', '-i', 'pipe:0', '-map_metadata', '-1', '-ac', '1',
             '-threads', '1', '-codec:a', 'libmp3lame', '-b:a', '48k', '-f', 'mp3', 'pipe:1'],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=True)
        if result.stdout and len(result.stdout) < len(raw):
            return result.stdout, 'audio/mpeg'
    except (ImportError, OSError, subprocess.SubprocessError, RuntimeError):
        pass
    return raw, 'audio/wav'
