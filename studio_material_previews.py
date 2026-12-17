import base64
import json

from flask import jsonify, request, session

import studio_request_context as context
from studio_documents import READER_FILE_MAX
from studio_docx import preview_blocks
from studio_items import studio_save
from studio_material_pdf import (
    load_material_pdf, material_annotation_records, material_pdf_export, saved_pdf_study,
    update_pdf_study,
)
from studio_pdf_layout import pdf_page_layout
from studio_request_context import auth, body, error, review_request
from studio_web import app


def render_material_pdf(document,saved,entries):
    try:
        if entries is not None:
            response=jsonify(**material_pdf_export(document,entries))
        else:
            layout=pdf_page_layout(document.raw,document.page,ocr=request.args.get('ocr')=='1' or bool(saved.get('marks')))
            response=jsonify(**layout,revision=document.revision,marks=saved.get('marks',[]),notes=saved.get('notes',[]))
        response.headers['Cache-Control']='private, no-store';return response
    except LookupError: return error('Page not found.',404)
    except RuntimeError: return error('PDF viewer busy. Retry shortly.',503)
    except Exception:
        app.logger.warning('Private PDF rendering failed (%s)',type(__import__('sys').exc_info()[1]).__name__)
        if entries is not None: return error('PDF 주석을 저장할 수 없습니다. 원본과 저장된 주석은 유지됩니다.',400)
        return error('PDF study preview unavailable. Open or download the original.',422)


def register_routes(app):
    # Private PDF study viewer. PDFium is serialized within each worker; no external file upload.
    @app.route('/api/studio/materials/<material_id>/pdf-study',methods=['GET','POST'])
    def material_pdf_study(material_id):
        if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
        exporting = request.method=='GET' and request.args.get('export')=='1'
        with context.db() as c:
            member=context.student(c)
            if not member or member['guest_trial'] or auth(): return error('Member sign-in required.',403)
            try:
                document=load_material_pdf(c,member['id'],material_id,int(request.args.get('page','1')))
            except LookupError as exc: return error(str(exc),404)
            except (ValueError,TypeError,KeyError): return error('Invalid PDF or page.',400)
            if request.method=='POST':
                payload=body()
                if payload.get('revision')!=document.revision: return error('PDF changed. Reload the material.',409)
                try:
                    update_pdf_study(c,document,payload,studio_save)
                    return jsonify(ok=True)
                except (ValueError,TypeError,KeyError): return error('Invalid PDF annotations.',400)
            saved=saved_pdf_study(c,document)
            entries=material_annotation_records(c,document) if exporting else []
        return render_material_pdf(document,saved,entries if exporting else None)

    @app.get('/api/studio/materials/<material_id>/docx-preview')
    def material_docx_preview(material_id):
        if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
        with context.db() as c:
            teacher=auth(); a=context.student(c)
            if not teacher and (not a or a['guest_trial']): return error('Sign in first.',403)
            row=c.execute("SELECT owner,payload FROM studio_items WHERE id=? AND kind='lesson_material'",(material_id,)).fetchone()
            if not row or (not teacher and row['owner']!=a['id']): return error('Material not found.',404)
            attachment=json.loads(row['payload']).get('attachment') or {}
            if not str(attachment.get('name','')).lower().endswith('.docx'): return error('Word document not found.',404)
            try:
                raw = base64.b64decode(attachment['data'], validate=True)
                if len(raw) > READER_FILE_MAX:
                    raise ValueError('Too large')
                response = jsonify(blocks=preview_blocks(raw))
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            except Exception:
                return error('Word 문서를 미리 볼 수 없습니다. 원본을 다운로드해 주세요.',422)
