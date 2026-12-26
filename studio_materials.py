import json
import time

from flask import jsonify, request

import studio_notice_visibility as notice_visibility
import studio_request_context as context
from studio_attachment_files import chosen_attachment
from studio_attachment_sources import deferred_attachment, deferred_request
from studio_items import StudioActionError, studio_read, studio_save, studio_text
from studio_lesson_note_store import saved_note
from studio_markup import clean_rich
from studio_request_context import body, error


def material_lesson_link(c, owner, lesson_id, old):
    if not lesson_id:
        return '', ''
    booking = c.execute("SELECT date,start FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')",(lesson_id,owner)).fetchone()
    if booking:
        return booking['date'], booking['start']
    historical = saved_note(c, owner, lesson_id, historical=True)
    if historical:
        return historical.get('lesson_date',''), historical.get('lesson_start','')
    if old and old.get('lesson_id') == lesson_id:
        return old.get('lesson_date',''), old.get('lesson_start','')
    raise StudioActionError('Choose a lesson belonging to this student.',400)


def material_content(x, old, title, text, rich, attachment):
    if not (text or attachment or (rich and '<img ' in rich)):
        raise ValueError('Enter lesson content or an attachment.')
    if not title:
        title = ((old or {}).get('title') or (attachment or {}).get('name')
                 or next((line.strip() for line in text.splitlines() if line.strip()), 'Lesson material'))[:160]
    lesson_id = studio_text(x,'lesson_id',100,required=False) if 'lesson_id' in x else (old or {}).get('lesson_id','')
    return title, attachment, lesson_id


def save_learning_material(c, owner, x):
    title = studio_text(x,'title',160,required=False)
    text = studio_text(x,'text',12000,required=False)
    rich = clean_rich(x.get('rich'))
    c.execute('BEGIN IMMEDIATE')
    ident = studio_text(x,'id',100,required=False)
    old_row = c.execute("SELECT payload FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",(owner,ident)).fetchone() if ident else None
    old = json.loads(old_row['payload']) if old_row else None
    if ident and not old:
        return error('Material not found.',404)
    attachment = chosen_attachment(c, x, (old or {}).get('attachment'))
    title, attachment, lesson_id = material_content(x, old, title, text, rich, attachment)
    lesson_date, lesson_start = material_lesson_link(c, owner, lesson_id, old)
    payload = dict(title=title,text=text,rich=rich,attachment=attachment,updated=time.time(),
                   lesson_id=lesson_id,lesson_date=lesson_date,lesson_start=lesson_start)
    for key in ('library_id', 'student_title'):
        if old and old.get(key):
            payload[key] = old[key]
    ident = studio_save(c,'lesson_material',owner,payload,ident or None)
    if not old:
        notice_visibility.queue_content_notification(c,'material_notice',ident,owner=owner)
    c.commit()
    return jsonify(ok=True,id=ident)


def rename_learning_material(c, owner, x):
    """The student's own name for a material. The teacher's title stays as it is."""
    ident = studio_text(x, 'id', 100)
    title = ' '.join(studio_text(x, 'title', 160, required=False).split())
    c.execute('BEGIN IMMEDIATE')
    row = c.execute("SELECT payload FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",
                    (owner, ident)).fetchone()
    if not row:
        return error('자료를 찾을 수 없어요.', 404)
    payload = json.loads(row['payload'])
    if not title or title == payload.get('title'):
        payload.pop('student_title', None)
    else:
        payload['student_title'] = title
    studio_save(c, 'lesson_material', owner, payload, ident)
    c.commit()
    return jsonify(ok=True, title=title or payload.get('title', ''))


def learning_material_detail(c, owner, ident, teacher):
    row=c.execute("SELECT * FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",(owner,ident)).fetchone()
    if not row: return error('Material not found.',404)
    item=dict(json.loads(row['payload']),id=row['id'],kind=row['kind'],owner=row['owner'],created=row['created'])
    student_title = item.pop('student_title', '')
    if not teacher and student_title:
        item.update(title=student_title, original_title=item.get('title',''))
    if not teacher and str((item.get('attachment') or {}).get('name','')).lower().endswith('.pdf'):
        from studio_material_pdf import load_material_pdf, material_annotation_records
        document = load_material_pdf(c, owner, ident, 1)
        item['legacy_pdf_annotations'] = any(
            entry.get('marks') or entry.get('notes') for entry in material_annotation_records(c, document))
    if deferred_request():
        item['attachment'] = deferred_attachment(item.get('attachment'), 'material_id', ident)
    notes=studio_read(c, 'vocab', owner, payload_match=('$.material_id', ident))
    annotations=[] if teacher else studio_read(c, 'lesson_annotation', owner, payload_match=('$.note_id', ident))
    return jsonify(item=item,student_notes=notes,annotations=annotations)


