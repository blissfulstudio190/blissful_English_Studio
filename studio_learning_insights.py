"""Owner-scoped learning insights, navigation search and vocabulary review.

Reuses existing lessons, journal entries, garden credits and vocabulary.
No provider calls, private teacher notes, recording content or duplicate notebook.
"""
from datetime import timedelta
import json
import re

from flask import jsonify, request

GOAL_FIELDS=('read','listen','write','shadow')
REVIEW_INTERVALS=(1,3,7,14,30)


def init_learning_insights(c):
    c.execute("""CREATE TABLE IF NOT EXISTS student_daily_goals(
        owner TEXT PRIMARY KEY, read INTEGER NOT NULL, listen INTEGER NOT NULL, write INTEGER NOT NULL)""")
    if 'shadow' not in {row[1] for row in c.execute('PRAGMA table_info(student_daily_goals)')}:
        c.execute('ALTER TABLE student_daily_goals ADD COLUMN shadow INTEGER NOT NULL DEFAULT 1')
    c.execute("""CREATE TABLE IF NOT EXISTS vocab_review_schedule(
        item_id TEXT PRIMARY KEY, stage INTEGER NOT NULL, next_review TEXT NOT NULL, last_review TEXT NOT NULL)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS daily_goals_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM student_daily_goals WHERE owner=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS vocab_review_item_deleted
        AFTER DELETE ON studio_items WHEN OLD.kind='vocab' BEGIN
        DELETE FROM vocab_review_schedule WHERE item_id=OLD.id; END""")


def daily_goals(c,owner):
    row=c.execute('SELECT read,listen,write,shadow FROM student_daily_goals WHERE owner=?',(owner,)).fetchone()
    return dict(row) if row else {key:1 for key in GOAL_FIELDS}


def save_goals(c,owner,values):
    if isinstance(values, dict) and 'shadow' not in values:
        values = dict(values, shadow=daily_goals(c, owner)['shadow'])
    if not isinstance(values,dict) or any(type(values.get(k)) is not int or not 0<=values[k]<=10 for k in GOAL_FIELDS):
        raise ValueError('각 목표는 0–10회로 설정해 주세요.')
    c.execute("""INSERT INTO student_daily_goals(owner,read,listen,write,shadow) VALUES(?,?,?,?,?) ON CONFLICT(owner)
        DO UPDATE SET read=excluded.read,listen=excluded.listen,write=excluded.write,shadow=excluded.shadow""",
        (owner,*(values[k] for k in GOAL_FIELDS)))
    return daily_goals(c,owner)


def next_lesson(c,owner,current):
    day=current.date().isoformat(); clock=current.strftime('%H:%M')
    row=c.execute("""SELECT id,date,start,end,duration FROM bookings WHERE student_id=?
        AND status IN ('paid','demo') AND (date>? OR (date=? AND end>?))
        ORDER BY date,start LIMIT 1""",(owner,day,day,clock)).fetchone()
    return dict(row) if row else None


def table_exists(c,name):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None


def recent_week(c,owner,current,*,journal=False):
    today=current.date(); start=today-timedelta(days=6)
    days={ (start+timedelta(days=i)).isoformat():dict(read=0,listen=0,shadow=0,homework=0,lessons=0,minutes=0,**({'write':0} if journal else {})) for i in range(7)}
    for row in c.execute("""SELECT day,activity,COUNT(*) n FROM learning_garden WHERE owner=?
        AND day BETWEEN ? AND ? GROUP BY day,activity""",(owner,start.isoformat(),today.isoformat())):
        if row['activity'] in ('read','listen','shadow','homework'):days[row['day']][row['activity']]=row['n']
    for row in c.execute("""SELECT date,COUNT(*) n,COALESCE(SUM(duration),0) minutes FROM bookings
        WHERE student_id=? AND status IN ('paid','demo') AND date BETWEEN ? AND ?
        AND (date<? OR end<=?) GROUP BY date""",(owner,start.isoformat(),today.isoformat(),today.isoformat(),current.strftime('%H:%M'))):
        days[row['date']].update(lessons=row['n'],minutes=row['minutes'])
    if journal and table_exists(c,'private_diary'):
        for row in c.execute("""SELECT substr(day,1,10) day,COUNT(*) n FROM private_diary
            WHERE owner=? AND day>=? AND day<? AND TRIM(original)<>'' GROUP BY substr(day,1,10)""",
            (owner,start.isoformat(),(today+timedelta(days=1)).isoformat())):
            if row['day'] in days:days[row['day']]['write']=row['n']
    rows=[dict(date=day,**values) for day,values in days.items()]
    total={key:sum(row[key] for row in rows) for key in rows[0] if key!='date'}
    total['active_days']=sum(any(row[k] for k in row if k!='date') for row in rows)
    return dict(start=start.isoformat(),end=today.isoformat(),days=rows,total=total)


