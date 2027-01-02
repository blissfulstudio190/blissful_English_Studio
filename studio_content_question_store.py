"""SQLite storage and lease management for public-content question banks."""
import json
import uuid

from studio_content_question_rules import LEVELS, clean_level, passage_sources, source_candidates, source_key

MAX_ATTEMPTS = 3
RETRY_SECONDS = 600


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS studio_content_questions(
        post_id TEXT NOT NULL, cut_id TEXT NOT NULL, source_key TEXT NOT NULL,
        data TEXT, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        retry_at REAL NOT NULL DEFAULT 0, claim TEXT, revision INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(post_id,cut_id,source_key))""")


def get_post(c, ident):
    row = c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone()
    return json.loads(row[0]) if row else None


def bank_rows(c, ident, post):
    schema(c)
    cached={(r['cut_id'],r['source_key']):r for r in c.execute(
        'SELECT * FROM studio_content_questions WHERE post_id=?',(ident,))}
    rows=[]
    for cut,text in passage_sources(post):
        row=cached.get((cut,source_key(text)))
        rows.append(dict(id=cut,source=text,revision=row['revision'] if row else 0,
                         state=row['state'] if row else 'pending',
                         levels=json.loads(row['data']) if row and row['data'] else None))
    return rows


def published_posts(c):
    return c.execute("""SELECT id,payload FROM studio_items WHERE kind='daily_marketing'
        AND owner='public_marketing' AND json_type(payload,'$.published')='true' ORDER BY created DESC""")


def generation_coverage(c):
    """Read only public source/version state; missing current rows count as pending."""
    counts = dict(public_posts=0, eligible_posts=0, eligible_passages=0, ready=0,
                  pending=0, running=0, failed=0, excluded_no_source=0,
                  excluded_read_only=0, excluded_other=0)
    cached = {}
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_content_questions'").fetchone():
        cached = {(r['post_id'],r['cut_id'],r['source_key']):r['state'] for r in c.execute(
            'SELECT post_id,cut_id,source_key,state FROM studio_content_questions')}
    for post in published_posts(c):
        counts['public_posts'] += 1
        eligible = False
        for cut,text,reason in source_candidates(json.loads(post['payload'])):
            if reason:
                counts['excluded_'+reason] += 1
                continue
            eligible = True
            counts['eligible_passages'] += 1
            state = cached.get((post['id'],cut,source_key(text)), 'pending')
            counts[state] += 1
        counts['eligible_posts'] += int(eligible)
    return counts


def claim_next(c, stamp):
    """Lease one unchanged passage, avoiding duplicate work across workers."""
    schema(c)
    c.execute('BEGIN IMMEDIATE')
    try:
        # A dead process must not reserve a passage indefinitely.
        c.execute("UPDATE studio_content_questions SET state=CASE WHEN attempts>=3 THEN 'failed' ELSE 'pending' END,claim=NULL WHERE state='running' AND retry_at<=?",(stamp,))
        waiting=False
        for post in published_posts(c).fetchall():
            for cut,text in passage_sources(json.loads(post['payload'])):
                key=source_key(text); ident=post['id']
                c.execute("""INSERT OR IGNORE INTO studio_content_questions(post_id,cut_id,source_key,state)
                    VALUES(?,?,?,'pending')""",(ident,cut,key))
                row=c.execute('SELECT state,attempts,retry_at FROM studio_content_questions WHERE post_id=? AND cut_id=? AND source_key=?',
                              (ident,cut,key)).fetchone()
                if row['state']=='running' or row['state']=='pending' and row['retry_at']>stamp:
                    waiting=True
                if row['state']!='pending' or row['retry_at']>stamp or row['attempts']>=MAX_ATTEMPTS:
                    continue
                token=uuid.uuid4().hex
                c.execute("""UPDATE studio_content_questions SET state='running',claim=?,retry_at=?,attempts=attempts+1
                    WHERE post_id=? AND cut_id=? AND source_key=?""",(token,stamp+180,ident,cut,key))
                c.commit()
                return (ident,cut,text,key,token),True
        c.commit()
        return None,waiting
    except Exception:
        c.rollback()
        raise


def finish(c, job, data, stamp):
    ident,cut,text,key,token=job
    schema(c)
    c.execute('BEGIN IMMEDIATE')
    try:
        # The lease and source version prevent late results replacing teacher edits.
        post=get_post(c,ident)
        unchanged=bool(post and post.get('published') is True and (cut,text) in passage_sources(post))
        if data is not None and unchanged:
            c.execute("""UPDATE studio_content_questions SET data=?,state='ready',claim=NULL,revision=revision+1
                WHERE post_id=? AND cut_id=? AND source_key=? AND claim=?""",
                      (json.dumps(data,ensure_ascii=False),ident,cut,key,token))
        else:
            c.execute("""UPDATE studio_content_questions SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'pending' END,
                retry_at=?,claim=NULL WHERE post_id=? AND cut_id=? AND source_key=? AND claim=?""",
                      (MAX_ATTEMPTS,stamp+RETRY_SECONDS,ident,cut,key,token))
        c.commit()
    except Exception:
        c.rollback()
        raise


def regenerate_post(c, ident, post, body):
    """Queue every current passage atomically, retaining existing data during refresh."""
    if post.get('published') is not True:
        raise ValueError('공개 콘텐츠의 문제만 생성할 수 있어요.')
    rows=bank_rows(c,ident,post)
    expected=[dict(id=r['id'],revision=r['revision'],source=r['source']) for r in rows]
    if not expected or body.get('passages') != expected:
        raise ValueError('원문 또는 문제가 변경되었어요. 다시 열어 주세요.')
    for row in rows:
        # An already queued/running passage will produce the requested new bank.
        if row['state'] in ('pending','running') and c.execute(
            'SELECT 1 FROM studio_content_questions WHERE post_id=? AND cut_id=? AND source_key=?',
            (ident,row['id'],source_key(row['source']))).fetchone():
            continue
        c.execute("""INSERT INTO studio_content_questions(post_id,cut_id,source_key,state,revision)
            VALUES(?,?,?,'pending',1)
            ON CONFLICT(post_id,cut_id,source_key) DO UPDATE SET state='pending',attempts=0,
            retry_at=0,claim=NULL,revision=revision+1""",(ident,row['id'],source_key(row['source'])))


def teacher_change(c, ident, post, body):
    if body.get('action')=='regenerate_post':
        return regenerate_post(c,ident,post,body)
    cut=body.get('cut_id'); text=dict(passage_sources(post)).get(cut)
    if text is None or body.get('source')!=text:
        raise ValueError('원문이 변경되었어요. 다시 열어 주세요.')
    key=source_key(text); schema(c)
    row=c.execute('SELECT * FROM studio_content_questions WHERE post_id=? AND cut_id=? AND source_key=?',(ident,cut,key)).fetchone()
    if type(body.get('revision')) is not int or body['revision'] != (row['revision'] if row else 0):
        raise ValueError('문제가 변경되었어요. 다시 열어 주세요.')
    action=body.get('action')
    if action=='regenerate':
        if post.get('published') is not True:
            raise ValueError('공개 콘텐츠의 문제만 생성할 수 있어요.')
        c.execute("""INSERT INTO studio_content_questions(post_id,cut_id,source_key,state) VALUES(?,?,?,'pending')
             ON CONFLICT(post_id,cut_id,source_key) DO UPDATE SET state='pending',attempts=0,retry_at=0,claim=NULL,revision=revision+1""",(ident,cut,key))
        return
    level=body.get('level')
    if action not in ('edit','delete') or level not in LEVELS or not row or not row['data']:
        raise ValueError('먼저 문제를 생성해 주세요.')
    bank=json.loads(row['data'])
    bank[level]=None if action=='delete' else clean_level(body.get('value'),text,level)
    c.execute("""UPDATE studio_content_questions SET data=?,state='ready',claim=NULL,revision=revision+1
        WHERE post_id=? AND cut_id=? AND source_key=?""",(json.dumps(bank,ensure_ascii=False),ident,cut,key))


