"""Build locally hosted excerpts of reviewed public-domain Musopen recordings.

Run manually from the repository root with ffmpeg installed. Review both the
composition and performance rights before adding a source. Never accept user URLs.
"""
from array import array
from hashlib import sha256
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

SOURCES = {
    'variation1': (
        'https://upload.wikimedia.org/wikipedia/commons/0/08/Bach%2C_J_S_-_Goldberg_Variations%2C_BWV988_-_02._Variation_1_%28Shelley_Katz%29.flac',
        '048037b577df7d534281d68a9d458e9b87d870034e640deac2372752d77975a7'),
    'variation25': (
        'https://upload.wikimedia.org/wikipedia/commons/d/df/Bach%2C_J_S_-_Goldberg_Variations%2C_BWV988_-_26._Variation_25_%28Shelley_Katz%29.flac',
        'ddba7e33945dbc8804df4c2c93d7238e0d6ad978aa751b4cddb938b530c86fc2'),
    'spring': (
        'https://upload.wikimedia.org/wikipedia/commons/1/18/The_Modena_Chamber_Orchestra_-_Vivaldi%27s_Spring%2C_RV_269_-_I._Allegro.ogg',
        'be981b99147f3521362f008a48311b008dac5dbd9727d9d818f07e0ed9e3bd91'),
    'winter': (
        'https://upload.wikimedia.org/wikipedia/commons/8/8b/The_Modena_Chamber_Orchestra_-_Vivaldi%27s_Winter%2C_RV_297_-_II._Largo.ogg',
        '963f0a4b7c10da711bd44fc9d0704da8aa6d8b2545e07bb1505b7012cc1890f7'),
}


def waveform(path):
    decoded = run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-f', 's16le', '-'],
                  capture_output=True, check=True)
    samples = array('h', decoded.stdout)
    step = len(samples) // 76
    levels = [sum(v*v for v in samples[i*step:(i+1)*step]) ** .5 for i in range(76)]
    peak = max(levels)
    return ''.join(format(round(v*15/peak), 'x') for v in levels)


def build(name, url, checksum):
    request = Request(url, headers={'User-Agent': 'BlissfulStudioJournalCatalog/1.0 (https://github.com/blissfulstudio190/blissful_English_Studio)'})
    with urlopen(request, timeout=45) as response:
        data = response.read(24*1024*1024)
    if sha256(data).hexdigest() != checksum:
        raise ValueError('Recording changed. Recheck source and rights before importing.')
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / 'recording'
        source.write_bytes(data)
        output = Path(tmp) / 'excerpt.mp3'
        run(['ffmpeg', '-v', 'error', '-i', source, '-map_metadata', '-1', '-vn',
             '-t', '45', '-af', 'loudnorm=I=-19:TP=-2,afade=t=out:st=43:d=2',
             '-ar', '44100', '-ac', '2', '-b:a', '112k', output], check=True)
        print(name, waveform(output))
        (Path('static/journal') / (name + '.mp3')).write_bytes(output.read_bytes())


if __name__ == '__main__':
    for track, args in SOURCES.items():
        build(track, *args)
