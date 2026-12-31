"""Turn twelve public-domain paintings into the places a Greenhouse can stand in.

The pictures are Open Access (CC0) photographs from The Metropolitan Museum of Art:
https://storage.googleapis.com/gcs-public-data--met/<number>/0.jpg saved as <number>.jpg in ORIGINALS_DIR.

    python scripts/paint-greenhouse-places.py ORIGINALS_DIR
    python scripts/paint-greenhouse-pots.py                  the small pictures of the picker
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ART = Path(__file__).resolve().parents[1] / 'static/garden'
# Museum number, then left, top and right of the crop as shares of the photograph. The height follows from 8:5.
PLACES = {
    'sea': (437136, .10, .20, .97),       # Monet, Regatta at Sainte-Adresse
    'harbor': (437427, .03, .04, .97),    # Renoir, The Bay of Naples
    'venice': (437129, .03, .06, .97),    # Monet, The Doge's Palace Seen from San Giorgio Maggiore
    'paris': (437310, .04, .05, .96),     # Pissarro, The Boulevard Montmartre on a Winter Morning
    'village': (437111, .03, .03, .97),   # Monet, Vétheuil in Summer
    'lilies': (437127, .05, .20, .95),    # Monet, Bridge over a Pond of Water Lilies
    'flowers': (437138, .04, .05, .96),   # Monet, Île aux Fleurs near Vétheuil
    'wheat': (436535, .04, .17, .96),     # Van Gogh, Wheat Field with Cypresses
    'orchard': (437106, .03, .03, .97),   # Monet, Spring (Fruit Trees in Bloom)
    'palms': (437117, .04, .05, .96),     # Monet, Palm Trees at Bordighera
    'mountain': (437118, .04, .05, .96),  # Monet, The Valley of the Nervia
    'snow': (437122, .03, .12, .97),      # Monet, Haystacks (Effect of Snow and Sun)
}


def place(photograph, left, top, right, soft, pale):
    w, h = photograph.size
    tall = (right - left) * w * 750 / 1200
    top = min(top * h, h * .97 - tall)
    art = photograph.crop((round(left * w), round(top), round(right * w), round(top + tall))).resize((1200, 750), Image.LANCZOS)
    # Softer and paler than the canvas: the plants stay the clearest thing, and the place can still be told.
    art = np.asarray(art.filter(ImageFilter.GaussianBlur(soft)), np.float32) / 255
    grey = art.mean(2, keepdims=True)
    art = (grey + (art - grey) * .9) * (1 - pale) + np.float32([1, .99, .97]) * pale
    return Image.fromarray((art.clip(0, 1) * 255).round().astype(np.uint8))


if __name__ == '__main__':
    for name, (number, *crop) in PLACES.items():
        with Image.open(Path(sys.argv[1]) / f'{number}.jpg') as photograph:
            busy = name in ('paris', 'lilies')
            place(photograph.convert('RGB'), *crop, 3.4 if busy else 2.6, .36 if busy else .28).save(
                ART / f'greenhouse-sky-place-{name}.webp', quality=78, method=6)
