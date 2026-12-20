"""Editable question overrides and reports. Raw student answers never enter the bank."""
import json
import re
import time

from studio_speaking_results import ensure_table
from studio_question_rules import identifier, fields_for, NEW, REASONS


def tables(db):
    ensure_table(db)
    db.execute("""CREATE TABLE IF NOT EXISTS mock_questions(
        id TEXT PRIMARY KEY, fields TEXT NOT NULL, version INTEGER NOT NULL, modified INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS mock_reports(
        id TEXT NOT NULL, owner TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        reason TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(id,owner))""")


def aggregates(db):
    # One observation per distinct student per question. Avoid repeated practice dominating a level.
    rows = db.execute("""WITH attempts AS (
        SELECT r.owner, json_extract(t.value,'$.id') AS item,
        CASE WHEN json_extract(t.value,'$.recorded')=0
              OR EXISTS(SELECT 1 FROM json_each(t.value,'$.issues') WHERE value IN ('task','transcript_match'))
             THEN 1 ELSE 0 END AS needs_work,
        row_number() OVER(PARTITION BY r.owner,json_extract(t.value,'$.id')
                          ORDER BY r.created DESC,r.rowid DESC) AS rn
        FROM speaking_results r,json_each(r.summary,'$.tasks') t
        WHERE json_extract(r.summary,'$.mode')='exam'
          AND json_extract(t.value,'$.id') IS NOT NULL
          AND json_extract(t.value,'$.assessed')=1
    ) SELECT item, count(*), sum(needs_work) FROM attempts WHERE rn=1 GROUP BY item""")
    # Zero means insufficient evidence. Ten distinct students are required
    # before manual curation can fall back to an empirical difficulty band.
    return {key:dict(count=n,needs=bad,level=(3 if bad/n>=.6 else 1 if bad/n<=.2 else 2) if n>=10 else 0)
            for key,n,bad in rows if key}


def bank(db, today, admin=False):
    tables(db)
    # Student clients get inferred levels after the sample threshold, never
    # individual attempts, class sizes, report authors or unresolved reports.
    stats = aggregates(db)
    changes = [dict(json.loads(fields),id=key,version=version) for key,fields,version in
               db.execute('SELECT id,fields,version FROM mock_questions ORDER BY id')]
    result = dict(edition=max(0,(today.year-2027)*12+today.month), changes=changes,
                  levels={k:v['level'] for k,v in stats.items() if v['level']})
    if admin:
        reports = {}
        for key,reason,n in db.execute('SELECT id,reason,count(*) FROM mock_reports GROUP BY id,reason'):
            reports.setdefault(key,{})[reason]=n
        result.update(stats=stats,reports=reports)
    return result


def report(db, owner, data):
    key = identifier(data.get('id'))
    reason = data.get('reason')
    if reason not in REASONS:
        raise ValueError('Invalid reason')
    tables(db)
    # A second report by the same learner replaces the first reason.
    with db:
        db.execute('BEGIN IMMEDIATE')
        count=db.execute('SELECT count(*) FROM mock_reports WHERE owner=? AND created>?',
                         (owner,time.time()-86400)).fetchone()[0]
        if count>=30:
            raise ValueError('Daily limit')
        db.execute('INSERT OR REPLACE INTO mock_reports VALUES (?,?,?,?)',(key,owner,reason,int(time.time())))


def new_key(db,kind):
    if kind not in NEW:
        raise ValueError('Invalid pool')
    # Lower indices are reserved for the bundled editions. Keep disabled
    # IDs allocated so previously saved retries never point to a different task.
    used={r[0] for r in db.execute('SELECT id FROM mock_questions WHERE id LIKE ?', (kind+':%',))}
    return next((f'{kind}:{i}#0' for i in range(500,1000) if f'{kind}:{i}#0' not in used),None)


def change(db,data):
    tables(db)
    with db:
        db.execute('BEGIN IMMEDIATE')
        key=identifier(new_key(db,data['new']) if data.get('new') else data.get('id'))
        # Revision comparison and report resolution share one SQLite write
        # lock to prevent stale edits overwriting a different review.
        current=db.execute('SELECT version FROM mock_questions WHERE id=?',(key,)).fetchone()
        version=current[0] if current else 0
        if data.get('version',0)!=version:
            raise RuntimeError('Revision conflict')
        fields=fields_for(data,key)
        if re.search(r':[5-9][0-9]{2}#',key) and not fields['prompt']:
            raise ValueError('Missing new prompt')
        if fields['prompt'] and not key.startswith('toss:picture:'):
            match=db.execute("""SELECT 1 FROM mock_questions WHERE id<>? AND
                lower(json_extract(fields,'$.prompt'))=lower(?) AND json_extract(fields,'$.disabled')=0""",
                (key,fields['prompt'])).fetchone()
            if match and not fields['disabled']:
                raise ValueError('Duplicate prompt')
        db.execute('INSERT OR REPLACE INTO mock_questions VALUES(?,?,?,?)',
                   (key,json.dumps(fields),version+1,int(time.time())))
        if data.get('resolve') is True:
            db.execute('DELETE FROM mock_reports WHERE id=?',(key,))
    return key
