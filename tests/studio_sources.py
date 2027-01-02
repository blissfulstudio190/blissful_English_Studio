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


def module_tag(*names):
    """The page's module list for a page without a server: each module carries its imports with it."""
    import base64
    import json
    import studio_modules

    def packed(name):
        source = (studio_modules.MODULES / (name + '.mjs')).read_text(encoding='utf-8')
        folder = Path(name).parent
        source = studio_modules.IMPORT.sub(
            lambda found: f"{found[1]}'{packed((folder / found[2]).with_suffix('').as_posix())}';", source)
        return 'data:text/javascript;base64,' + base64.b64encode(source.encode()).decode()
    manifest = json.dumps({name: [packed(studio_modules.ENTRIES[name])] for name in names})
    return f'<script type="application/json" id="studioModules">{manifest}</script>'


def speaking_exam_script():
    """The page's own connection to the exam. Services that a fixture leaves out fail when they are used."""
    adapter = read_scripts(('speaking-exam.js',))
    listed = adapter[adapter.index('   api,make'):adapter.index('   studioSpeakingKit:')]
    missing = ''.join(f"if(typeof {name}==='undefined')window.{name}=()=>{{throw Error('{name} is not in this fixture')}};\n"
                      for name in re.findall(r'(?<![.\w(])\w+(?=[,:])', listed))
    return missing + read_scripts(('studio-modules.js',)) + adapter


def serve_modules(page):
    """Answer the page's module requests from the source tree, as the server would."""
    import studio_modules

    def answer(route):
        digest, name = re.search(r'/studio-modules/(\w+)/([\w/-]+)\.mjs', route.request.url).groups()
        asset = studio_modules.module_asset(name, digest)
        route.fulfill(content_type='text/javascript', body=asset[1], headers={'Access-Control-Allow-Origin': '*'})
    page.route('**/studio-modules/**', answer)
