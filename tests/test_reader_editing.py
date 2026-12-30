import base64
import io
import json
import sqlite3
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile
from studio_pdf_notes import page_note_payload, change_page_note
from studio_reader_edit import editable_docx, W
from studio_docx import document_text
from studio_reader_library import reader_library_init, reader_library_store
from studio_reader_routes import apply_library_action

class ReaderEdits(unittest.TestCase):
    def test_notes_are_bounded_and_independent_of_text(self):
        row={'page_notes':'[]','pages':json.dumps([{'page':1,'text':''}])}
        n={'kind':'note','page':1,'x':.2,'y':.4,'text':'Sticky'}
        values=change_page_note(row,n,'page_note')
        row['page_notes']=json.dumps(values)
        self.assertEqual(values[0]['text'],'Sticky')
        for bad in (dict(n,x=float('nan')),dict(n,x=True),dict(n,y=1.1),dict(n,kind='invalid'),dict(n,text=' ')):
            with self.assertRaises(ValueError):page_note_payload(bad)
        self.assertEqual(change_page_note(row,{'note_id':values[0]['id']},'delete_page_note'),[])
        with self.assertRaises(ValueError):change_page_note(row,dict(n,page=2),'page_note')

    def test_sticky_creation_is_server_assigned_and_survives_retries_edits_and_history(self):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        reader_library_init(c)
        ident = reader_library_store(c, 'a', 'sample.pdf', b'%PDF-test', [{'page': 1, 'text': ''}], 1)
        write = dict(action='page_note', page=1, x=.15, y=.2, kind='note', text='Hello',
                     created=99, mutation_id='a'*32)
        first = apply_library_action(c, 'a', ident, write, 100.75)
        note = first['page_notes'][0]
        self.assertEqual(note['created'], 100)
        self.assertEqual(first['changes'][0]['after'], note)
        self.assertEqual(apply_library_action(c, 'a', ident, write, 110), first)
        update = dict(write, note_id=note['id'], text='다시 읽기', created=120, mutation_id='b'*32)
        with self.assertRaises(LookupError):
            apply_library_action(c, 'b', ident, update, 120)
        changed = apply_library_action(c, 'a', ident, update, 120)
        revised = dict(note, text='다시 읽기')
        self.assertEqual(changed['page_notes'], [revised])

        def restore(before, after):
            payload = dict(action='restore_edit', group='page_notes', changes=[dict(before=before, after=after)])
            return apply_library_action(c, 'a', ident, payload, 130)['page_notes']

        with self.assertRaises(ValueError):
            restore(revised, dict(note, created=101))
        self.assertEqual(restore(revised, note), [note])
        self.assertEqual(restore(note, None), [])
        for invalid in (True, -1, 140, 'yesterday'):
            with self.assertRaises(ValueError):
                restore(None, dict(note, created=invalid))
        self.assertEqual(restore(None, note), [note])
        self.assertEqual(restore(note, revised), [revised])
        self.assertEqual(apply_library_action(c, 'a', ident, dict(action='open'), 140)['page_notes'], [revised])

    def test_legacy_sticky_edits_do_not_invent_a_creation_time(self):
        legacy = dict(id='a'*32, page=1, x=.15, y=.2, kind='note', text='Older note')
        row = dict(page_notes=json.dumps([legacy]), pages=json.dumps([dict(page=1, text='')]))
        edit = dict(legacy, note_id=legacy['id'], created=120, text='Still mine')
        self.assertEqual(change_page_note(row, edit, 'page_note', stamp=130), [dict(legacy, text='Still mine')])

    def test_docx_study_copy_preserves_simple_formatting_and_disallows_markup(self):
        raw,rich=editable_docx('<p><span style="color:#aa1122;background-color:#ffee11;font-family:Arial;font-size:24px">Hello</span></p><p><b>World</b></p><script>alert(1)</script>','Hello\nWorld')
        self.assertEqual(document_text(raw),'Hello\n\nWorld')
        doc=ElementTree.fromstring(ZipFile(io.BytesIO(raw)).read('word/document.xml'))
        ns={'w':W}
        self.assertEqual(doc.find('.//w:color',ns).get('{'+W+'}val'),'AA1122')
        self.assertEqual(doc.find('.//w:shd',ns).get('{'+W+'}fill'),'FFEE11')
        self.assertEqual(doc.find('.//w:sz',ns).get('{'+W+'}val'),'36')
        self.assertEqual(doc.find('.//w:rFonts',ns).get('{'+W+'}ascii'),'Arial')
        self.assertIsNotNone(doc.find('.//w:b',ns))
        self.assertNotIn('<script',rich)
    def test_saved_copy_and_page_notes_do_not_overwrite_original_or_cross_owner(self):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        try:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)');reader_library_init(c)
            source=reader_library_store(c,'a','original.txt',b'original',[{'page':1,'text':'original','source':'text'}],1)
            with self.assertRaises(LookupError):apply_library_action(c,'b',source,{'action':'save_edit','text':'changed','rich':'<p>changed</p>'},2)
            result=apply_library_action(c,'a',source,{'action':'save_edit','text':'changed','rich':'<p>changed</p>'},2)
            self.assertNotEqual(result['id'],source)
            old=c.execute('SELECT raw FROM reader_library WHERE id=?',(source,)).fetchone()
            self.assertEqual(old['raw'],b'original')
            compact=apply_library_action(c,'a',source,{'action':'open','metadata_only':True},3)
            self.assertNotIn('data',compact)
            self.assertEqual(compact['pages'][0]['text'],'original')
            self.assertIn('data',apply_library_action(c,'a',source,{'action':'download'},3))
            edited=apply_library_action(c,'a',result['id'],{'action':'open'},3)
            self.assertEqual(edited['pages'][0]['text'],'changed')
            self.assertEqual(edited['edit_rich'],'<p>changed</p>')
            pdf=reader_library_store(c,'a','sample.pdf',b'%PDF-test',[{'page':1,'text':''}],1)
            value={'action':'page_note','page':1,'x':.1,'y':.2,'kind':'type','text':'typed'}
            with self.assertRaises(LookupError):apply_library_action(c,'b',pdf,value,3)
            notes=apply_library_action(c,'a',pdf,value,3)['page_notes']
            self.assertNotIn('created', notes[0])  # Typewriter records keep their original shape.
            self.assertEqual(apply_library_action(c,'a',pdf,{'action':'open'},4)['page_notes'],notes)
        finally:c.close()

    def test_typed_text_is_replaced_in_place_and_keeps_its_marks(self):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        reader_library_init(c)
        old = '😊 Hello there. The quiet morning was cold. We walked home.'
        def store(name, text):
            return reader_library_store(c, 'a', name, text.encode(), [dict(page=1, text=text, source='text')], 1)
        def act(action, owner='a', **fields):
            return apply_library_action(c, owner, ident, dict(action=action, **fields), 5)
        def at(text, words):
            start = len(text[:text.index(words)].encode('utf-16-le')) // 2
            return dict(page=1, start=start, end=start + len(words))
        ident = store('1.txt', old)
        store('other.txt', 'Another text.')
        act('rename', name='My title')
        act('annotate', **at(old, 'quiet morning'), note='Keep me')
        act('annotate', **at(old, 'walked'))
        act('bookmark', page=1, offset=at(old, 'We walked')['start'])
        act('position', page=0, offset=at(old, 'We walked')['start'])
        # Two separate changes, one on each side of the first highlight.
        new = '😊 Hi, hello there, all. The quiet morning was very cold. 🌧 We walked home.'
        for owner, fields, problem in (
                ('b', dict(text=new, previous=old), LookupError), ('a', dict(text=' ', previous=old), ValueError),
                ('a', dict(text=new, previous='Stale'), ValueError), ('a', dict(text=new), ValueError),
                ('a', dict(text='x' * 100001, previous=old), ValueError),
                ('a', dict(text='Another text.', previous=old), ValueError)):
            with self.assertRaises(problem):
                act('edit_text', owner, **fields)
        self.assertEqual(act('open')['pages'][0]['text'], old)
        self.assertEqual(act('edit_text', text=new, previous=old), dict(ok=True))
        self.assertEqual(act('edit_text', text=new, previous=old), dict(ok=True))  # A retried save.
        saved = act('open')
        units = new.encode('utf-16-le')
        words = lambda start, end: units[start * 2:end * 2].decode('utf-16-le')
        self.assertEqual((saved['name'], saved['pages'][0]['text']), ('My title', new))
        self.assertEqual(act('download')['data'], base64.b64encode(new.encode()).decode())
        self.assertEqual([(words(m['start'], m['end']), m['quote'], m['note']) for m in saved['annotations']],
                         [('quiet morning', 'quiet morning', 'Keep me'), ('walked', 'walked', '')])
        self.assertEqual(saved['bookmarks'][0]['title'], 'We walked home.')
        self.assertEqual(words(saved['position_offset'], saved['position_offset'] + 9), 'We walked')
        # A highlight whose words are gone is dropped only when the reader agrees.
        shorter = 'We walked home.'
        self.assertEqual(act('edit_text', text=shorter, previous=new), dict(ok=False, lost=1))
        self.assertEqual(act('open')['pages'][0]['text'], new)
        self.assertEqual(act('edit_text', text=shorter, previous=new, drop_marks=True), dict(ok=True))
        self.assertEqual([m['start'] for m in act('open')['annotations']], [3])
        # A bookmark in removed text stays, and never splits an emoji.
        act('edit_text', text='😊', previous=shorter, drop_marks=True)
        act('edit_text', text='😀', previous='😊')
        self.assertEqual((act('open')['bookmarks'][0]['offset'], act('open')['annotations']), (0, []))
        ident = store('Original.pdf', '%PDF-test')
        with self.assertRaises(LookupError):
            act('edit_text', text='No', previous='%PDF-test')

    def test_reading_regions_are_manual_private_persisted_and_resettable(self):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        try:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)');reader_library_init(c)
            ident=reader_library_store(c,'a','sample.pdf',b'%PDF-test',[{'page':1,'text':'body'},{'page':2,'text':'body 2'}],1)
            area={'bounds':{'x':0.1,'y':0.1,'w':0.8,'h':0.8},'skips':[{'x':0.2,'y':0.2,'w':0.1,'h':0.1}]}
            action={'action':'reading_area','scope':'all','page':1,'area':area}
            with self.assertRaises(LookupError):apply_library_action(c,'b',ident,action,2)
            self.assertEqual(apply_library_action(c,'a',ident,action,2)['reading_areas'],{'all':area})
            saved=apply_library_action(c,'a',ident,{'action':'open','metadata_only':True},3)
            self.assertEqual(saved['reading_areas'],{'all':area})
            reset={'bounds':None,'skips':[]}
            changed=apply_library_action(c,'a',ident,dict(action,scope='page',page=2,area=reset),4)
            self.assertEqual(changed['reading_areas'],{'all':area,'2':reset})
            with self.assertRaises(ValueError):apply_library_action(c,'a',ident,dict(action,scope='page',page=3),4)
            with self.assertRaises(ValueError):apply_library_action(c,'a',ident,dict(action,area={'bounds':{'x':0.9,'y':0,'w':0.8,'h':1}}),4)
            self.assertEqual(apply_library_action(c,'a',ident,dict(action,area=reset),5)['reading_areas'],{})
            self.assertEqual(c.execute('SELECT raw FROM reader_library WHERE id=?',(ident,)).fetchone()['raw'],b'%PDF-test')
        finally:c.close()

    def test_edits_are_idempotent_and_undo_redo_are_owner_scoped_and_conflict_safe(self):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        try:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)');reader_library_init(c)
            ident=reader_library_store(c,'a','sample.pdf',b'%PDF-test',[{'page':1,'text':'Alpha Beta Gamma.'}],1)
            def act(action,token,**fields):
                return apply_library_action(c,'a',ident,dict(action=action,mutation_id=token*32,**fields),2)
            payload=dict(page=1,start=6,end=10,color='pink')
            first=act('annotate','1',**payload)
            again=act('annotate','1',**payload)
            self.assertEqual(first,again);self.assertEqual(len(again['annotations']),1)
            with self.assertRaises(ValueError):act('annotate','1',**dict(payload,color='green'))
            flip=lambda result:[dict(before=d['after'],after=d['before']) for d in result['changes']]
            put=act('page_note','2',page=1,kind='type',x=.1,y=.2,text='Typed',font_family='serif',font_color='red',font_size=18)
            change=put['changes'];self.assertEqual(put['page_notes'][0]['font_size'],18)
            with self.assertRaises(LookupError):
                apply_library_action(c,'b',ident,dict(action='restore_edit',group='page_notes',changes=flip(put)),2)
            removed=act('restore_edit','3',group='page_notes',changes=flip(put))
            self.assertEqual(removed['page_notes'],[])
            self.assertEqual(act('restore_edit','3',group='page_notes',changes=flip(put)),removed)
            restored=act('restore_edit','4',group='page_notes',changes=change)
            self.assertEqual(restored['page_notes'],put['page_notes'])
            edit=act('annotate','5',**dict(payload,color='blue'))
            self.assertEqual(len(edit['annotations']),1)
            with self.assertRaises(ValueError):act('restore_edit','6',group='annotations',changes=flip(first))
            undo=act('restore_edit','7',group='annotations',changes=flip(edit))
            self.assertEqual(undo['annotations'][0]['color'],'pink')
            self.assertEqual(act('restore_edit','8',group='annotations',changes=edit['changes'])['annotations'][0]['color'],'blue')
            for bad in ({'font_family':'url(x)'},{'font_size':999},{'font_color':'#00ff00'}):
                with self.assertRaises(ValueError):page_note_payload(dict(x=.2,y=.2,text='bad',kind='type',**bad))
            self.assertEqual(c.execute('SELECT raw FROM reader_library WHERE id=?',(ident,)).fetchone()['raw'],b'%PDF-test')
        finally:c.close()

    def test_thumbnail_is_owner_scoped_private_and_does_not_change_read_location(self):
        import time
        from flask import Flask, jsonify, request
        from unittest.mock import patch
        from studio_reader_routes import register_reader_library_routes
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        try:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)');reader_library_init(c)
            raw=b'%PDF-thumbnail-fixture'
            stamp=time.time()
            ident=reader_library_store(c,'a','sample.pdf',raw,[{'page':1,'text':''}],stamp);c.commit()
            owner=['a'];app=Flask(__name__)
            register_reader_library_routes(app,db=lambda:c,auth=lambda:False,review_request=lambda:False,
                body=lambda:request.get_json(),error=lambda msg,status=400:(jsonify(error=msg),status),
                reader_library_owner=lambda:owner[0])
            client=app.test_client();url='/api/reader/library/'+ident+'/thumbnail'
            # Rendering itself is exercised with a real PDF in test_pdf_annotation_export.
            # Here, verify the API authorizes before invoking that renderer.
            with patch('studio_pdf_layout.pdf_first_page_thumbnail',return_value='thumbnail-fixture') as render:
                response=client.get(url)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.get_json(),{'image':'thumbnail-fixture'})
                self.assertEqual(client.get(url).get_json(),response.get_json())
                self.assertEqual(response.headers['Cache-Control'],'private, no-store')
                self.assertEqual(c.execute('SELECT accessed FROM reader_library WHERE id=?',(ident,)).fetchone()['accessed'],stamp)
                owner[0]='b';self.assertEqual(client.get(url).status_code,404)
                owner[0]=None;self.assertEqual(client.get(url).status_code,403)
                owner[0]='a';c.execute('UPDATE reader_library SET expires=? WHERE id=?',(stamp-1,ident));c.commit()
                self.assertEqual(client.get(url).status_code,404)
                render.assert_called_once_with(raw)
        finally:c.close()

if __name__=='__main__':unittest.main()
