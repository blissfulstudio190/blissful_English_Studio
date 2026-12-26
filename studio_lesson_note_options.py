"""Optional homework and reusable material metadata shared by draft and note saves."""
import json
from datetime import date
from studio_attachment_files import combined_attachment
from studio_items import studio_text
from studio_schedule import mins


def library_selection(data, prior):
    if 'library_material_id' in data:
        return studio_text(data, 'library_material_id', 100, required=False)
    return prior.get('library_material_id', '')


def homework_options(data, prior):
    goal = studio_text(data, 'hw_goal', 12, required=False) if 'hw_goal' in data else prior.get('hw_goal', '')
    deadline = studio_text(data, 'hw_deadline', 10, required=False) if 'hw_deadline' in data else prior.get('hw_deadline', '')
    if goal not in ('', 'read', 'listen', 'shadow', 'write'):
        raise ValueError('Choose a valid homework goal.')
    if deadline and date.fromisoformat(deadline).isoformat() != deadline:
        raise ValueError('Choose a valid homework deadline.')
    return dict(hw_goal=goal, hw_deadline=deadline)


def apply_library_attachment(db, payload, prior, data):
    ident = payload.get('library_material_id')
    if not ident or ident == prior.get('library_material_id'):
        return
    row = db.execute("""SELECT payload FROM studio_items WHERE kind='teacher_material_template'
        AND owner='teacher_material_library' AND id=?""", (ident,)).fetchone()
    if not row:
        raise ValueError('Library material not found.')
    template = json.loads(row['payload'])
    if template.get('archived'):
        raise ValueError('Restore the archived material first.')
    if template.get('attachment'):
        # The note keeps its own files; the library's are added after them.
        payload['attachment'] = combined_attachment(db, payload.get('attachment'), template['attachment'])




def draft_lesson_date(draft, prior):
    result = {key: studio_text(draft, key, size, required=False) if key in draft else prior[key]
              for key, size in [('lesson_date', 10), ('lesson_start', 5)] if key in draft or key in prior}
    day, start = result.get('lesson_date'), result.get('lesson_start')
    if day and date.fromisoformat(day).isoformat() != day:
        raise ValueError('Choose a valid lesson date.')
    if start:
        mins(start)
    return result
