"""Names and icons on the home page, readable without the web server or a database."""

SECTIONS = (
    ('content', 'Content', '콘텐츠', '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 10h16M10 10v10"/>'),
    ('learning', 'Learning', '학습', '<path d="M12 6.5C10 5 7 4.5 4 5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5Zm0 0v13"/>'),
    ('booking', 'Booking', '예약', '<rect x="4" y="5.5" width="16" height="14.5" rx="2.5"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>'),
)
# Below the last post (owner request, December 31, 2026).
MORE = '글 더보기'
# The dropdown stands where a title would: Toofish first, the others in the same place.
SERVICES = (('toofish', 'Toofish', '/?page=daily-beatitudes'), ('favbread', 'Favbread', '/?page=board'),
            ('treedays', 'Treedays', '/?page=neighbors'))
# Labels drawn in the page's subset display font. Post text uses installed fonts.
LABELS = MORE + '댓글모든단어스크랩' + ''.join(korean for _, _, korean, _ in SECTIONS)
