import importlib.util
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

# The fast offline workflow deliberately installs no Flask. Load the actual SQL
# module in isolation; only the HTTP error adapter is replaced. Full browser CI
# exercises the real request context and authorization.
spec = importlib.util.spec_from_file_location('_garden_encouragement_sql',
    Path(__file__).resolve().parents[1] / 'studio_garden_comments.py')
sql = importlib.util.module_from_spec(spec)
context = types.ModuleType('studio_request_context')
context.error = lambda msg, status=400: (msg, status)
with patch.dict(sys.modules, {'studio_request_context': context}):
    spec.loader.exec_module(sql)
comment_schema = sql.comment_schema
encouragement_schema = sql.encouragement_schema
encouragement_count = sql.encouragement_count
encouragement_page = sql.encouragement_page
save_encouragement = sql.save_encouragement
new_comments = sql.new_comments

class GardenEncouragementTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory=sqlite3.Row
        self.c.executescript("""
            CREATE TABLE students(id TEXT PRIMARY KEY, avatar TEXT);
            CREATE TABLE friend_profiles(owner TEXT,code TEXT);
            CREATE TABLE friend_pairs(a TEXT,b TEXT,state TEXT);
            CREATE TABLE garden_water(owner TEXT,day TEXT,visitor TEXT,PRIMARY KEY(owner,day,visitor));
            INSERT INTO students VALUES('owner',NULL),('visitor',NULL),('other',NULL);
            INSERT INTO friend_profiles VALUES('owner','0000000000000001'),('visitor','0000000000000002');
        """)
        comment_schema(self.c)
        encouragement_schema(self.c)
        self.c.execute("INSERT INTO garden_comments VALUES('legacy','owner','visitor','old comment',1)")
        self.names={'owner':'Mina','visitor':'Daniel'}

    def send(self,text='Keep growing!',me='visitor',day='2027-01-02'):
        return save_encouragement(self.c,'owner',me,day,{'text':text})

    def water(self,day='2027-01-02',me='visitor'):
        self.c.execute('INSERT INTO garden_water VALUES(?,?,?)',('owner',day,me))

    def test_requires_watering_and_valid_text(self):
        self.assertEqual(self.send()[1],409)
        self.water()
        self.assertEqual(self.send('   ')[1],400)
        self.assertEqual(self.send('x'*501)[1],400)
        self.assertEqual(self.send(me='owner')[1],403)
        self.assertEqual(self.send(me=None)[1],403)
        self.assertIsNone(self.send('  잘하고 있어요!  '))
        self.assertEqual(encouragement_count(self.c,'owner','owner'),1)
        page=encouragement_page(self.c,'owner','owner',self.names)
        self.assertEqual([(r['name'],r['text']) for r in page['items']],[('Daniel','잘하고 있어요!')])
        self.assertTrue(page['items'][0]['can_delete'])
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM garden_comments').fetchone()[0],2)
        self.assertEqual([r['id'] for r in new_comments(self.c,'owner')],['legacy'])

    def test_idempotent_retry_delete_and_block(self):
        self.water()
        self.assertIsNone(self.send())
        self.assertIsNone(self.send())
        self.assertEqual(self.send('Different')[1],409)
        self.c.execute("INSERT INTO friend_pairs VALUES('owner','visitor','blocked')")
        self.assertEqual(encouragement_count(self.c,'owner','owner'),0)
        self.assertEqual(encouragement_page(self.c,'owner','owner',self.names)['items'],[])
        self.c.execute('DELETE FROM friend_pairs')
        self.c.execute("DELETE FROM garden_comments WHERE id<>'legacy'")
        self.assertEqual(self.send()[1],409)
        self.assertEqual(encouragement_count(self.c,'owner','owner'),0)

    def test_pagination_and_student_cleanup(self):
        for n in range(1,8):
            day=f'2027-01-{n:02}'
            self.water(day)
            self.assertIsNone(self.send(str(n),day=day))
        page=encouragement_page(self.c,'owner','owner',self.names)
        self.assertEqual(len(page['items']),5)
        self.assertTrue(page['more'])
        second=encouragement_page(self.c,'owner','owner',self.names,offset=5)
        self.assertFalse(second['more'])
        self.assertEqual(len(second['items']),2)
        self.assertFalse(set(r['id'] for r in page['items']) & set(r['id'] for r in second['items']))
        self.c.execute("DELETE FROM students WHERE id='visitor'")
        self.assertEqual(encouragement_count(self.c,'owner','owner'),0)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM garden_water_encouragements').fetchone()[0],0)
