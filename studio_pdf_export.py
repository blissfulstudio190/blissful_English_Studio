"""Private, non-destructive PDF annotation export.

The reader's source bytes and reading offsets remain authoritative. Export writes
native PDF annotations as an incremental revision, rather than re-creating pages.
"""
import base64
import math
import textwrap
from contextlib import closing
from io import BytesIO
from pathlib import Path

MAX_EXPORT_BYTES = 8 * 1024 * 1024
MAX_MARK_BOXES = 5000
MAX_EXPORT_NOTES = 1500
COLORS = {'yellow': 'f8df66', 'green': '93d69a', 'pink': 'ee9ab9', 'blue': '88bce8'}


def pdf_note_rect(note, aspect):
    """Normalized visual rectangle (top-left origin), including legacy notes."""
    typed = note['kind'] == 'type'
    width = note.get('width', .42 if typed else .035)
    height = note.get('height', min(.5, .026 * aspect * max(1, math.ceil(len(note['text']) / 35))) if typed else .035 * aspect)
    width, height = min(width, 1), min(height, 1)
    return min(note['x'], 1-width), min(note['y'], 1-height), width, height


def visual_page(page):
    box = page.cropbox
    left, bottom, right, top = map(float, (box.left, box.bottom, box.right, box.top))
    w, h = right-left, top-bottom
    rotation = int(page.rotation) % 360
    if not 0 < w <= 20000 or not 0 < h <= 20000 or rotation not in (0,90,180,270):
        raise ValueError('Unsupported PDF page geometry.')
    return left, bottom, w, h, rotation


def visual_point(geometry, x, y):
    left, bottom, w, h, rotation = geometry
    if rotation == 0: return left+x*w, bottom+(1-y)*h
    if rotation == 90: return left+y*w, bottom+x*h
    if rotation == 180: return left+(1-x)*w, bottom+y*h
    return left+(1-y)*w, bottom+(1-x)*h


def visual_rect(geometry, x, y, w, h):
    points = [visual_point(geometry, a, b) for a,b in ((x,y),(x+w,y),(x,y+h),(x+w,y+h))]
    return (min(p[0] for p in points),min(p[1] for p in points),
            max(p[0] for p in points),max(p[1] for p in points))


def visual_size(geometry):
    w,h,rotation = geometry[2:]
    return (h,w) if rotation in (90,270) else (w,h)


def pdf_dict(**values):
    from pypdf.generic import DictionaryObject, NameObject
    return DictionaryObject({NameObject('/'+k): v for k,v in values.items()})


def appearance_font(writer, unicode_text):
    from pypdf.generic import NameObject as N, NumberObject as I, TextStringObject as S, ArrayObject as A
    if not unicode_text:
        return writer._add_object(pdf_dict(Type=N('/Font'),Subtype=N('/Type1'),BaseFont=N('/Helvetica'),Encoding=N('/WinAnsiEncoding')))
    # PDF standard Korean CID font mapping. A viewer can substitute a CJK font;
    # annotation Contents independently preserves the exact Unicode string.
    name=N('/HYSMyeongJo-Medium')
    descriptor=writer._add_object(pdf_dict(Type=N('/FontDescriptor'),FontName=name,
        Flags=I(6),FontBBox=A([I(-100),I(-250),I(1100),I(950)]),ItalicAngle=I(0),
        Ascent=I(880),Descent=I(-120),CapHeight=I(700),StemV=I(80)))
    cid=writer._add_object(pdf_dict(Type=N('/Font'),Subtype=N('/CIDFontType0'),BaseFont=name,DW=I(1000),
        CIDSystemInfo=pdf_dict(Registry=S('Adobe'),Ordering=S('Korea1'),Supplement=I(1)),FontDescriptor=descriptor))
    return writer._add_object(pdf_dict(Type=N('/Font'),Subtype=N('/Type0'),BaseFont=name,
        Encoding=N('/UniKS-UCS2-H'),DescendantFonts=A([cid])))


