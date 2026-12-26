"""Owner-scoped persistence and export for lesson-material PDF study.

The teacher's attachment is never overwritten. The document digest and page
number identify a student's personal annotation state across material revisions.
"""
import base64
import hashlib
import json
from dataclasses import dataclass

from studio_upload_limits import UPLOAD_MAX_BYTES
from studio_pdf_notes import page_note_payload, pdf_mark_boxes


@dataclass(frozen=True)
class MaterialPdf:
    owner: str
    material_id: str
    name: str
    raw: bytes
    revision: str
    page: int

    @property
    def study_id(self):
        value = f'pdf-study:{self.owner}:{self.material_id}:{self.revision}:{self.page}'
        return hashlib.sha256(value.encode()).hexdigest()


def load_material_pdf(connection, owner, material_id, page):
    row = connection.execute(
        "SELECT payload FROM studio_items WHERE id=? AND kind='lesson_material' AND owner=?",
        (material_id,owner)).fetchone()
    if not row:
        raise LookupError('Material not found.')
    attachment = json.loads(row['payload']).get('attachment') or {}
    name = str(attachment.get('name',''))
    if not name.lower().endswith('.pdf'):
        raise LookupError('PDF not found.')
    raw = base64.b64decode(attachment['data'],validate=True)
    if len(raw)>UPLOAD_MAX_BYTES or not 1<=page<=100000:
        raise ValueError('Invalid PDF or page.')
    return MaterialPdf(owner,material_id,name,raw,hashlib.sha256(raw).hexdigest(),page)


def saved_pdf_study(connection, document):
    row = connection.execute(
        "SELECT payload FROM studio_items WHERE id=? AND kind='pdf_study' AND owner=?",
        (document.study_id,document.owner)).fetchone()
    return json.loads(row['payload']) if row else {'marks':[],'notes':[]}


def update_pdf_study(connection, document, payload, save):
    marks,notes = payload.get('marks'),payload.get('notes')
    if not isinstance(marks,list) or len(marks)>5000 or any(type(i) is not int or not 0<=i<12000 for i in marks):
        raise ValueError('Invalid PDF highlights.')
    if not isinstance(notes,list) or len(notes)>50:
        raise ValueError('Invalid PDF notes.')
    clean = [page_note_payload(note) for note in notes]
    boxes = pdf_mark_boxes(payload.get('boxes',[]))
    if boxes and len(boxes)!=len(set(marks)):
        raise ValueError('Invalid highlight geometry.')
    save(connection,'pdf_study',document.owner,
         dict(material_id=document.material_id,page=document.page,revision=document.revision,
              marks=sorted(set(marks)),notes=clean,boxes=boxes),document.study_id)


def material_annotation_records(connection, document):
    rows = connection.execute("""SELECT payload FROM studio_items
        WHERE owner=? AND kind='pdf_study'
        AND json_extract(payload,'$.material_id')=? AND json_extract(payload,'$.revision')=? LIMIT 500""",
        (document.owner,document.material_id,document.revision)).fetchall()
    return [json.loads(row['payload']) for row in rows]


def material_pdf_export(document, entries):
    from studio_pdf_export import annotated_download
    notes = [dict(note,page=r['page']) for r in entries for note in r.get('notes',[])]
    marks = [dict(page=r['page'],marks=r.get('marks',[]),boxes=r.get('boxes',[])) for r in entries]
    return annotated_download(document.name,document.raw,notes,material_marks=marks)
