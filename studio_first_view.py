"""The section an address opens, so a reload never shows another page first.

The scripts choose the section again when they start (`view` in account-navigation.js) and stay
in charge. This is the same choice for the first paint. When only the browser knows the answer,
WAIT hides the content home and leaves the space empty.
"""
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
    'materials': 'studentMaterialsPage', 'following': 'favbreadPage',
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
        pages = {**PUBLIC, **TEACHER, 'neighbors': neighbors, 'following': neighbors}
    elif role == 'member':
        if trial and route in (None, '', 'home', 'login', 'signup'):
            return 'student'
        pages = {**PUBLIC, **MEMBER, 'neighbors': neighbors}
        # Without a published post there is no content home, and a member starts at My Learning.
        if not feed and route in (None, '', 'login', 'signup'):
            return 'myLessons'
        pages.update(login=HOME, signup=HOME)
        if trial:
            pages.update({'materials': 'myLessons', 'my-journal': 'myLessons', 'following': neighbors, 'profile': WAIT})
    else:
        # A page of one's own asks a visitor to sign in first.
        pages = {**PUBLIC, 'neighbors': neighbors, 'following': neighbors,
                 **dict.fromkeys(('booking', 'my-lessons', 'passes', 'profile', 'materials', 'order', 'cart',
                                  'order-received', 'lesson-note', 'homework'), 'loginPage'), 'my-journal': HOME}
    return pages.get(route, HOME)


# The five places of a member's phone, as bottom-menu.js builds them. It replaces both parts when it starts.
SERVICES = (
    ('toofish', 'Toofish', '영어로 만나는\n더 넓은 바다'), ('treedays', 'Treedays', '배움이\n자라는 정원'),
    ('favbread', 'Favbread', '오늘의\n일용할 일기'), ('learning', 'My Learning', ''), ('profile', '내 정보', ''),
)
OWNERS = {
    'account': 'toofish', 'dailyBeatitudes': 'toofish', 'myLessons': 'learning', 'studentMaterialsPage': 'learning',
    'sevenBeatitudes': 'favbread', 'favbreadPage': 'favbread', 'neighborsPage': 'treedays', 'profile': 'profile',
}
LINES = {
    'learning': '<path d="M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15"/>',
    'profile': '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>',
}


def member_frame(page, view, route):
    """Draw a member's header name and bottom menu into the page, for a phone's first paint."""
    here = 'favbread' if route == 'my-journal' and view == WAIT else 'learning' if route in ('lesson-note', 'homework', 'reader') else OWNERS.get(view, '')
    brand, items = '', []
    for key, name, caption in SERVICES:
        marked = key not in LINES
        mark = f'<img src="/static/{key}-mark.svg" alt="">' if marked else (
            '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{LINES[key]}</svg>')
        current = ' aria-current="page"' if key == here else ''
        items.append(f'<button type="button" class="link" data-place="{key}"{current}>{mark}<span class="bottom-menu-name">{escape(name)}</span></button>')
        if key == here and key != 'profile':
            logo = f'<img src="/static/{key}-logo.svg" alt="">' if marked else '<img alt="" hidden>'
            brand = (f'<div id="serviceHeaderBrand" data-service="{key}">{logo}<span lang="en" aria-hidden="true">{escape(name)}</span>'
                     f'<small aria-hidden="true">{escape(caption)}</small></div>')
    page = page.replace('</header>', brand + '</header>', 1)
    # Right after the header, so it is on screen before the long page below has arrived.
    return page.replace(brand + '</header>', brand + '</header><nav id="studioBottomMenu" aria-label="주요 메뉴">' + ''.join(items) + '</nav>', 1)
