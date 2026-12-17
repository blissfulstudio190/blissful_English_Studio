"""Private bookmarks in stable physical-page UTF-16 coordinates."""
import json
import secrets


def update_bookmarks(row, action, data):
    bookmarks=json.loads(row['bookmarks'])
    if action=='delete_bookmark':
        ident=data.get('bookmark_id')
        if not any(b['id']==ident for b in bookmarks):
            raise LookupError('Bookmark not found.')
        return [b for b in bookmarks if b['id']!=ident]
    page,offset=data.get('page'),data.get('offset')
    if type(page) is not int or type(offset) is not int or offset<0:
        raise ValueError('Invalid bookmark position.')
    source=next((p['text'] for p in json.loads(row['pages']) if p['page']==page),None)
    if source is None:
        raise ValueError('Page not found.')
    raw=source.encode('utf-16-le')
    if offset*2>len(raw):
        raise ValueError('Invalid bookmark position.')
    try:
        raw[:offset*2].decode('utf-16-le')
        excerpt=raw[offset*2:].decode('utf-16-le').strip()
    except UnicodeDecodeError as exc:
        raise ValueError('Invalid bookmark position.') from exc
    if any(b['page']==page and b['offset']==offset for b in bookmarks):
        return bookmarks
    if len(bookmarks)>=100:
        raise ValueError('한 문서에 책갈피를 최대 100개 저장할 수 있습니다.')
    bookmarks.append({'id':secrets.token_hex(12),'page':page,'offset':offset,'title':excerpt[:100] or f'페이지 {page}'})
    return sorted(bookmarks,key=lambda b:(b['page'],b['offset']))
