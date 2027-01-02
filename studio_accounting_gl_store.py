"""Append-only KRW general ledger. Financial facts are never updated or deleted."""
import json
from datetime import date

ACCOUNTS = {
    '1000': ('Cash', 'asset'), '1010': ('Bank', 'asset'),
    '1100': ('Card settlement receivable', 'asset'), '1110': ('Accounts receivable', 'asset'),
    '1190': ('Payment clearing / verify', 'asset'), '1300': ('Recorded input VAT', 'asset'),
    '2000': ('Deferred tuition', 'liability'), '2100': ('Accounts payable', 'liability'),
    '2110': ('Card payable', 'liability'), '2200': ('Recorded output VAT', 'liability'),
    '3000': ('Owner equity', 'equity'), '3100': ('Opening balance equity', 'equity'),
    '4000': ('Tuition revenue', 'revenue'), '4090': ('Tuition refunds / adjustments', 'revenue'),
    '4100': ('Other income', 'revenue'), '5000': ('Operating expenses', 'expense'),
    '5100': ('Card fees', 'expense'), '5200': ('Other expenses', 'expense'),
    '9990': ('Unallocated refunds / verify', 'asset'),
}


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_gl_journal(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, origin_day TEXT NOT NULL,
        day TEXT NOT NULL, memo TEXT NOT NULL, lines TEXT NOT NULL, created REAL NOT NULL,
        reverse_of INTEGER UNIQUE REFERENCES accounting_gl_journal(id))""")
    c.execute("CREATE INDEX IF NOT EXISTS accounting_gl_day ON accounting_gl_journal(day,id)")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_gl_sources(
        source TEXT PRIMARY KEY, journal_id INTEGER NOT NULL REFERENCES accounting_gl_journal(id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_gl_closes(
        month TEXT PRIMARY KEY, created REAL NOT NULL, revision INTEGER NOT NULL,
        snapshot TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_gl_sync(
        id INTEGER PRIMARY KEY CHECK(id=1), created REAL NOT NULL, warnings TEXT NOT NULL, review_token TEXT NOT NULL, unresolved_days TEXT NOT NULL)""")
    for table in ('accounting_gl_journal', 'accounting_gl_closes'):
        for op in ('UPDATE', 'DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_{op.lower()}
                BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable accounting record'); END""")
    codes = ','.join("'" + code + "'" for code in ACCOUNTS)
    c.execute(f"""CREATE TRIGGER IF NOT EXISTS accounting_gl_validate BEFORE INSERT ON accounting_gl_journal
        BEGIN
        SELECT CASE WHEN EXISTS(SELECT 1 FROM accounting_gl_closes WHERE month>=substr(NEW.day,1,7))
            THEN RAISE(ABORT,'Accounting period is closed') END;
        SELECT CASE WHEN NEW.day IS NULL OR date(NEW.day,'+0 days') IS NULL OR date(NEW.day,'+0 days')<>NEW.day
            OR NEW.origin_day IS NULL OR date(NEW.origin_day,'+0 days') IS NULL OR date(NEW.origin_day,'+0 days')<>NEW.origin_day
            THEN RAISE(ABORT,'Invalid journal date') END;
        SELECT CASE WHEN json_valid(NEW.lines)<>1 OR json_type(NEW.lines)<>'array'
            OR json_array_length(NEW.lines)<2 OR json_array_length(NEW.lines)>100
            THEN RAISE(ABORT,'Invalid journal lines') END;
        SELECT CASE WHEN EXISTS(SELECT 1 FROM json_each(NEW.lines)
            WHERE coalesce(json_extract(value,'$.account'),'') NOT IN ({codes})
            OR coalesce(json_type(value,'$.debit'),'')<>'integer'
            OR coalesce(json_type(value,'$.credit'),'')<>'integer'
            OR NOT ((json_extract(value,'$.debit')>0 AND json_extract(value,'$.credit')=0)
                 OR (json_extract(value,'$.credit')>0 AND json_extract(value,'$.debit')=0)))
            OR (SELECT sum(json_extract(value,'$.debit')-json_extract(value,'$.credit')) FROM json_each(NEW.lines))<>0
            THEN RAISE(ABORT,'Unbalanced or invalid journal') END;
        END""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS accounting_gl_manual_key
        ON accounting_gl_journal(source) WHERE source GLOB 'manual:*'""")


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def closed_through(c):
    return c.execute('SELECT MAX(month) FROM accounting_gl_closes').fetchone()[0] or ''


def assert_open(c, day):
    if day[:7] <= closed_through(c):
        raise ValueError('Accounting period is closed. Post a dated correction in an open period.')


def posting_day(c, origin, current):
    return current.date().isoformat() if origin[:7] <= closed_through(c) else origin


def validate_day(day, current):
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day or day > current.date().isoformat():
        raise ValueError('Choose a valid date up to today.')
    return day


def line(account, debit=0, credit=0):
    return dict(account=account, debit=debit, credit=credit)


def pair(debit, credit, amount):
    return [line(debit, debit=amount), line(credit, credit=amount)] if amount else []


def compact(lines):
    # Omit zero-value rows, but preserve separate debit/credit columns.
    return [row for row in lines if row['debit'] or row['credit']]


def post(c, source, origin, day, memo, lines, current, reverse_of=None):
    validate_day(origin, current)
    validate_day(day, current)
    assert_open(c, day)
    return c.execute("""INSERT INTO accounting_gl_journal
        (source,origin_day,day,memo,lines,created,reverse_of) VALUES(?,?,?,?,?,?,?)""",
        (source, origin, day, memo, dump(compact(lines)), current.timestamp(), reverse_of)).lastrowid


def reverse(c, row, day, memo, current):
    lines = [line(item['account'], item['credit'], item['debit']) for item in json.loads(row['lines'])]
    return post(c, 'reversal:'+str(row['id']), row['origin_day'], day, memo, lines, current, row['id'])


def revision(c):
    return c.execute('SELECT COALESCE(MAX(id),0) FROM accounting_gl_journal').fetchone()[0]


def mark_period_locks(c,report):
    through=closed_through(c)
    report['closed_through']=through
    for group in ('payments','excluded_payments','entries','templates'):
        for row in report.get(group,[]):
            row['locked']=bool(through and any(day[:7]<=through for day in
                (row['day'],row.get('original_day',row['day']))))
    return report
