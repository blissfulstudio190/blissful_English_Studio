"""Several files per attachment: storage, access, copies and the teacher's file list."""
import base64
import json
import sqlite3
import unittest
from unittest.mock import patch

import studio_attachment_files as files
from studio_attachment_sources import deferred_attachment, stored_attachment
from studio_items import studio_save


def data(text):
    return base64.b64encode(text.encode()).decode()


class AttachmentFiles(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL);
            CREATE TABLE board_posts(id TEXT PRIMARY KEY, attachment TEXT);
            CREATE TABLE accounting_entries(id TEXT PRIMARY KEY, receipt_more TEXT NOT NULL DEFAULT '');""")
        files.init_attachment_files(self.c)
        self.one, self.two, self.three = (files.store_file(self.c, n + '.pdf', n.encode()) for n in ('one', 'two', 'three'))

    def names(self, attachment):
        return [attachment['name'], *(f['name'] for f in attachment.get('more', []))]

    def test_file_list_adds_removes_and_keeps_the_saved_first_file(self):
        saved = files.chosen_attachment(self.c, dict(attachment_files=[self.one, self.two]))
        self.assertEqual((saved['data'], self.names(saved)), (data('one'), ['one.pdf', 'two.pdf']))
        # Without a list, nothing changes. An older page replaces only the first file.
        self.assertIs(files.chosen_attachment(self.c, {}, saved), saved)
        old = files.chosen_attachment(self.c, dict(attachment=dict(name='new.pdf', data=data('new'))), saved)
        self.assertEqual(self.names(old), ['new.pdf', 'two.pdf'])
        added = files.chosen_attachment(self.c, dict(attachment_files=['current', self.two, self.three]), saved)
        self.assertEqual(self.names(added), ['one.pdf', 'two.pdf', 'three.pdf'])
        # Removing the first file moves the next one into its place.
        moved = files.chosen_attachment(self.c, dict(attachment_files=[self.two]), added)
        self.assertEqual(moved, dict(name='two.pdf', data=data('two')))
        self.assertIsNone(files.chosen_attachment(self.c, dict(attachment_files=[]), added))
        self.assertIsNone(files.chosen_attachment(self.c, dict(remove_attachment=True), added))
        for bad in ('x', ['x'], ['current'], ['f' * 32], [1], ['%032x' % n for n in range(11)]):
            with self.assertRaises(ValueError):
                files.chosen_attachment(self.c, dict(attachment_files=bad))

    def test_access_follows_the_item_that_lists_the_file(self):
        saved = files.chosen_attachment(self.c, dict(attachment_files=[self.one, self.two]))
        ident = studio_save(self.c, 'lesson_material', 'alice', dict(title='x', attachment=saved))
        shown = deferred_attachment(saved, 'material_id', ident)
        self.assertEqual(shown, dict(name='one.pdf', material_id=ident, more=[dict(id=self.two, name='two.pdf')]))
        ref = dict(material_id=ident, file=self.two)
        self.assertEqual(stored_attachment(self.c, ref, teacher=False, member_id='alice'), dict(name='two.pdf', data=data('two')))
        self.assertEqual(stored_attachment(self.c, dict(material_id=ident), teacher=False, member_id='alice')['data'], data('one'))
        for reference, member in ((ref, 'bob'), (dict(ref, file=self.three), 'alice')):
            with self.assertRaises(LookupError):
                stored_attachment(self.c, reference, teacher=False, member_id=member)

    def test_library_files_join_the_note_once_and_unused_files_go_after_a_day(self):
        note = files.chosen_attachment(self.c, dict(attachment_files=[self.one]))
        library = files.chosen_attachment(self.c, dict(attachment_files=[self.two, self.three]))
        both = files.combined_attachment(self.c, note, library)
        self.assertEqual(self.names(both), ['one.pdf', 'two.pdf', 'three.pdf'])
        self.assertEqual(self.names(files.combined_attachment(self.c, both, library)), self.names(both))
        studio_save(self.c, 'note', 'alice', dict(attachment=both))
        kept = {f['id'] for f in both['more']}
        self.c.execute('INSERT INTO board_posts VALUES(?,?)', ('p', json.dumps(dict(name='a', data='', more=[dict(id=self.one, name='a')]))))
        receipt = files.store_file(self.c, 'r.pdf', b'r')
        self.c.execute('INSERT INTO accounting_entries VALUES(?,?)', ('e', json.dumps([dict(id=receipt, name='r')])))
        self.c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?)', ('broken', 'note', 'x', '{', 0))
        ids = lambda: {r[0] for r in self.c.execute('SELECT id FROM attachment_files')}
        everything = ids()
        with patch.object(files.time, 'time', return_value=0):
            files.remove_unused(self.c, files.time.time())
        self.assertEqual(ids(), everything)
        files.remove_unused(self.c, 9e12)
        self.assertEqual(ids(), kept | {self.one, receipt})


if __name__ == '__main__':
    unittest.main()
