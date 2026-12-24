"""Mock exam report: grounded AI evidence and private storage. No Flask or provider calls.

The shared summary keeps only the range and the delivery numbers. Anything that
quotes the learner lives here, beside the answers, under the same access check.
"""
import json
import re

# Why a report has no predicted range. The screen owns the wording.
REASONS = ('insufficient', 'incomplete', 'unavailable')
# A spoken quotation inside an explanation must also come from the learner.
QUOTED = re.compile(r'[“"「『]([^”"」』]*[A-Za-z][^”"」』]*)[”"」』]')
READING = 'Read aloud'


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_reports(
        owner TEXT NOT NULL, attempt TEXT NOT NULL, details TEXT NOT NULL,
        PRIMARY KEY(owner,attempt),
        FOREIGN KEY(owner,attempt) REFERENCES speaking_results(owner,attempt) ON DELETE CASCADE)""")
    # Foreign keys are not enforced on the studio's connections.
    db.execute("""CREATE TRIGGER IF NOT EXISTS remove_speaking_report AFTER DELETE ON speaking_results
        BEGIN DELETE FROM speaking_reports WHERE owner=OLD.owner AND attempt=OLD.attempt; END""")


def text(row, key, limit):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError('Invalid report text')
    return value.strip()


def answered(row, transcripts):
    """Return the question number and its transcript. Passages are read, not composed."""
    number = row.get('question')
    if type(number) is not int or not 1 <= number <= len(transcripts):
        raise ValueError('Unknown question')
    task, transcript = transcripts[number - 1]
    if task == READING:
        raise ValueError('A read passage is not language evidence')
    return number, transcript


def spoken(quote, transcript):
    if quote not in transcript:
        raise ValueError('Quote not found in the transcript')
    return quote


def explained(note, *sources):
    for quote in QUOTED.findall(note):
        if not any(quote.strip(' .,!?') in source for source in sources):
            raise ValueError('Quote not found in the transcript')
    return note


def strength(row, transcripts):
    number, transcript = answered(row, transcripts)
    quote = spoken(text(row, 'quote', 240), transcript)
    return dict(question=number, quote=quote, note=explained(text(row, 'note', 300), transcript))


def language_fix(row, transcripts):
    number, transcript = answered(row, transcripts)
    before, after = spoken(text(row, 'before', 240), transcript), text(row, 'after', 240)
    if before == after:
        raise ValueError('Nothing to fix')
    return dict(question=number, before=before, after=after, title=text(row, 'title', 60),
                note=explained(text(row, 'note', 300), transcript, after))


def grounded(row, check, transcripts):
    """Drop an unsupported AI item instead of failing the whole estimate."""
    try:
        return check(row, transcripts) if isinstance(row, dict) else None
    except ValueError:
        return None


def sound(row, total):
    number, start = row.get('question'), row.get('start')
    if type(number) is not int or not 1 <= number <= total:
        raise ValueError('Unknown question')
    if start is not None and (type(start) not in (int, float) or not 0 <= start <= 2400):
        raise ValueError('Invalid start time')
    words = row.get('words')
    if not isinstance(words, list) or not 1 <= len(words) <= 3:
        raise ValueError('Invalid words')
    return dict(question=number, start=start, sound=text(row, 'sound', 20), guide=text(row, 'guide', 200),
                words=[text(dict(word=word), 'word', 100) for word in words])


def prepare(data, summary, answers):
    """Validate a report against the answers saved in the same request."""
    report = data.get('report')
    if report is None:
        return None
    if not isinstance(report, dict) or summary['mode'] != 'exam' or answers is None:
        raise ValueError('Unexpected report')
    transcripts = [(task['task'], json.loads(row[0])['transcript'])
                   for task, row in zip(summary['tasks'], answers)]
    reason = report.get('reason', '')
    if reason not in ('', *REASONS) or (reason and summary['band']):
        raise ValueError('Invalid reason')
    saved = dict(reason=reason)
    for key, check in (('strength', strength), ('fix', language_fix)):
        if report.get(key) is not None:
            saved[key] = check(report[key], transcripts)
    if report.get('sound') is not None:
        saved['sound'] = sound(report['sound'], len(transcripts))
    return saved


def replace(db, owner, attempt, report):
    # A legacy tab without a report leaves the stored one alone.
    if report is not None:
        db.execute('INSERT OR REPLACE INTO speaking_reports VALUES(?,?,?)',
                   (owner, attempt, json.dumps(report, ensure_ascii=False)))


def read(db, owner, attempt):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='speaking_reports'").fetchone():
        return None
    row = db.execute('SELECT details FROM speaking_reports WHERE owner=? AND attempt=?',
                     (owner, attempt)).fetchone()
    return json.loads(row[0]) if row else None
