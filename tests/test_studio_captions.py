"""Pure caption regression tests; no credentials, DB or Azure calls required."""
import ast
import math
import re
import unittest
from pathlib import Path

source = Path(__file__).resolve().parents[1] / 'app.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
names = {'studio_caption_options', 'studio_caption_groups', 'studio_subtitle_cues', 'studio_srt_stamp', 'studio_ass_stamp', 'studio_caption_safe', 'studio_caption_files', 'studio_validate_editor_cues', 'studio_editor_caption_files', 'studio_media_format', 'studio_mp4_duration'}
namespace = {'re': re, 'math': math}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[]), str(source), 'exec'), namespace)
options = namespace['studio_caption_options']
groups = namespace['studio_caption_groups']
files = namespace['studio_caption_files']

class StudioCaptions(unittest.TestCase):
    def setUp(self):
        self.text = 'Hello world. Learn English!'
        self.words = [{'time': t, 'offset': self.text.index(w)} for t, w in [(0.2,'Hello'),(0.6,'world'),(1.2,'Learn'),(1.7,'English')]]

    def test_sentence_and_word_modes(self):
        self.assertEqual([g[2] for g in groups(self.text,self.words,2.3,'sentence')], ['Hello world.','Learn English!'])
        self.assertEqual([g[2] for g in groups(self.text,self.words,2.3,'word')], ['Hello','world.','Learn','English!'])

    def test_highlight_and_actual_slide_offset(self):
        track=groups(self.text,self.words,2.3,'highlight')
        cfg=options({'caption_options':{'translations':['','영어를 배워요.'],'highlight':'sage'}},2)
        srt,ass=files([[],track],[8,4],cfg)
        self.assertIn('00:00:08,200 --> 00:00:09,200',srt)
        self.assertIn('Hello world.\n영어를 배워요.',srt)
        self.assertIn(r'{\1c&HBCE6BC&}Hello',ass)
        self.assertIn('0:00:08.20,0:00:08.60',ass)
        self.assertEqual(ass.count('Dialogue:'),4)

    def test_untrusted_style_and_markup(self):
        for settings in ({'opacity':101},{'position':'bottom,inject'},{'translations':['a','b']}):
            with self.assertRaises(ValueError):
                options({'caption_options':settings},1)
        text=r'{\pos(3,3)}<b>Hello'
        track=groups(text,[{'time':0.1,'offset':text.index('Hello')}],1,'phrase')
        srt,ass=files([track],[2],options({'caption_options':{'mode':'phrase'}},1))
        self.assertNotIn(r'{\pos',ass)
        self.assertNotIn('<b>',srt)

    def test_utf16_offsets(self):
        text='😀 Hello world'
        track=groups(text,[{'time':0.1,'offset':3},{'time':0.5,'offset':9}],1.1,'word')
        self.assertEqual([g[2] for g in track],['😀 Hello','world'])

    def test_editor_cues_and_gaps(self):
        validate = namespace['studio_validate_editor_cues']
        render = namespace['studio_editor_caption_files']
        rows = validate([{'start':1.2,'end':2.3,'text':'Hello','ko':'안녕'}, {'start':4.5,'end':6,'text':'World'}],8)
        srt,ass = render(rows,options({},1))
        self.assertIn('00:00:01,200 --> 00:00:02,300',srt)
        self.assertIn('00:00:04,500 --> 00:00:06,000',srt)
        self.assertIn('Hello\n안녕',srt)
        self.assertEqual(ass.count('Dialogue:'),2)
        with self.assertRaises(ValueError):
            validate([rows[0],{'start':2,'end':3,'text':'Overlap'}],8)
        with self.assertRaises(ValueError):
            validate([{'start':0,'end':9,'text':'Outside'}],8)

    def test_media_format_and_mp4_duration(self):
        fmt = namespace['studio_media_format']
        duration = namespace['studio_mp4_duration']
        def box(kind,payload):
            return (len(payload)+8).to_bytes(4,'big')+kind+payload
        raw = box(b'ftyp',b'isom')+box(b'moov',box(b'mvhd',b'\0'*12+(1000).to_bytes(4,'big')+(4500).to_bytes(4,'big')))
        self.assertEqual(fmt(raw),'mov')
        self.assertEqual(duration(raw),4.5)
        self.assertEqual(fmt(b'RIFF'+b'\0'*4+b'WAVE'),'wav')
        with self.assertRaises(ValueError):
            fmt(b'ffconcat version 1.0\nfile /etc/passwd')
        with self.assertRaises(ValueError):
            duration(box(b'ftyp',b'isom'))

    def test_silent_slide(self):
        srt,ass=files([[]],[3],options({},1))
        self.assertEqual(srt,'')
        self.assertNotIn('Dialogue:',ass)

if __name__ == '__main__':
    unittest.main()