def type_appearance(writer, annotation, text, w, h, rotation, font_size, fonts):
    from pypdf.generic import NameObject as N, ArrayObject as A, FloatObject as F, DecodedStreamObject, TextStringObject
    try:
        text.encode('cp1252')
        unicode_text=False
    except UnicodeEncodeError:
        unicode_text=True
    key=unicode_text
    if key not in fonts:
        fonts[key]=appearance_font(writer,unicode_text)
    font=fonts[key]
    size=max(3,min(font_size, h/1.2))
    char_width=size*(1 if unicode_text else .62)
    cols=max(1,int(w/char_width))
    lines=[line for part in text.split('\n') for line in (textwrap.wrap(part,width=cols,replace_whitespace=False,drop_whitespace=False) or [''])]
    # Shrink to keep all typed text visible in the saved non-overlapping rectangle.
    while size>3 and len(lines)*size*1.2>h:
        size=max(3,size-.5)
        cols=max(1,int(w/(size*(1 if unicode_text else .62))))
        lines=[line for part in text.split('\n') for line in (textwrap.wrap(part,width=cols,replace_whitespace=False,drop_whitespace=False) or [''])]
    enc='utf-16-be' if unicode_text else 'cp1252'
    commands=[f'BT /F1 {size:.3f} Tf 0.13 0.25 0.38 rg 1 0 0 1 0 {h-size:.3f} Tm {size*1.2:.3f} TL']
    for i,line in enumerate(lines):
        if i: commands.append('T*')
        commands.append('<'+line.encode(enc,errors='replace').hex()+'> Tj')
    commands.append('ET')
    stream=DecodedStreamObject()
    stream.set_data(('\n'.join(commands)).encode('ascii'))
    matrix={0:(1,0,0,1,0,0),90:(0,1,-1,0,h,0),180:(-1,0,0,-1,w,h),270:(0,-1,1,0,0,w)}[rotation]
    stream.update(pdf_dict(Type=N('/XObject'),Subtype=N('/Form'),BBox=A([F(0),F(0),F(w),F(h)]),
                           Matrix=A([F(x) for x in matrix]),Resources=pdf_dict(Font=pdf_dict(F1=font))))
    annotation[N('/AP')]=pdf_dict(N=writer._add_object(stream))
    annotation[N('/DA')]=TextStringObject(f'/Helv {size:.3f} Tf 0.13 0.25 0.38 rg')


def add_page_note(writer, index, note, fonts):
    from pypdf.annotations import Text, FreeText
    from pypdf.generic import NameObject as N, NumberObject as I
    geometry=visual_page(writer.pages[index])
    pw,ph=visual_size(geometry)
    x,y,w,h=pdf_note_rect(note,pw/ph)
    rect=visual_rect(geometry,x,y,w,h)
    if note['kind']=='note':
        annotation=Text(rect=rect,text=note['text'],open=False)
        annotation[N('/Name')]=N('/Comment')
    else:
        annotation=FreeText(rect=rect,text=note['text'],font_size=f'{pw*.019:.2f}pt',font_color='214061',
                            border_color=None,background_color=None)
        type_appearance(writer,annotation,note['text'],w*pw,h*ph,geometry[-1],pw*.019,fonts)
    annotation[N('/F')]=I(4) if note['kind']=='type' else I(0)
    writer.add_annotation(index,annotation)


def add_highlight(writer, index, boxes, color, contents=''):
    from pypdf.annotations import Highlight
    from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject
    if not boxes: return
    geometry=visual_page(writer.pages[index])
    quads=[]; rects=[]
    for box in boxes:
        x,y,w,h=(box[k] for k in ('x','y','w','h'))
        rects.append(visual_rect(geometry,x,y,w,h))
        quads.extend(v for a,b in ((x,y),(x+w,y),(x,y+h),(x+w,y+h)) for v in visual_point(geometry,a,b))
    rect=(min(r[0] for r in rects),min(r[1] for r in rects),max(r[2] for r in rects),max(r[3] for r in rects))
    note=Highlight(rect=rect,quad_points=ArrayObject([FloatObject(n) for n in quads]),highlight_color=COLORS.get(color,COLORS['yellow']),printing=True)
    if contents: note[NameObject('/Contents')]=TextStringObject(contents)
    writer.add_annotation(index,note)


