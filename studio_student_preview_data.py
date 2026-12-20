"""Owner-scoped student preview projections; no changes, credentials or private content."""
from studio_request_context import now
from studio_booking_slots import order_rows
from studio_items import studio_read
from studio_lesson_note_store import attach_note_metadata
from studio_learning_progress import monthly_progress
from studio_learning_rules import garden_growth_state
from studio_garden_care import garden_order
from studio_garden_routes import GARDEN_LIMIT

# Only activated real accounts. Private-only/staged invitations and trial guests
# cannot be impersonated; no session state or student credentials are used.
ELIGIBLE = "verified=1 AND email NOT LIKE '%@invite.blissful.invalid' AND substr(id,1,11)<>'trialguest_' AND COALESCE(enrollment_status,'active')<>'withdrawn'"
PROFILE_FIELDS = ('id,name,english_first_name,english_last_name,english_middle_initial,username,email,phone,'
                  'phone_verified,verified,policy_version,avatar,speech_voice')
NOTE_FIELDS = ('updated','booking','title','text','hw_previous','hw_today',
               'teaching_materials','lesson_date','lesson_start','student_name','historical')
MATERIAL_FIELDS = ('updated','title','text','lesson_id','lesson_date','lesson_start')



def preview_items(c, owner, kind, fields):
    # Select just approved JSON paths inside SQLite; never load large attachment
    # bodies or other hidden fields into Python memory. Field names are constants.
    columns = ','.join(f"json_extract(payload,'$.{field}') AS {field}" for field in fields)
    rows = c.execute('SELECT id,owner,kind,created,' + columns +
                     ' FROM studio_items WHERE owner=? AND kind=? ORDER BY created DESC,id DESC LIMIT 200',
                     (owner,kind))
    items = []
    for row in rows:
        item = {k:v for k,v in dict(row).items() if v is not None}
        if 'historical' in item:
            item['historical'] = bool(item['historical'])
        items.append(item)
    return items


def preview_options(c):
    """Minimal eligible account list for the teacher-only selector."""
    return [dict(row) for row in c.execute(
        'SELECT id,name,username,english_first_name,english_last_name FROM students WHERE ' + ELIGIBLE +
        ' ORDER BY name,id')]


def selected_snapshot(c, owner):
    student = c.execute('SELECT '+PROFILE_FIELDS+' FROM students WHERE id=? AND '+ELIGIBLE,(owner,)).fetchone()
    if not student:
        return None
    profile = dict(student, guest_trial=False, public_id=student['username'] or student['name'],
                   email_notifications=False,push_notifications=False,bank_test_allowed=False)
    # Explicit allowlists: no private journal, diary counts, teacher private notes,
    # recordings, annotations, personal tasks, Reader files, or attachment bytes.
    notes = preview_items(c,owner,'note',NOTE_FIELDS)
    attach_note_metadata(c,notes)
    materials = preview_items(c,owner,'lesson_material',MATERIAL_FIELDS)
    orders = order_rows(c,owner)
    for order in orders:
        order.pop('bank_depositor',None)
    records = [dict(r) for r in c.execute(
        'SELECT id,date,start,end,duration,amount,focus,status,pass_order,lesson_mode,lesson_location '
        'FROM bookings WHERE student_id=? ORDER BY date DESC,start DESC LIMIT 500',(owner,))]
    counts = {r['activity']:r['n'] for r in c.execute(
        'SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
    level = next(iter(studio_read(c,'teacher_level_history',owner,limit=1)),{}).get('level','unassessed')
    old = c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
    growth = garden_growth_state(level,sum(counts.values()),old['completed'] if old else 0)
    current = now(); day = current.date().isoformat()
    used = c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?',(owner,day)).fetchone()[0]
    progress = monthly_progress(c,owner,current,[])
    progress['journals'] = None
    return dict(student=profile,notes=notes,materials=materials,orders=orders,records=records,
                garden=dict(growth,points=sum(counts.values()),counts=counts,today=used,limit=GARDEN_LIMIT,variety_order=garden_order(c,owner)),
                overview=dict(day=day,month=day[:7],progress=progress,tasks=[],insights=None,
                              recent_note=None,recent_material=None))
