"""Owner-scoped visibility changes for journal entries in the caller's transaction."""


def unpublish(c, owner, day):
    c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?', (owner, day))
    c.execute('DELETE FROM diary_teacher_sharing WHERE owner=? AND day=?', (owner, day))


def set_visibility(c, owner, day, visibility, share_music, now):
    c.execute('UPDATE diary_designs SET share_music=? WHERE owner=? AND day=?',
              (int(share_music),owner,day))
    c.execute('DELETE FROM diary_teacher_sharing WHERE owner=? AND day=?',(owner,day))
    if visibility in ('private','teacher_only'):
        c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?',(owner,day))
        if visibility=='teacher_only':
            c.execute('INSERT INTO diary_teacher_sharing VALUES(?,?,?)',(owner,day,now().isoformat()))
    else:
        c.execute("""INSERT INTO diary_sharing VALUES(?,?,?,?)
            ON CONFLICT(owner,day) DO UPDATE SET visibility=excluded.visibility,
            shared_at=CASE WHEN diary_sharing.visibility=excluded.visibility THEN diary_sharing.shared_at ELSE excluded.shared_at END""",
            (owner,day,visibility,now().isoformat()))
