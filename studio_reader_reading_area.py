"""Validate owner-selected PDF reading regions independently of library storage."""
import json

from studio_pdf_notes import valid_rectangle

def validate_reading_area(value):
    """Read bounds and skip rectangles use normalized original-page coordinates."""
    if not isinstance(value,dict):
        raise ValueError('Invalid reading area.')
    bounds=value.get('bounds')
    skips=value.get('skips',[])
    def rectangle(box):
        if not isinstance(box,dict):
            raise ValueError('Invalid reading rectangle.')
        x,y,w,h=(box.get(k) for k in ('x','y','w','h'))
        if not valid_rectangle(x,y,w,h):
            raise ValueError('Invalid reading rectangle.')
        return dict(x=x,y=y,w=w,h=h)
    if not isinstance(skips,list) or len(skips)>20:
        raise ValueError('Up to 20 excluded areas per page.')
    return dict(bounds=rectangle(bounds) if bounds is not None else None,skips=[rectangle(box) for box in skips])


def change_reading_area(row, data):
    """Replace a single page or all pages; per-page entries override the default."""
    areas=json.loads(row['reading_areas'])
    scope=data.get('scope')
    area=validate_reading_area(data.get('area'))
    if scope=='all':
        return {'all':area} if area['bounds'] or area['skips'] else {}
    if scope!='page' or type(data.get('page')) is not int:
        raise ValueError('Invalid reading scope.')
    page=data['page']
    if page not in {p['page'] for p in json.loads(row['pages'])}:
        raise ValueError('Page not found.')
    key=str(page)
    if area['bounds'] or area['skips'] or 'all' in areas:
        areas[key]=area
    else:
        areas.pop(key,None)
    return areas
