"""Local-only PDF OCR with a bounded worker process and packaged English model."""
import csv
import io
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys

from studio_media_budget import media_worker

LOG = logging.getLogger(__name__)
MAX_WORDS = 12000


def _normalize(rows, width, height):
    words = []
    for txt, left, top, right, bottom in rows:
        txt = (txt or "").strip()
        left, right = max(0, left), min(width, right)
        top, bottom = max(0, top), min(height, bottom)
        if txt and right > left and bottom > top:
            words.append({"text": txt, "x": left / width, "y": top / height,
                          "w": (right - left) / width, "h": (bottom - top) / height})
            if len(words) >= MAX_WORDS:
                break
    return words


def _cli_rows(output):
    for line in csv.DictReader(io.StringIO(output.decode("utf-8", errors="replace")), delimiter="\t"):
        if line.get("level") != "5" or not line.get("text"):
            continue
        try:
            l, t, w, h = (int(line[k]) for k in ("left", "top", "width", "height"))
        except (TypeError, ValueError, KeyError):
            continue
        yield line["text"], l, t, l + w, t + h


def recognize_words(image):
    """Return (normalized words, source). Never transmit the image externally."""
    with media_worker.lease(timeout=0.15) as acquired:
        return _recognize_words(image) if acquired else ([], "ocr_unavailable")


def _recognize_words(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    payload = buf.getvalue()
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    # Keep the original engine when present to preserve existing word ordering.
    cli = shutil.which("tesseract")
    if cli:
        try:
            result = subprocess.run([cli, "stdin", "stdout", "-l", "eng", "tsv"],
                                    input=payload, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=12, check=True, env=env)
            words = _normalize(_cli_rows(result.stdout), *image.size)
            return words, "ocr" if words else "none"
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            LOG.warning("System PDF OCR failed (%s); trying packaged engine", type(exc).__name__)
    try:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker"],
                                input=payload, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=18, check=True, env=env)
        words = _normalize(json.loads(result.stdout), *image.size)
        return words, "ocr" if words else "none"
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        LOG.warning("Packaged PDF OCR failed (%s)", type(exc).__name__)
        return [], "ocr_unavailable"


def _worker():
    from PIL import Image
    from tesserocr import PyTessBaseAPI, PSM, OEM, RIL, iterate_level

    # pip installs language data under the Python environment's share directory.
    candidates = [Path(sys.prefix) / "share" / "tessdata"]
    try:
        import tessdata
        candidates.insert(0, Path(tessdata.data_path()))
    except (ImportError, AttributeError):
        pass
    data = next((p for p in candidates if (p / "eng.traineddata").is_file()), None)
    if data is None:
        raise RuntimeError("Packaged English OCR model missing")
    image = Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("RGB")
    rows = []
    with PyTessBaseAPI(path=str(data), lang="eng", psm=PSM.AUTO, oem=OEM.LSTM_ONLY) as api:
        api.SetImage(image)
        api.Recognize()
        iterator = api.GetIterator()
        if iterator is not None:
            for word in iterate_level(iterator, RIL.WORD):
                try:
                    txt = word.GetUTF8Text(RIL.WORD)
                    box = word.BoundingBox(RIL.WORD)
                except RuntimeError:
                    continue
                if txt and box:
                    rows.append([txt, *box])
                    if len(rows) >= MAX_WORDS:
                        break
    print(json.dumps(rows, ensure_ascii=True))


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    _worker()
