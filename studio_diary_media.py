"""Private journal presentation persistence and legacy photo placement."""

from studio_diary_images import set_image, stored_image_position


def diary_rich(c,owner,day):
    row=c.execute('SELECT before_image,after_image FROM diary_rich_text WHERE owner=? AND day=?',(owner,day)).fetchone()
    return list(row) if row else None


def save_presentation(c, owner, day, picture, position, title, rich, changed):
    position_changed=position is not None and position!=stored_image_position(c,'student',owner,day)
    set_image(c,'student',owner,day,picture,position)
    if title:
        c.execute('INSERT INTO diary_titles(owner,day,title) VALUES(?,?,?) ON CONFLICT(owner,day) DO UPDATE SET title=excluded.title',(owner,day,title))
    else:
        c.execute('DELETE FROM diary_titles WHERE owner=? AND day=?',(owner,day))
    rich_changed = rich is not None and rich != diary_rich(c, owner, day)
    if rich is not None:
        c.execute("""INSERT INTO diary_rich_text VALUES(?,?,?,?)
            ON CONFLICT(owner,day) DO UPDATE SET before_image=excluded.before_image,after_image=excluded.after_image""",(owner,day,*rich))
    elif changed:
        c.execute('DELETE FROM diary_rich_text WHERE owner=? AND day=?',(owner,day))
    return picture is not None or position_changed or rich_changed
