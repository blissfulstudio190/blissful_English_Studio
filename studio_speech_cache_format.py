"""Version-one private speech cache framing and atomic file replacement."""
import json
import os
from pathlib import Path
import struct
import tempfile

MAX_METADATA_BYTES = 1_000_000
MAX_AUDIO_BYTES = 12_000_000
AUDIO_TYPES = ('audio/mpeg', 'audio/wav')
# Existing entries start with a four-byte big-endian JSON length, followed by JSON and audio.
HEADER = struct.Struct('>I')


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


def replace_audio(path, meta, audio):
    """Publish a complete entry atomically while the caller holds the cache lock."""
    fd, tmp = tempfile.mkstemp(prefix='.audio-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(HEADER.pack(len(meta)))
            stream.write(meta)
            stream.write(audio)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
