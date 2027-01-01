"""Feature sources that the page loads as several files, in page order."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEARNING_TOOLS = (
    'inline-study.js',
    'greenhouse-scene.js',
    'student-garden.js',
    'study-speech.js',
    'learning-progress.js',
    'my-mistakes.js',
    'passage-practice.js',
    'student-materials.js',
    'notebook-capture.js',
    'learning-tools.js',
    'vocabulary-notebook.js',
    'scrap-lesson.js',
    'quiz-editor.js',
    'lesson-builder.js',
    'student-reservations.js',
)

STUDENT_DIARY = ('journal-editor.js', 'journal-styles.js', 'journal-shared-feed.js', 'student-diary.js')


def read_scripts(names):
    return ''.join((ROOT / 'frontend/js' / name).read_text(encoding='utf-8') for name in names)


def learning_tools_source():
    return read_scripts(LEARNING_TOOLS)


def student_diary_source():
    # The comments window loads with the page itself, before the journal.
    return read_scripts(('comment-window.js',)+STUDENT_DIARY)


def journal_style_blocks():
    """Styles that the journal scripts add after the page styles."""
    source = student_diary_source()
    blocks = re.findall(r'const studioJournalStyles=`([\s\S]*?)`;', source) + re.findall(r"node\('style',`([\s\S]*?)`\)", source)
    return ''.join(f'<style>{css}</style>' for css in blocks)
