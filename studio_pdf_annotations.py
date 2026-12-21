"""Native PDF annotation appearance and font construction.

Keep the drawing stream separate from document export and geometry matching:
typed annotations are transparent, and the original text remains selectable.
"""
import textwrap
from datetime import datetime, timezone
from studio_pdf_geometry import pdf_note_rect, visual_page, visual_point, visual_rect, visual_size

COLORS = {'yellow': 'f8df66', 'green': '93d69a', 'pink': 'ee9ab9', 'blue': '88bce8'}
TYPE_COLORS = {'black':'202124','blue':'214061','green':'315f42','red':'922f39','purple':'655087'}
TYPE_FONTS = {'sans':'Helvetica','serif':'Times-Roman','mono':'Courier'}


def pdf_dict(**values):
    from pypdf.generic import DictionaryObject, NameObject
    return DictionaryObject({NameObject('/'+k): v for k,v in values.items()})


def appearance_font(writer, unicode_text, family):
    from pypdf.generic import NameObject as N, NumberObject as I, TextStringObject as S, ArrayObject as A
    if not unicode_text:
        return writer._add_object(pdf_dict(Type=N('/Font'),Subtype=N('/Type1'),BaseFont=N('/'+TYPE_FONTS.get(family,'Helvetica')),Encoding=N('/WinAnsiEncoding')))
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


def wrapped_text(text, width, height, size, unicode_text):
    """Fit the requested text into the normalized annotation rectangle."""
    size=max(3,min(size, height/1.2))
    factor = 1 if unicode_text else .62
    def wrap(size):
        cols=max(1,int(width/(size*factor)))
        return [line for part in text.split('\n') for line in (textwrap.wrap(part,width=cols,replace_whitespace=False,drop_whitespace=False) or [''])]

    lines=wrap(size)
    # Shrink to keep all typed text visible in the saved non-overlapping rectangle.
    while size>3 and len(lines)*size*1.2>height:
        size=max(3,size-.5)
        lines=wrap(size)
    return size, lines


def type_appearance(writer, annotation, text, w, h, rotation, font_size, fonts, family, color):
    from pypdf.generic import NameObject as N, ArrayObject as A, FloatObject as F, DecodedStreamObject, TextStringObject
    try:
        text.encode('cp1252')
        unicode_text=False
    except UnicodeEncodeError:
        unicode_text=True
    key=(unicode_text, family if not unicode_text else None)
    if key not in fonts:
        fonts[key]=appearance_font(writer,unicode_text,family)
    font=fonts[key]
    size, lines = wrapped_text(text, w, h, font_size, unicode_text)
    enc='utf-16-be' if unicode_text else 'cp1252'
    rgb=' '.join(f'{int(color[i:i+2],16)/255:.4f}' for i in (0,2,4))
    commands=[f'BT /F1 {size:.3f} Tf {rgb} rg 1 0 0 1 0 {h-size:.3f} Tm {size*1.2:.3f} TL']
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
    annotation[N('/DA')]=TextStringObject(f'/Helv {size:.3f} Tf {rgb} rg')


def add_page_note(writer, index, note, fonts):
    from pypdf.annotations import Text, FreeText
    from pypdf.generic import NameObject as N, NumberObject as I, TextStringObject
    geometry=visual_page(writer.pages[index])
    pw,ph=visual_size(geometry)
    x,y,w,h=pdf_note_rect(note,pw/ph)
    rect=visual_rect(geometry,x,y,w,h)
    if note['kind']=='note':
        annotation=Text(rect=rect,text=note['text'],open=False)
        annotation[N('/Name')]=N('/Comment')
        # Export the saved instant, never the download time for older notes.
        created = note.get('created')
        if type(created) is int and 0 < created < 253402300800:  # Before year 10000 UTC.
            instant = datetime.fromtimestamp(created, timezone.utc)
            annotation[N('/CreationDate')] = TextStringObject(instant.strftime('D:%Y%m%d%H%M%SZ'))
    else:
        size=pw*note.get('font_size',11.4)/600
        family=note.get('font_family','sans');color=TYPE_COLORS.get(note.get('font_color','blue'),'214061')
        annotation=FreeText(rect=rect,text=note['text'],font_size=f'{size:.2f}pt',font_color=color,
                            border_color=None,background_color=None)
        type_appearance(writer,annotation,note['text'],w*pw,h*ph,geometry[-1],size,fonts,family,color)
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


