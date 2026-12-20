"""Authenticated catalog discovery and reviewed reference resolution for diaries."""
import os

from flask import request

from studio_journal_tracks import open_song
from studio_open_music_provider import search, verify
from studio_open_music_store import resolve_reviews, save_review, valid_open_clip


def register_open_music(app, db, diary_owner, reply):
    @app.get('/api/diary/open-music')
    def open_music_catalog():
        if os.environ.get('OPEN_MUSIC_DISABLED') == '1':
            return reply(503, error='Open Music을 사용할 수 없어요.')
        ids = request.args.get('ids')
        if ids is not None:
            tracks = ids.split(',')
            if not 1 <= len(tracks) <= 25 or not all(open_song(track) for track in tracks):
                return reply(400, error='음악 번호를 확인해 주세요.')
            # Only previously verified catalog metadata can be resolved publicly.
            return reply(items=resolve_reviews(db, tracks))
        if not diary_owner():
            return reply(403, error='로그인 후 음악을 검색해 주세요.')
        query = request.args.get('q', '').strip()
        if not 1 <= len(query) <= 100:
            return reply(400, error='음악 검색어를 확인해 주세요.')
        page = request.args.get('page', '1')
        if not (1 <= len(page) <= 4 and page.isascii() and page.isdigit() and int(page) > 0):
            return reply(400, error='검색 페이지를 확인해 주세요.')
        try:
            items, has_more = search(query, int(page))
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
            return reply(503, error='Open Music 검색을 사용할 수 없어요. 잠시 후 다시 시도해 주세요.')
        return reply(items=items, has_more=has_more)

    @app.post('/api/diary/open-music/verify')
    def open_music_verify():
        if not diary_owner():
            return reply(403, error='로그인 후 음악을 선택해 주세요.')
        if os.environ.get('OPEN_MUSIC_DISABLED') == '1':
            return reply(503, error='Open Music을 사용할 수 없어요.')
        data = request.get_json(silent=True)
        track = data.get('track') if isinstance(data, dict) else None
        if not open_song(track):
            return reply(400, error='음악 번호를 확인해 주세요.')
        try:
            item = verify(track)
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
            return reply(503, error='원본 음원 정보를 확인할 수 없어요.')
        if not item:
            # If the original source no longer qualifies, prevent further playback.
            with db() as c:
                save_review(c, track, None)
            return reply(422, error='상업적 사용 및 편집 라이선스를 확인할 수 없어요.')
        with db() as c:
            save_review(c, track, item)
        return reply(item=item)
