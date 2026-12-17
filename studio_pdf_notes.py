"""Shared page-position annotations, independent of PDF text extraction.
Reader and lesson material pages use the same normalized coordinates and
payload validation. This supports scanned pages without selectable words.
"""
import json
import secrets


def page_note_payload(data):
    """Shared normalized page-coordinate annotation for lesson PDFs and Reader."""
    if not isinstance(data,dict):
        raise ValueError('Invalid page note.')
    x,y=data.get('x'),data.get('y')
    text,kind=data.get('text'),data.get('kind','note')
    if (type(x) not in (int,float) or type(y) not in (int,float) or not 0<=x<=1 or not 0<=y<=1
            or not isinstance(text,str) or not text.strip() or len(text)>1000 or kind not in ('note','type')):
        raise ValueError('Invalid page note.')
    return dict(x=x,y=y,text=text.strip(),kind=kind)


def change_page_note(row,data,action):
    notes=json.loads(row['page_notes'])
    ident=data.get('note_id')
    old=next((n for n in notes if n['id']==ident),None)
    if action=='delete_page_note':
        if old is None:raise LookupError('Page note not found.')
        notes.remove(old)
        return notes
    value=page_note_payload(data)
    page=data.get('page')
    if type(page) is not int or page not in {p['page'] for p in json.loads(row['pages'])}:
        raise ValueError('Page not found.')
    if ident is not None and old is None:raise LookupError('Page note not found.')
    if old is None:
        if len(notes)>=200:raise ValueError('Page note limit reached (200).')
        notes.append(dict(id=secrets.token_hex(16),page=page,**value))
    else:
        old.update(page=page,**value)
    return notes