def vocab_review_due(c,owner,day,*,items=False):
    args=(owner,len(REVIEW_INTERVALS),day)
    where=""" FROM studio_items i LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
        WHERE i.owner=? AND i.kind='vocab' AND COALESCE(v.stage,0)<? AND COALESCE(v.next_review,'')<=?"""
    count=c.execute('SELECT COUNT(*)'+where,args).fetchone()[0]
    if not items:return count
    rows=[]
    for row in c.execute('SELECT i.id, i.payload, COALESCE(v.stage,0) stage'+where+
        ' ORDER BY COALESCE(v.next_review,\'\'),i.created,i.id LIMIT 20',args):
        value=json.loads(row['payload'])
        rows.append(dict(id=row['id'],expression=value.get('expression',''),meaning=value.get('meaning',''),stage=row['stage']))
    return dict(due=count,items=rows)


def mastered_vocab_ids(c,owner):
    return {r[0] for r in c.execute("""SELECT v.item_id FROM vocab_review_schedule v
        JOIN studio_items i ON i.id=v.item_id WHERE i.owner=? AND i.kind='vocab' AND v.stage>=?""",
        (owner,len(REVIEW_INTERVALS)))}


def set_vocab_mastered(c,owner,ident,mastered,today):
    if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND owner=? AND kind='vocab'",(ident,owner)).fetchone():
        raise LookupError('Notebook item not found.')
    if mastered:
        day=today.isoformat()
        c.execute("""INSERT INTO vocab_review_schedule VALUES(?,?,?,?) ON CONFLICT(item_id)
            DO UPDATE SET stage=excluded.stage,next_review=excluded.next_review,last_review=excluded.last_review""",
            (ident,len(REVIEW_INTERVALS),day,day))
    else:
        c.execute("DELETE FROM vocab_review_schedule WHERE item_id=?",(ident,))


def review_vocab(c,owner,data,today):
    ident,remembered,expected=data.get('id'),data.get('remembered'),data.get('stage')
    if not isinstance(ident,str) or len(ident)>100 or type(remembered) is not bool or type(expected) is not int:
        raise ValueError('복습 항목을 확인해 주세요.')
    row=c.execute("""SELECT COALESCE(v.stage,0) stage,COALESCE(v.next_review,'') next_review
        FROM studio_items i LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
        WHERE i.id=? AND i.owner=? AND i.kind='vocab'""",(ident,owner)).fetchone()
    if not row:raise LookupError('표현을 찾을 수 없습니다.')
    if row['stage']!=expected or row['stage']>=len(REVIEW_INTERVALS) or row['next_review']>today.isoformat():
        raise RuntimeError('이미 복습했거나 아직 복습 날짜가 되지 않았어요.')
    stage=expected+1 if remembered else 0
    interval=REVIEW_INTERVALS[min(stage-1,len(REVIEW_INTERVALS)-1)] if remembered else 1
    c.execute("""INSERT INTO vocab_review_schedule VALUES(?,?,?,?) ON CONFLICT(item_id)
        DO UPDATE SET stage=excluded.stage,next_review=excluded.next_review,last_review=excluded.last_review""",
        (ident,stage,(today+timedelta(days=interval)).isoformat(),today.isoformat()))


def student_insights(c,owner,current):
    week=recent_week(c,owner,current,journal=True)
    return dict(next_lesson=next_lesson(c,owner,current),week=week,goals=daily_goals(c,owner),
        today_counts={k:week['days'][-1][k] for k in GOAL_FIELDS},
        vocab_due=vocab_review_due(c,owner,current.date().isoformat()))


def recent_lesson_note(c,owner,*,homework=False):
    predicate=" AND COALESCE(json_extract(i.payload,'$.hw_today'),'')<>''" if homework else ''
    note=c.execute("""SELECT i.id,json_extract(i.payload,'$.booking') booking,
        COALESCE(json_extract(i.payload,'$.title'),'Lesson Note') title,
        json_extract(i.payload,'$.hw_today') homework,
        json_extract(i.payload,'$.teaching_materials') materials,
        COALESCE(b.date,json_extract(i.payload,'$.lesson_date'),'') date
        FROM studio_items i LEFT JOIN bookings b ON b.id=json_extract(i.payload,'$.booking') AND b.student_id=i.owner
        WHERE i.owner=? AND i.kind='note'"""+predicate+" ORDER BY date DESC,i.created DESC LIMIT 1",(owner,)).fetchone()
    return dict(note) if note else None


def recent_material_meta(c,owner):
    row=c.execute("""SELECT id,COALESCE(json_extract(payload,'$.title'),'Lesson Material') title
        FROM studio_items WHERE owner=? AND kind='lesson_material'
        ORDER BY COALESCE(json_extract(payload,'$.updated'),created) DESC LIMIT 1""",(owner,)).fetchone()
    return dict(row) if row else None


