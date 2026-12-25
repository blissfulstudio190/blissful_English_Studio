"""Optional dictionary fields and folders for a learner's saved expressions.

Everything lives in the existing owner-scoped item payload, so older entries
stay valid and no schema change is needed.
"""
import re

from studio_items import studio_text

DETAIL_LIMITS = dict(pronunciation=120, part_of_speech=40, context_meaning=300,
                     example=500, example_translation=500, source_sentence=600)
FOLDER_LIMIT = 40


def normalized(value):
    return ' '.join(str(value or '').casefold().split())


def folder_name(data):
    """Return a single-line folder name, or an empty string for the default notebook."""
    return ' '.join(studio_text(data, 'folder', FOLDER_LIMIT, required=False).split())


def dictionary_details(data):
    """Validate the fields that the dictionary supplies along with an expression."""
    details = {key: studio_text(data, key, limit, required=False) for key, limit in DETAIL_LIMITS.items()}
    folder = folder_name(data)
    if folder:
        details['folder'] = folder
    return {key: value for key, value in details.items() if value}


def _glosses(meaning):
    return {normalized(part) for part in re.split(r'[,;/·]', str(meaning or ''))} - {''}


def same_meaning(first, second):
    """Treat reordered or partly repeated glosses as one sense of a word."""
    return normalized(first) == normalized(second) or bool(_glosses(first) & _glosses(second))


def saved_expressions(c, owner, expressions):
    """List the saved senses for these expressions, including older entries."""
    wanted = {normalized(value) for value in expressions}
    rows = c.execute("""SELECT json_extract(payload,'$.expression') expression, json_extract(payload,'$.meaning') meaning
                        FROM studio_items WHERE kind='vocab' AND owner=?""", (owner,))
    return [dict(expression=row['expression'], meaning=row['meaning'] or '')
            for row in rows if normalized(row['expression']) in wanted]


def vocabulary_folders(c, owner):
    rows = c.execute("""SELECT DISTINCT json_extract(payload,'$.folder') folder FROM studio_items
                        WHERE kind='vocab' AND owner=?""", (owner,))
    return sorted(row['folder'] for row in rows if row['folder'])
