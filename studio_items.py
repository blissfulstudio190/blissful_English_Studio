"""Shared validation and persistence for owner-scoped studio items.

Callers own the database connection, authorization and transaction.
"""
import base64
import json
import secrets
import time
from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED


class StudioActionError(ValueError):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def decode_item(row):
    return dict(json.loads(row['payload']), id=row['id'], kind=row['kind'], owner=row['owner'], created=row['created'])


def studio_read(c, kind=None, owner=None, *, exclude_kinds=(), limit=None, payload_match=None,
                attachments=True):
    clauses = []
    params = []
    if kind is not None:
        clauses.append('kind=?')
        params.append(kind)
    if owner is not None:
        clauses.append('owner=?')
        params.append(owner)
    if exclude_kinds:
        clauses.append('kind NOT IN (' + ','.join('?' for _ in exclude_kinds) + ')')
        params.extend(exclude_kinds)
    if payload_match is not None:
        clauses.append('json_extract(payload,?)=?')
        params.extend(payload_match)
    # Leave a lesson note's file on the server when the caller only needs its name.
    payload = 'payload' if attachments else (
        "CASE WHEN kind='note' THEN json_remove(payload,'$.attachment.data') ELSE payload END AS payload")
    query = f'SELECT id,kind,owner,{payload},created FROM studio_items'
    if clauses:
        query += ' WHERE ' + ' AND '.join(clauses)
    query += ' ORDER BY created DESC'
    if limit is not None:
        query += ' LIMIT ?'
        params.append(limit)
    return [decode_item(row) for row in c.execute(query, params)]


def studio_save(c, kind, owner, payload, ident=None):
    ident = ident or secrets.token_hex(16)
    result = c.execute("""
        INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET payload=excluded.payload
        WHERE studio_items.owner=excluded.owner AND studio_items.kind=excluded.kind
        """, (ident, kind, owner, json.dumps(payload, ensure_ascii=False), time.time()))
    if result.rowcount != 1:
        raise ValueError('Item not found.')
    return ident


def studio_text(x, k, n=4000, required=True):
    value = x.get(k, '')
    if not isinstance(value, str) or len(value) > n or (required and not value.strip()):
        raise ValueError('Invalid ' + k + '.')
    return value.strip()


def studio_attachment(x):
    a=x.get('attachment')
    if not a: return None
    if not isinstance(a,dict): raise ValueError('Invalid attachment.')
    name=studio_text(a,'name',120); data=a.get('data',''); ext=name.rsplit('.',1)[-1].lower()
    if ext not in ('pdf','png','jpg','jpeg','txt','docx','xlsx','pptx') or not isinstance(data,str) or len(data)>UPLOAD_MAX_ENCODED: raise ValueError('Choose a supported file up to 3 MB.')
    raw=base64.b64decode(data,validate=True)
    if len(raw)>UPLOAD_MAX_BYTES: raise ValueError('File exceeds 3 MB.')
    return {'name':name,'data':data}
