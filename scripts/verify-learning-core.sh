#!/usr/bin/env bash
# Fast, offline learning-core verification. This is not the full application suite.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python -m unittest discover -s tests -p test_learning_core.py -v
python -m unittest discover -s tests -p test_content_writing.py -v
python -m unittest discover -s tests -p test_content_questions.py -v
python -m unittest discover -s tests -p test_garden_encouragements.py -v
python -m unittest discover -s tests -p test_studio_modules.py -v
node --test tests/learning-core.test.mjs tests/studio-modules.test.mjs tests/speaking-rotation.test.mjs tests/exam-report.test.mjs tests/studio-transport.test.mjs tests/preview-*.test.mjs
