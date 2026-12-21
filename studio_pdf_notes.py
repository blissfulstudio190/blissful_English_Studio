"""Shared page-position annotations, independent of PDF text extraction.
Reader and lesson material pages use the same normalized coordinates and
payload validation. This supports scanned pages without selectable words.
"""
import json
import secrets
import time


def unit_number(value, *, positive=False):
    """Reject non-numbers (including bool, NaN and infinities)."""
    return type(value) in (int,float) and (0<value<=1 if positive else 0<=value<=1)


def valid_rectangle(x,y,width,height):
    return (all(unit_number(v) for v in (x,y))
            and all(unit_number(v,positive=True) for v in (width,height))
            and x+width<=1.000001 and y+height<=1.000001)


def normalized_rectangle(box, error_message):
    """Return the shared bounded rectangle without accepting bool/nonfinite coordinates."""
    if not isinstance(box,dict):
        raise ValueError(error_message)
    x,y,w,h=(box.get(k) for k in ('x','y','w','h'))
    if not valid_rectangle(x,y,w,h):
        raise ValueError(error_message)
    return dict(x=x,y=y,w=w,h=h)


def page_note_payload(data):
    """Shared normalized page-coordinate annotation for lesson PDFs and Reader."""
    if not isinstance(data,dict):
        raise ValueError('Invalid page note.')
    x,y=data.get('x'),data.get('y')
    text,kind=data.get('text'),data.get('kind','note')
    if (not unit_number(x) or not unit_number(y)
            or not isinstance(text,str) or not text.strip() or len(text)>1000 or kind not in ('note','type')):
        raise ValueError('Invalid page note.')
    value=dict(x=x,y=y,text=text.strip(),kind=kind)
    if 'width' in data or 'height' in data:
        width,height=data.get('width'),data.get('height')
        if not valid_rectangle(x,y,width,height):
            raise ValueError('Invalid page note rectangle.')
        value.update(width=width,height=height)
    if kind=='type':
        fonts=('sans','serif','mono')
        colors=('black','blue','green','red','purple')
        if 'font_family' in data:
            if data['font_family'] not in fonts: raise ValueError('Invalid typewriter font.')
            value['font_family']=data['font_family']
        if 'font_size' in data:
            size=data['font_size']
            if type(size) is not int or not 8<=size<=36: raise ValueError('Invalid typewriter size.')
            value['font_size']=size
        if 'font_color' in data:
            if data['font_color'] not in colors: raise ValueError('Invalid typewriter color.')
            value['font_color']=data['font_color']
    return value


def pdf_mark_boxes(boxes):
    """Optional, bounded page geometry for OCR and material highlight exports."""
    if not isinstance(boxes,list) or len(boxes)>5000:
        raise ValueError('Invalid highlight boxes.')
    return [normalized_rectangle(box,'Invalid highlight box.') for box in boxes]


def change_page_note(row,data,action,*,stamp=None):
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
        # Creation belongs to the first persisted sticky, never a client field
        # or the first edit of an older note with no recorded creation time.
        if value['kind']=='note':
            value['created']=int(time.time() if stamp is None else stamp)
        notes.append(dict(id=secrets.token_hex(16),page=page,**value))
    else:
        for key in ('width','height'):
            old.pop(key,None)
        old.update(page=page,**value)
    return notes
