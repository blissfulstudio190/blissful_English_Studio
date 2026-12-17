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
            self.assertEqual(apply_library_action(c,'a',pdf,{'action':'open'},4)['page_notes'],notes)
        finally:c.close()

if __name__=='__main__':unittest.main()
