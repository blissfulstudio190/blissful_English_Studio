"""Compare calendar serialization on synthetic rows. Pass a checkout directory to measure that revision."""
import gc
import hashlib
import importlib.util
from pathlib import Path
from statistics import median
import sys
from timeit import repeat
import tracemalloc

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('calendar_benchmark_target', root / 'studio_calendar_feed.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
rows = [dict(id=str(i), date='2026-12-15', start='09:00', end='09:25', created=1, modified=2,
             revision=1, status='cancelled' if i % 7 == 0 else 'paid') for i in range(2000)]


def render():
    return module.render_calendar_feed(iter(rows))


elapsed = median(repeat(render, number=1, repeat=9))
gc.collect()
tracemalloc.start()
result = render()
_, peak = tracemalloc.get_traced_memory()
tracemalloc.stop()
print(f'{len(rows)} events, {len(result.encode())} bytes, SHA-256 {hashlib.sha256(result.encode()).hexdigest()}')
print(f'Median {elapsed * 1000:.2f} ms per feed, peak traced allocations {peak:,} bytes')
