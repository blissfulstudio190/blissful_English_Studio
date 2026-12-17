"""Read the same persisted usage counters for Reader displays and speech quota reservations."""


def ensure_speech_usage(db):
    db.execute("""CREATE TABLE IF NOT EXISTS tts_usage(
        owner TEXT, day TEXT, chars INTEGER NOT NULL, PRIMARY KEY(owner,day))""")


def daily_speech_usage(db, owner, day):
    row = db.execute("""
        SELECT COALESCE(SUM(chars) FILTER (WHERE owner=?), 0), COALESCE(SUM(chars), 0)
        FROM tts_usage WHERE day=?""", (owner, day)).fetchone()
    return tuple(row)


def reader_usage(db, owner, day):
    ensure_speech_usage(db)
    return daily_speech_usage(db, owner, day)


def monthly_speech_usage(db, day):
    return db.execute("SELECT COALESCE(SUM(chars), 0) FROM tts_usage WHERE day LIKE ?",
                      (day[:7] + '-%',)).fetchone()[0]


def reader_document_count(db, owner, day):
    db.execute("""CREATE TABLE IF NOT EXISTS reader_document_usage(
        owner TEXT, day TEXT, requests INTEGER NOT NULL, PRIMARY KEY(owner,day))""")
    row = db.execute("""
        SELECT COALESCE(SUM(requests) FILTER (WHERE owner=?), 0), COALESCE(SUM(requests), 0)
        FROM reader_document_usage WHERE day=?""", (owner, day)).fetchone()
    return tuple(row)
