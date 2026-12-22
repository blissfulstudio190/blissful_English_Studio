"""Persisted usage counters for generated speech and Reader documents."""


def ensure_speech_usage(db):
    db.execute("""CREATE TABLE IF NOT EXISTS tts_usage(
        owner TEXT, day TEXT, chars INTEGER NOT NULL, PRIMARY KEY(owner,day))""")


def monthly_speech_usage(db, day):
    return db.execute("SELECT COALESCE(SUM(chars), 0) FROM tts_usage WHERE day LIKE ?",
                      (day[:7] + '-%',)).fetchone()[0]


def ensure_document_usage(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reader_document_usage(
        owner TEXT, day TEXT, requests INTEGER NOT NULL, PRIMARY KEY(owner,day))""")