def material_lesson_options(c, owner):
    lessons=[dict(r) for r in c.execute("SELECT id,date,start,end,duration,status FROM bookings WHERE student_id=? AND status IN ('paid','demo','no_show','cancelled') ORDER BY date DESC,start DESC",(owner,))]
    lessons.extend(dict(id=r['booking'],date=r.get('lesson_date',''),start=r.get('lesson_start',''),status='historical') for r in studio_read(c,'note',owner) if r.get('historical') is True and r.get('booking'))
    lessons.sort(key=lambda r:(r.get('date') or '',r.get('start') or ''),reverse=True)
    return lessons


def learning_material_list(c, owner, teacher, args):
    # Metadata only in list responses; never decode unrelated attachment bodies.
    query=args.get('q','').strip()[:200]
    target=args.get('target','')[:100]
    page=max(1,min(100000,int(args.get('page','1'))))
    where="kind='lesson_material' AND owner=?"
    params=[owner]
    lesson=args.get('lesson','')[:100]
    if lesson:
        where+=" AND json_extract(payload,'$.lesson_id')=?"
        params.append(lesson)
    for word in query.split()[:10]:
        where+=" AND instr(lower(coalesce(json_extract(payload,'$.title'),'')||' '||coalesce(json_extract(payload,'$.student_title'),'')||' '||coalesce(json_extract(payload,'$.text'),'')||' '||coalesce(json_extract(payload,'$.lesson_date'),'')||' '||coalesce(json_extract(payload,'$.lesson_start'),'')||' '||coalesce(json_extract(payload,'$.attachment.name'),'')||' '||coalesce((SELECT group_concat(json_extract(f.value,'$.name'),' ') FROM json_each(payload,'$.attachment.more') f),'')),lower(?))>0"
        params.append(word)
    total=c.execute('SELECT count(*) FROM studio_items WHERE '+where,params).fetchone()[0]
    pages=max(1,(total+9)//10)
    if target:
        selected=c.execute('SELECT created,id FROM studio_items WHERE '+where+' AND id=?',params+[target]).fetchone()
        if selected:
            before=c.execute('SELECT count(*) FROM studio_items WHERE '+where+' AND (created>? OR (created=? AND id>?))',params+[selected['created'],selected['created'],selected['id']]).fetchone()[0]
            page=before//10+1
    page=min(page,pages)
    rows=c.execute("SELECT id,owner,kind,created,"+("json_extract(payload,'$.title')" if teacher else "COALESCE(json_extract(payload,'$.student_title'),json_extract(payload,'$.title'))")+" AS title,json_extract(payload,'$.lesson_date') AS lesson_date,json_extract(payload,'$.lesson_start') AS lesson_start,json_extract(payload,'$.attachment.name') AS filename,json_array_length(payload,'$.attachment.more') AS more FROM studio_items WHERE "+where+" ORDER BY created DESC,id DESC LIMIT 10 OFFSET ?",params+[10*(page-1)])
    items=[]
    for row in rows:
        item=dict(row); filename=item.pop('filename'); more=item.pop('more') or 0; item['attachment']={'name':filename,'count':1+more} if filename else None; items.append(item)
    lessons = material_lesson_options(c, owner) if teacher else []
    return jsonify(items=items,lessons=lessons,page=page,pages=pages,total=total)


def register_routes(app):
    @app.route('/api/studio/materials',methods=['GET','POST'])
    @context.learning_resource
    def learning_materials(c, teacher, member):
        try:
            x=body() if request.method=='POST' else request.args
            owner=x.get('owner') if teacher else member['id']
            if not isinstance(owner,str) or not c.execute("SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'",(owner,)).fetchone():
                return error('Student not found.',404)
            if request.method=='POST':
                if not teacher and x.get('action') == 'rename':
                    return rename_learning_material(c, owner, x)
                if not teacher:
                    return error('Admin access required.',403)
                return save_learning_material(c, owner, x)
            ident=x.get('id','')
            if ident:
                return learning_material_detail(c, owner, ident, teacher)
            return learning_material_list(c, owner, teacher, x)
        except StudioActionError as exc:
            return error(str(exc), exc.status)
        except (ValueError,TypeError,KeyError):
            return error('제목, 수업 지문 또는 첨부 파일을 확인해 주세요.')