def embedded_page_boxes(raw, page_numbers):
    """Get existing selectable geometry without rendering or re-running OCR."""
    import pypdfium2 as pdfium
    from studio_documents import PDF_RENDER_LOCK
    from studio_pdf_layout import bitmap_converter, embedded_words
    if not page_numbers: return {}
    if not PDF_RENDER_LOCK.acquire(timeout=2):
        raise RuntimeError('PDF viewer busy. Retry shortly.')
    try:
        result={}
        with closing(pdfium.PdfDocument(raw)) as doc:
            for n in sorted(page_numbers):
                if not 1<=n<=len(doc): continue
                with closing(doc[n-1]) as page:
                    w,h=page.get_size()
                    if not 0<w<=20000 or not 0<h<=20000: continue
                    scale=1200/max(w,h)
                    bw,bh=max(1,round(w*scale)),max(1,round(h*scale))
                    result[n]=embedded_words(page,bitmap_converter(pdfium,page,None,bw,bh),bw,bh)[:12000]
        return result
    finally:
        PDF_RENDER_LOCK.release()


def matched_words(source, words):
    """Conservatively match the actual extraction order using UTF-16 offsets."""
    cursor=0; offset=0; result=[]
    for word in words:
        text=word['text']
        at=source.find(text,cursor)
        if at<0: continue
        offset+=len(source[cursor:at].encode('utf-16-le'))//2
        end=offset+len(text.encode('utf-16-le'))//2
        result.append((offset,end,word))
        cursor=at+len(text);offset=end
    return result


def build_annotated_pdf(raw, notes, annotations=(), pages=(), material_marks=()):
    from pypdf import PdfWriter
    from pypdf.errors import PdfReadError
    if len(notes)+len(annotations)>MAX_EXPORT_NOTES:
        raise ValueError('Too many annotations to export at once.')
    try:
        writer=PdfWriter(BytesIO(raw),incremental=True)
        if not 1<=len(writer.pages)<=500: raise ValueError('Unsupported PDF page count.')
        allowed=lambda p: type(p) is int and 1<=p<=len(writer.pages)
        fonts={}; warnings=0; total=0
        for note in notes:
            if allowed(note['page']): add_page_note(writer,note['page']-1,note,fonts)
        need={a['page'] for a in annotations if allowed(a['page'])}
        need.update(m['page'] for m in material_marks if allowed(m['page']) and not m.get('boxes') and m.get('marks'))
        layouts=embedded_page_boxes(raw,need)
        sources={p['page']:p['text'] for p in pages}
        mapped={n:matched_words(sources.get(n,''),words) for n,words in layouts.items()}
        for a in annotations:
            n=a['page']
            if not allowed(n): continue
            boxes=[w for start,end,w in mapped.get(n,[]) if start<a['end'] and end>a['start']]
            # An OCR-only or unmatched highlight must not be falsely placed on unrelated text.
            if boxes and total+len(boxes)<=MAX_MARK_BOXES:
                add_highlight(writer,n-1,boxes,a['color'],a.get('note',''));total+=len(boxes)
            else:
                warnings+=1
                add_page_note(writer,n-1,dict(kind='note',x=.015,y=.015,text=a['quote']+('\n'+a['note'] if a.get('note') else '')),fonts)
        for mark in material_marks:
            n=mark['page']
            if not allowed(n): continue
            boxes=mark.get('boxes') or [layouts[n][i] for i in mark.get('marks',[]) if n in layouts and i<len(layouts[n])]
            if boxes and total+len(boxes)<=MAX_MARK_BOXES:
                add_highlight(writer,n-1,boxes,'yellow');total+=len(boxes)
            elif mark.get('marks'): warnings+=1
        out=BytesIO();writer.write(out)
        raw_out=out.getvalue()
        if len(raw_out)>MAX_EXPORT_BYTES: raise ValueError('Annotated PDF is too large.')
        return raw_out,warnings
    except (PdfReadError,IndexError,OverflowError) as exc:
        raise ValueError('PDF annotation export is not supported for this file.') from exc


def annotated_download(name, raw, notes, annotations=(), pages=(), material_marks=()):
    document,warnings=build_annotated_pdf(raw,notes,annotations,pages,material_marks)
    return dict(filename=Path(name).stem+' (주석).pdf',data=base64.b64encode(document).decode('ascii'),warnings=warnings)
