"""One review schedule for spaced repetition and explicit mastery in My Notebook."""
from datetime import date, timedelta
import json
from studio_review_periods import REVIEW_DAY_SQL, period_starts, review_cohorts, review_months

REVIEW_INTERVALS = (1, 3, 7, 14, 30)


def init_vocab_review(c):
    c.execute("""CREATE TABLE IF NOT EXISTS vocab_review_schedule(
        item_id TEXT PRIMARY KEY, stage INTEGER NOT NULL, next_review TEXT NOT NULL, last_review TEXT NOT NULL)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS vocab_review_item_deleted
        AFTER DELETE ON studio_items WHEN OLD.kind='vocab' BEGIN
        DELETE FROM vocab_review_schedule WHERE item_id=OLD.id; END""")


# Historical vocabulary had five practice rounds. Legacy round 4 remains
# Reconsolidate until reviewed; new round 3 advances directly to Remembered.
VOCAB_STAGE_SQL = f"CASE WHEN COALESCE(v.stage,0)>={len(REVIEW_INTERVALS)} THEN 4 WHEN COALESCE(v.stage,0)>=3 THEN 3 ELSE COALESCE(v.stage,0) END"
VOCAB_BASE_SQL = """ FROM studio_items i LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
        WHERE i.owner=? AND i.kind='vocab'"""


def vocab_review_cohorts(c,owner,today):
    return review_cohorts(c.execute('SELECT '+REVIEW_DAY_SQL+",COALESCE(v.last_review,''),"+VOCAB_STAGE_SQL+',COUNT(*)'+VOCAB_BASE_SQL+' GROUP BY 1,2,3',(owner,)),today)


def vocab_review_due(c,owner,day,*,items=False,stage=None,offset=0,month='all'):
    base = VOCAB_BASE_SQL
    params = (owner,)
    today = date.fromisoformat(day)
    starts = period_starts(today)
    if month in starts:
        base += " AND MAX(COALESCE("+REVIEW_DAY_SQL+",''),COALESCE(v.last_review,''))>=?"
        params += (starts[month],)
    elif month!='all':
        base += ' AND substr('+REVIEW_DAY_SQL+',1,7)=?'
        params += (month,)
    due = " AND COALESCE(v.stage,0)<? AND COALESCE(v.next_review,'')<=?"
    count = c.execute('SELECT COUNT(*)'+base+due,(*params,len(REVIEW_INTERVALS),day)).fetchone()[0]
    if not items:return count
    cohorts = vocab_review_cohorts(c,owner,today)
    stages = cohorts.get(month,[0]*5)
    where,args = (base+due,(*params,len(REVIEW_INTERVALS),day)) if stage is None else (base+' AND ('+VOCAB_STAGE_SQL+')=?',(*params,stage))
    rows=[]
    for row in c.execute("SELECT i.id,i.payload,COALESCE(v.stage,0) stage,COALESCE(v.next_review,'') next_review,"+VOCAB_STAGE_SQL+" review_stage"+where+
        " ORDER BY COALESCE(v.next_review,''),i.created,i.id LIMIT 20 OFFSET ?",(*args,offset)):
        value=json.loads(row['payload'])
        rows.append(dict(id=row['id'],expression=value.get('expression',''),meaning=value.get('meaning',''),stage=row['stage'],
                         review_stage=row['review_stage'],next_review=row['next_review'],due=row['stage']<len(REVIEW_INTERVALS) and row['next_review']<=day))
    return dict(due=count,items=rows,stages=stages,total=count if stage is None else stages[stage],months=review_months(cohorts))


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
    stage=(len(REVIEW_INTERVALS) if expected>=3 else expected+1) if remembered else 0
    interval=REVIEW_INTERVALS[min(stage-1,len(REVIEW_INTERVALS)-1)] if remembered else 1
    c.execute("""INSERT INTO vocab_review_schedule VALUES(?,?,?,?) ON CONFLICT(item_id)
        DO UPDATE SET stage=excluded.stage,next_review=excluded.next_review,last_review=excluded.last_review""",
        (ident,stage,(today+timedelta(days=interval)).isoformat(),today.isoformat()))
