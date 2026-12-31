"""The section an address opens, so a reload never shows another page first.

The scripts choose the section again when they start (`view` in account-navigation.js) and stay
in charge. This is the same choice for the first paint. When only the browser knows the answer,
WAIT hides the content home and leaves the space empty.
"""
import re
from html import escape

WAIT = ''
HOME = 'account'

PUBLIC = {
    'home': HOME, 'board': 'sevenBeatitudes', 'favbread': 'sevenBeatitudes', 'seven-days-beatitudes': 'sevenBeatitudes',
    'daily-beatitudes': 'dailyBeatitudes', 'content-studio': 'dailyBeatitudes', 'about': 'about', 'reviews': 'reviews',
    'signup': 'signupPage', 'login': 'loginPage', 'trial': 'guestTrialPage', 'shared-notes': 'sharedNotesPage',
}
MEMBER = {
    'booking': 'student', 'my-lessons': 'myLessons', 'passes': 'passes', 'profile': 'profile',
    'materials': 'studentMaterialsPage', 'following': 'favbreadPage', 'messages': 'messagesPage',
    # The journal is built by its script. The cart and the chosen lesson are kept in the browser.
    'my-journal': WAIT, 'order': WAIT, 'cart': WAIT, 'order-received': WAIT, 'lesson-note': WAIT, 'homework': WAIT, 'reader': WAIT,
}
TEACHER = {
    'admin': 'teacher', 'students': 'extras', 'teacher-lesson-notes': 'teacherNotesPage', 'teacher-note': 'teacherNotesPage',
    'teacher-lesson-materials': 'teacherLibraryPage', 'teacher-material': 'teacherLibraryPage', 'teacher-profile': 'teacherProfile',
    'teacher-messages': 'teacherMessagesPage', 'accounting': 'accountingPage', 'reader': WAIT, 'my-journal': WAIT,
}


def first_view(route, role, *, gardens, trial=False, feed=True):
    """The view for ?page=route. An address the site does not know opens the home page, as in the scripts."""
    neighbors = 'neighborsPage' if gardens else 'sevenBeatitudes'
    if role == 'teacher':
        if not route:
            return 'teacher'
        pages = {**PUBLIC, **TEACHER, 'neighbors': neighbors, 'following': neighbors, 'messages': neighbors}
    elif role == 'member':
        if trial and route in (None, '', 'home', 'login', 'signup'):
            return 'student'
        pages = {**PUBLIC, **MEMBER, 'neighbors': neighbors}
        # Without a published post there is no content home, and a member starts at My Learning.
        if not feed and route in (None, '', 'login', 'signup'):
            return 'myLessons'
        pages.update(login=HOME, signup=HOME)
        if trial:
            pages.update({'materials': 'myLessons', 'my-journal': 'myLessons', 'following': neighbors, 'messages': neighbors, 'profile': WAIT})
    else:
        # A page of one's own asks a visitor to sign in first.
        pages = {**PUBLIC, 'neighbors': neighbors, 'following': neighbors, 'messages': neighbors,
                 **dict.fromkeys(('booking', 'my-lessons', 'passes', 'profile', 'materials', 'order', 'cart',
                                  'order-received', 'lesson-note', 'homework'), 'loginPage'), 'my-journal': HOME}
    return pages.get(route, HOME)


