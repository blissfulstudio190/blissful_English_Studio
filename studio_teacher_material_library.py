"""Reusable teacher-authored material templates; student deliveries remain independent."""
import json
import time

from flask import request

from studio_attachment_files import chosen_attachment
from studio_attachment_sources import deferred_attachment, deferred_request
from studio_http import private_json
import studio_request_context as context
from studio_items import StudioActionError, studio_save, studio_text
from studio_markup import clean_rich
from studio_materials import material_lesson_link
from studio_notice_visibility import queue_content_notification

KIND = 'teacher_material_template'
OWNER = 'teacher_material_library'
CONTENT_FIELDS = ('title', 'text', 'rich', 'attachment')


def item(c, ident):
    row = c.execute('SELECT payload FROM studio_items WHERE id=? AND kind=? AND owner=?',
                    (ident, KIND, OWNER)).fetchone()
    if not row:
        raise LookupError('Material not found.')
    return json.loads(row['payload'])


def list_items(c, args):
    query = args.get('q', '').strip()[:200]
    params = [KIND, OWNER, int(args.get('archived') == '1')]
    where = "kind=? AND owner=? AND COALESCE(json_extract(payload,'$.archived'),0)=?"
    if args.get('favorites') == '1':
        where += " AND json_extract(payload,'$.favorite')=1"
    for word in query.split()[:10]:
        where += """ AND instr(lower(coalesce(json_extract(payload,'$.title'),'')||' '||
            coalesce(json_extract(payload,'$.text'),'')||' '||coalesce(json_extract(payload,'$.tags'),'')||' '||
            coalesce(json_extract(payload,'$.attachment.name'),'')||' '||
            coalesce((SELECT group_concat(json_extract(f.value,'$.name'),' ') FROM json_each(payload,'$.attachment.more') f),'')),lower(?))>0"""
        params.append(word)
    page = max(1, int(args.get('page', '1')))
    total = c.execute('SELECT count(*) FROM studio_items WHERE ' + where, params).fetchone()[0]
    pages = max(1, (total+19)//20)
    page = min(page, pages)
    rows = c.execute("""SELECT id, created, json_extract(payload,'$.title') title,
        json_extract(payload,'$.tags') tags, json_extract(payload,'$.favorite') favorite,
        json_extract(payload,'$.attachment.name') filename,
        1+COALESCE(json_array_length(payload,'$.attachment.more'),0) files FROM studio_items WHERE """ + where +
        """ ORDER BY COALESCE(json_extract(payload,'$.favorite'),0) DESC,
        COALESCE(json_extract(payload,'$.last_used'),created) DESC,id DESC LIMIT 20 OFFSET ?""",
        (*params, 20*(page-1))).fetchall()
    return dict(items=[dict(r) for r in rows], page=page, pages=pages, total=total)


def save_template(c, data):
    ident = studio_text(data, 'id', 100, required=False)
    prior = item(c, ident) if ident else {}
    title = studio_text(data, 'title', 160, required=False)
    text = studio_text(data, 'text', 12000, required=False)
    attachment = chosen_attachment(c, data, prior.get('attachment'))
    rich = clean_rich(data.get('rich'))
    if not (text or attachment or (rich and '<img ' in rich)):
        raise ValueError('Enter content or attach a document.')
    title = title or (attachment or {}).get('name') or next(iter(text.splitlines()), 'Lesson material')[:160]
    payload = dict(prior, title=title, text=text, rich=rich, attachment=attachment,
                   tags=studio_text(data, 'tags', 200, required=False), updated=time.time())
    return studio_save(c, KIND, OWNER, payload, ident or None)


def copy_sent_material(c, data):
    # Only teacher-authored content is copied, not student notes or annotations.
    row = c.execute("SELECT payload FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",
                    (studio_text(data, 'owner', 100), studio_text(data, 'id', 100))).fetchone()
    if not row:
        raise LookupError('Material not found.')
    source = json.loads(row['payload'])
    if source.get('library_id') and c.execute(
            'SELECT 1 FROM studio_items WHERE id=? AND kind=? AND owner=?',
            (source['library_id'], KIND, OWNER)).fetchone():
        return source['library_id']
    source_id = studio_text(data, 'id', 100)
    existing = c.execute("SELECT id FROM studio_items WHERE kind=? AND owner=? AND json_extract(payload,'$.source_id')=?",
                         (KIND, OWNER, source_id)).fetchone()
    if existing:
        return existing['id']
    content = {key: source.get(key) for key in CONTENT_FIELDS}
    return studio_save(c, KIND, OWNER, dict(content, source_id=source_id, tags='', updated=time.time()))


def assignment_selection(data):
    ids, owners = data.get('ids'), data.get('owners')
    if not isinstance(ids, list) or not isinstance(owners, list) or not (1 <= len(ids) <= 20 and 1 <= len(owners) <= 20):
        raise ValueError('Choose materials and students (up to 20 each).')
    if any(not isinstance(value, str) or not 1 <= len(value) <= 100 for value in ids+owners):
        raise ValueError('Invalid selection.')
    ids, owners = list(dict.fromkeys(ids)), list(dict.fromkeys(owners))
    if len(ids)*len(owners) > 40:
        raise ValueError('Assign at most 40 materials at once.')
    lesson = studio_text(data, 'lesson_id', 100, required=False)
    if lesson and len(owners) != 1:
        raise ValueError('Choose one student for a specific lesson.')
    return ids, owners, lesson


def assignment_links(c, owners, lesson):
    links = {}
    for owner in owners:
        row = c.execute("SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'", (owner,)).fetchone()
        if not row:
            raise LookupError('Student not found.')
        links[owner] = material_lesson_link(c, owner, lesson, None)
    return links


def assign_templates(c, data):
    ids, owners, lesson = assignment_selection(data)
    links = assignment_links(c, owners, lesson)
    count = 0
    for ident in ids:
        template = item(c, ident)
        if template.get('archived'):
            raise ValueError('Restore the archived material before assigning.')
        for owner, (day, start) in links.items():
            exists = c.execute("""SELECT 1 FROM studio_items WHERE kind='lesson_material' AND owner=?
                AND json_extract(payload,'$.library_id')=? AND COALESCE(json_extract(payload,'$.lesson_id'),'')=?""",
                (owner, ident, lesson)).fetchone()
            if exists:
                continue
            payload = {key: template.get(key) for key in CONTENT_FIELDS}
            payload.update(library_id=ident, lesson_id=lesson, lesson_date=day, lesson_start=start, updated=time.time())
            delivery = studio_save(c, 'lesson_material', owner, payload)
            queue_content_notification(c, 'material_notice', delivery, owner=owner)
            count += 1
        template['last_used'] = time.time()
        studio_save(c, KIND, OWNER, template, ident)
    return count


def delete_templates(c, data):
    ids = data.get('ids', [data.get('id')])
    if not isinstance(ids, list) or not 1 <= len(ids) <= 20:
        raise ValueError('Choose up to 20 materials.')
    if any(not isinstance(ident, str) or not 1 <= len(ident) <= 100 for ident in ids):
        raise ValueError('Invalid selection.')
    ids = list(dict.fromkeys(ids))
    # Validate the entire selection first; never delete deliveries or lesson notes.
    for ident in ids:
        item(c, ident)
    c.executemany('DELETE FROM studio_items WHERE id=? AND kind=? AND owner=?',
                  [(ident, KIND, OWNER) for ident in ids])
    return len(ids)


def mutate(c, data):
    action = data.get('action')
    if action == 'save':
        return dict(id=save_template(c, data))
    if action == 'copy_sent':
        return dict(id=copy_sent_material(c, data))
    if action == 'assign':
        return dict(assigned=assign_templates(c, data))
    if action == 'delete':
        return dict(deleted=delete_templates(c, data))
    ident = studio_text(data, 'id', 100)
    saved = item(c, ident)
    if action == 'duplicate':
        return dict(id=studio_save(c, KIND, OWNER, dict(saved, source_id=None, archived=False, favorite=False, last_used=0)))
    if action not in ('archive', 'favorite') or type(data.get('value')) is not bool:
        raise ValueError('Invalid action.')
    saved['archived' if action == 'archive' else 'favorite'] = data['value']
    studio_save(c, KIND, OWNER, saved, ident)
    return dict(id=ident)


def register_routes(app):
    @app.route('/api/admin/material-library', methods=['GET','POST'])
    @context.teacher_required('Admin access required.')
    def teacher_material_library():
        if context.review_request():
            return context.error('Unavailable in review mode.', 403)
        try:
            with context.db() as c:
                if request.method == 'POST':
                    c.execute('BEGIN IMMEDIATE')
                    result = mutate(c, context.body())
                    c.commit()
                elif request.args.get('id'):
                    ident = request.args['id']
                    result = dict(item=item(c, ident))
                    if deferred_request():
                        result['item']['attachment'] = deferred_attachment(
                            result['item'].get('attachment'), 'library_id', ident)
                else:
                    result = list_items(c, request.args)
                return private_json(**result)
        except LookupError as exc:
            return context.error(str(exc), 404)
        except StudioActionError as exc:
            return context.error(str(exc), exc.status)
        except (ValueError, TypeError, KeyError):
            return context.error('Check the material and student selection.', 400)
