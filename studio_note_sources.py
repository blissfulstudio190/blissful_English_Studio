"""Student-visible material that a student may copy into a private note."""
import json

from studio_items import StudioActionError
from studio_learning_insights import short_text, table_exists

SOURCE_KINDS = ('note', 'lesson_material', 'speaking', 'journal')
LIMIT = 40


def studio_sources(c, owner, kind, ident):
    """Read allowlisted fields only. Teacher-only records use other item kinds."""
    columns = """i.id,COALESCE(json_extract(i.payload,'$.title'),'') title,
        COALESCE(json_extract(i.payload,'$.text'),'') text,
        COALESCE(json_extract(i.payload,'$.hw_today'),'') homework,
        COALESCE(json_extract(i.payload,'$.attachment.name')||CASE WHEN json_array_length(i.payload,'$.attachment.more')>0
            THEN ' 외 '||json_array_length(i.payload,'$.attachment.more')||'개' ELSE '' END,'') file,
        COALESCE(b.date,json_extract(i.payload,'$.lesson_date'),'') day"""
    if ident:
        columns += ",COALESCE(json_extract(i.payload,'$.rich'),'') rich"
    # A student's own version of a Lesson Note replaces the original here.
    columns += """,(SELECT e.payload FROM studio_items e WHERE i.kind='note' AND e.owner=i.owner
        AND e.kind='student_lesson_note_edit' AND json_extract(e.payload,'$.note_id')=i.id
        ORDER BY e.created DESC LIMIT 1) edit"""
    rows = c.execute(f"""SELECT {columns} FROM studio_items i
        LEFT JOIN bookings b ON b.id=json_extract(i.payload,'$.booking') AND b.student_id=i.owner
        WHERE i.owner=? AND i.kind=? {'AND i.id=?' if ident else ''}
        ORDER BY day DESC,i.created DESC LIMIT {LIMIT}""", (owner, kind, *([ident] if ident else [])))
    label = '수업 일지' if kind == 'note' else '수업 자료'
    for row in rows:
        edit = json.loads(row['edit']) if row['edit'] else None
        text, homework = (edit.get('text', ''), edit.get('hw_today', '')) if edit else (row['text'], row['homework'])
        parts = [text]
        if kind == 'note' and homework:
            parts.append('Homework\n' + homework)
        item = dict(id=row['id'], title=row['title'] or label, day=row['day'], text='\n\n'.join(filter(None, parts)),
                    file=row['file'] if kind == 'lesson_material' else '')
        if ident:
            item['rich'] = row['rich'] if len(parts) == 1 and not edit else ''
        yield item


def speaking_sources(c, owner, ident):
    if not table_exists(c, 'speaking_answers'):
        return
    attempt, _, position = ident.rpartition(':')
    if ident and not position.isdecimal():
        return
    rows = c.execute(f"""SELECT a.attempt,a.position,a.details,r.summary,
        date(r.created+32400,'unixepoch') day FROM speaking_answers a
        JOIN speaking_results r ON r.owner=a.owner AND r.attempt=a.attempt
        WHERE a.owner=? {'AND a.attempt=? AND a.position=?' if ident else ''}
        ORDER BY r.created DESC,a.position LIMIT {LIMIT}""",
                     (owner, *([attempt, int(position)] if ident else [])))
    for row in rows:
        details, exam = json.loads(row['details']), json.loads(row['summary']).get('exam')
        parts = [details.get('question', '')]
        for label, key in (('My Answer', 'transcript'), ('After Edit', 'corrected'), ('Suggested Answer', 'suggested')):
            if details.get(key):
                parts.append(label + '\n' + details[key])
        name = 'OPIc' if exam == 'opic' else 'TOEIC Speaking'
        yield dict(id=f"{row['attempt']}:{row['position']}", title=f"{name} · {row['position'] + 1}번",
                   day=row['day'] or '', text='\n\n'.join(filter(None, parts)), file='', rich='')


def journal_sources(c, owner, ident):
    if not table_exists(c, 'private_diary') or not table_exists(c, 'diary_titles'):
        return
    rows = c.execute(f"""SELECT d.day,d.original,d.corrected,COALESCE(t.title,'') title FROM private_diary d
        LEFT JOIN diary_titles t ON t.owner=d.owner AND t.day=d.day
        WHERE d.owner=? {'AND d.day=?' if ident else ''} ORDER BY d.day DESC LIMIT {LIMIT}""",
                     (owner, *([ident] if ident else [])))
    for row in rows:
        yield dict(id=row['day'], title=row['title'] or '일기', day=row['day'][:10],
                   text=row['corrected'] or row['original'], file='', rich='')


def note_sources(c, owner, kind, ident='', query=''):
    if kind not in SOURCE_KINDS:
        raise ValueError('가져올 자료를 확인해 주세요.')
    if kind == 'speaking':
        items = speaking_sources(c, owner, ident)
    elif kind == 'journal':
        items = journal_sources(c, owner, ident)
    else:
        items = studio_sources(c, owner, kind, ident)
    if ident:
        item = next(items, None)
        if not item:
            raise StudioActionError('자료를 찾을 수 없어요.', 404)
        return item
    terms = query.lower().split()
    return [dict(id=item['id'], title=item['title'], day=item['day'], file=item['file'],
                 preview=short_text(item['text'], 140))
            for item in items if all(term in (item['title'] + ' ' + item['day'] + ' ' + item['text']).lower() for term in terms)]