# A member's two menus on a phone, as bottom-menu.js builds them: where to go, in the header, and what to do, at
# the foot. The script replaces both when it starts.
PLACES = (
    ('toofish', 'Toofish', 'Toofish'), ('favbread', 'Favbread', 'Favbread'), ('treedays', 'Treedays', 'Treedays'),
    ('learning', 'My Learning', 'Learning'), ('profile', '내 정보', '내 정보'),
)
OWNERS = {
    'account': 'toofish', 'dailyBeatitudes': 'toofish', 'myLessons': 'learning', 'studentMaterialsPage': 'learning',
    'sevenBeatitudes': 'favbread', 'favbreadPage': 'treedays', 'neighborsPage': 'treedays', 'profile': 'profile',
    'messagesPage': 'favbread',
}
LINES = {
    'learning': '<path d="M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15"/>',
    'profile': '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>',
}
TASKS = (
    ('sun', '햇빛받기', 'Journal', 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2.500v2.500M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300 7 7M17 17l1.700 1.700M18.700 5.300 17 7M7 17l-1.700 1.700'),
    ('water', '물주기', 'Review', 'M12 3.500c3.500 4.200 5.500 7.200 5.500 10.200a5.500 5.500 0 0 1-11 0c0-3 2-6 5.500-10.200z'),
    ('food', '흙갈아주기', 'Reading', 'M12 3v10M9 3h6M8.500 13h7v3.500L12 20l-3.500-3.500zM3 21h18'),
    ('notes', '노트장', '', 'M6 3.5h12a1 1 0 0 1 1 1v15a1 1 0 0 1-1 1H6zM6 3.5v17M3.5 8H8M3.5 12H8M3.5 16H8M11 8.5h5M11 12.5h5'),
    ('messages', '메시지', '', 'M21 3 10 14M21 3l-7 18-4-7-7-4Z'),
    ('profile', 'My profile', '', 'M6 13h12l-1.500 7.500h-9zM12 13V8M12 8c0-3 2-5 5-5 0 3-2 5-5 5zM12 10.500c0-2-2-3.500-4.500-3.500 0 2 2 3.500 4.500 3.500z'),
)
TASK_OWNERS = {'studentMaterialsPage': 'notes', 'messagesPage': 'messages', 'favbreadPage': 'profile'}
# On a wider screen the second menu stands only on these pages.
SOCIAL = {'account', 'dailyBeatitudes', 'sevenBeatitudes', 'neighborsPage', 'favbreadPage', 'messagesPage'}
SVG = ('<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="{}" '
       'stroke-linecap="round" stroke-linejoin="round">{}</svg>')


def member_frame(page, view, route):
    """Draw a member's two menus into the page, for the first paint."""
    journal = route == 'my-journal' and view == WAIT
    here = 'favbread' if journal else 'learning' if route in ('lesson-note', 'homework', 'reader') else OWNERS.get(view, '')
    # A finished journal and the list of journals share one address, so only the script knows which button is on.
    doing = {'lesson-note': 'notes', 'reader': 'food'}.get(route) or TASK_OWNERS.get(view, '')
    current = lambda on: ' aria-current="page"' if on else ''
    places = ''.join(
        f'<button type="button" class="link" data-place="{key}" aria-label="{escape(name)}"{current(key == here)}>'
        + (SVG.format('1.6', LINES[key]) if key in LINES else f'<img src="/static/{key}-mark.svg" alt="">')
        + f'<span class="bottom-menu-name">{escape(short)}</span></button>' for key, name, short in PLACES)
    tasks = ''.join(
        f'<button type="button" class="link" data-task="{key}" aria-label="{escape(name + (" · " + study if study else ""))}"{current(key == doing)}>'
        + SVG.format('1.7', f'<path d="{path}"/>')
        + f'<span class="task-name">{escape(name)}' + (f'<small lang="en">{study}</small>' if study else '') + '</span></button>'
        for key, name, study, path in TASKS)
    wide = ' data-wide' if journal or view in SOCIAL else ''
    page = page.replace(' data-studio-starting>', ' data-studio-starting="member">', 1)
    page = re.sub(r'(?=<nav\b[^>]*\bid="studioHeaderNav")', lambda _: f'<nav id="studioBottomMenu" aria-label="주요 메뉴">{places}</nav>', page, count=1)
    return page.replace('<main class="wrap"', f'<nav id="studioTaskMenu" aria-label="내 활동"{wide}>{tasks}</nav><main class="wrap"', 1)
