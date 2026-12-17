"""Private, non-destructive PDF annotation export.

An incremental revision preserves the exact original PDF bytes, including page
contents, while native annotations make the study edits portable.
"""
import base64
from io import BytesIO
from pathlib import Path

from studio_pdf_geometry import embedded_page_boxes, matched_words
from studio_pdf_annotations import add_page_note, add_highlight

MAX_EXPORT_BYTES = 8 * 1024 * 1024
MAX_MARK_BOXES = 5000
MAX_EXPORT_NOTES = 1500


def reader_highlights(writer, annotations, mapped, fonts):
    """Match text ranges against actual geometry, falling back only to a note."""
    warnings = total = 0
    for annotation in annotations:
        page = annotation['page']
        boxes = [word for start,end,word in mapped.get(page,[])
                 if start < annotation['end'] and end > annotation['start']]
        if boxes and total+len(boxes) <= MAX_MARK_BOXES:
            add_highlight(writer,page-1,boxes,annotation['color'],annotation.get('note',''))
            total += len(boxes)
        else:
            quote = annotation['quote']
            if annotation.get('note'):
                quote += '\n'+annotation['note']
            add_page_note(writer,page-1,dict(kind='note',x=.015,y=.015,text=quote),fonts)
            warnings += 1
    return total, warnings


def material_highlights(writer, marks, layouts, total):
    """Use persisted OCR boxes; legacy marks use embedded word indices."""
    warnings = 0
    for mark in marks:
        page = mark['page']
        words = layouts.get(page,[])
        boxes = mark.get('boxes') or [words[i] for i in mark.get('marks',[]) if i<len(words)]
        if boxes and total+len(boxes) <= MAX_MARK_BOXES:
            add_highlight(writer,page-1,boxes,'yellow')
            total += len(boxes)
        elif mark.get('marks'):
            warnings += 1
    return warnings


def build_annotated_pdf(raw, notes, annotations=(), pages=(), material_marks=()):
    from pypdf import PdfWriter
    from pypdf.errors import PdfReadError
    if len(notes)+len(annotations)>MAX_EXPORT_NOTES:
        raise ValueError('Too many annotations to export at once.')
    try:
        writer = PdfWriter(BytesIO(raw),incremental=True)
        count = len(writer.pages)
        if not 1<=count<=500:
            raise ValueError('Unsupported PDF page count.')
        def valid(items):
            return [item for item in items if type(item['page']) is int and 1<=item['page']<=count]
        notes, annotations, material_marks = map(valid,(notes,annotations,material_marks))
        fonts = {}
        for note in notes:
            add_page_note(writer,note['page']-1,note,fonts)
        need = {a['page'] for a in annotations}
        need.update(m['page'] for m in material_marks if not m.get('boxes') and m.get('marks'))
        layouts = embedded_page_boxes(raw,need)
        sources = {p['page']:p['text'] for p in pages}
        mapped = {n:matched_words(sources.get(n,''),words) for n,words in layouts.items()}
        total, warnings = reader_highlights(writer,annotations,mapped,fonts)
        warnings += material_highlights(writer,material_marks,layouts,total)
        out = BytesIO()
        writer.write(out)
        if out.tell()>MAX_EXPORT_BYTES:
            raise ValueError('Annotated PDF is too large.')
        return out.getvalue(), warnings
    except (PdfReadError,IndexError,OverflowError) as exc:
        raise ValueError('PDF annotation export is not supported for this file.') from exc


def annotated_download(name, raw, notes, annotations=(), pages=(), material_marks=()):
    document,warnings=build_annotated_pdf(raw,notes,annotations,pages,material_marks)
    return dict(filename=Path(name).stem+' (주석).pdf',data=base64.b64encode(document).decode('ascii'),warnings=warnings)