def teacher_insights(c,owner,current):
    # No private diary, Reader document, recording, private search, or goal data.
    return dict(next_lesson=next_lesson(c,owner,current),week=recent_week(c,owner,current),
        last_note=recent_lesson_note(c,owner))

def short_text(value,limit=160):
    return re.sub(r'\s+',' ',re.sub(r'<[^>]{1,200}>',' ',str(value or ''))).strip()[:limit]


def search_learning(c,owner,query,stamp):
    if not isinstance(query,str) or not 2<=len(query.strip())<=100:raise ValueError('검색어를 2–100자로 입력해 주세요.')
    q=query.strip().lower()
    result=[]
    # Match public student-facing fields only. Do not search attachment BLOBs,
    # teacher private notes, other students, community posts, or recordings.
    fields={
        'vocab':('expression','meaning'),
        'mistake':('after','before','explanation'),
        'scrap':('title','text','expression'),
        'note':('title','text','hw_today','hw_previous','teaching_materials'),
        'lesson_material':('title','text'),
    }
    for kind,names in fields.items():
        # These JSON paths come only from the static allowlist above.
        columns=','.join(f"json_extract(payload,'$.{name}') AS f{i}" for i,name in enumerate(names))
        conditions=' OR '.join(f"instr(lower(COALESCE(json_extract(payload,'$.{name}'),'')),?)>0" for name in names)
        for row in c.execute(f'SELECT id,{columns},json_extract(payload,\'$.booking\') booking FROM studio_items WHERE owner=? AND kind=? AND ({conditions}) ORDER BY created DESC LIMIT 8',
                             (owner,kind,*([q]*len(names)))):
            texts=[short_text(row[f'f{i}']) for i in range(len(names))]
            result.append(dict(kind=kind,id=row['id'],title=texts[0] or {'note':'수업 일지','lesson_material':'수업 자료','vocab':'단어장','mistake':'오답노트','scrap':'스크랩'}[kind],detail=next((v for v in texts[1:] if q in v.lower()),next((v for v in texts[1:] if v),'')),booking=row['booking']))
    if table_exists(c,'private_diary') and table_exists(c,'diary_titles'):
        for row in c.execute("""SELECT d.day,d.original,d.corrected,t.title FROM private_diary d LEFT JOIN diary_titles t
            ON t.owner=d.owner AND t.day=d.day WHERE d.owner=? AND
            (instr(lower(COALESCE(t.title,'')),?)>0 OR instr(lower(d.original),?)>0 OR instr(lower(d.corrected),?)>0)
            ORDER BY d.updated DESC LIMIT 8""",(owner,q,q,q)):
            result.append(dict(kind='journal',id=row['day'],title=short_text(row['title']) or row['day'][:10],detail=short_text(row['corrected'] or row['original'])))
    for row in c.execute("""SELECT id,name,filename FROM reader_library WHERE owner=? AND (expires IS NULL OR expires>?)
        AND (instr(lower(name),?)>0 OR instr(lower(filename),?)>0 OR instr(lower(pages),?)>0 OR instr(lower(folder),?)>0 OR instr(lower(tags),?)>0)
        ORDER BY accessed DESC LIMIT 8""",(owner,stamp,q,q,q,q,q)):
        result.append(dict(kind='document',id=row['id'],title=short_text(row['name']),detail=short_text(row['filename'])))
    return result


def register_learning_insights(app,*,db,member_id,body,error,now):
    @app.route('/api/learning/goals',methods=['GET','POST'])
    def goals():
        owner=member_id()
        if not owner:return error('Member sign-in required.',403)
        try:
            with db() as c:
                values=save_goals(c,owner,body()) if request.method=='POST' else daily_goals(c,owner)
                c.commit();response=jsonify(goals=values)
                response.headers['Cache-Control']='private, no-store';return response
        except (ValueError,TypeError) as exc:return error(str(exc),400)

    @app.route('/api/learning/vocab-review',methods=['GET','POST'])
    def vocab_review():
        owner=member_id()
        if not owner:return error('Member sign-in required.',403)
        try:
            with db() as c:
                today=now().date()
                if request.method=='POST':
                    c.execute('BEGIN IMMEDIATE');review_vocab(c,owner,body(),today);c.commit()
                response=jsonify(**vocab_review_due(c,owner,today.isoformat(),items=True))
                response.headers['Cache-Control']='private, no-store';return response
        except LookupError as exc:return error(str(exc),404)
        except RuntimeError as exc:return error(str(exc),409)
        except (ValueError,TypeError) as exc:return error(str(exc),400)

    @app.get('/api/learning/search')
    def learning_search():
        owner=member_id()
        if not owner:return error('Member sign-in required.',403)
        try:
            with db() as c:response=jsonify(items=search_learning(c,owner,request.args.get('q',''),now().timestamp()))
            response.headers['Cache-Control']='private, no-store';return response
        except ValueError as exc:return error(str(exc),400)
