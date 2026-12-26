import io
import unittest
from unittest.mock import patch
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from studio_pdf_export import build_annotated_pdf
from studio_pdf_geometry import visual_page, visual_rect
from studio_pdf_layout import pdf_page_layout, pdf_first_page_thumbnail
from studio_pdf_notes import page_note_payload


def sample_pdf(rotation=0):
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=400)
    page.rotate(rotation)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b'BT /F1 16 Tf 25 360 Td (Hello world) Tj ET')
    page[NameObject('/Contents')] = writer._add_object(stream)
    raw = io.BytesIO()
    writer.write(raw)
    return raw.getvalue()


class PdfAnnotationExport(unittest.TestCase):
    def test_only_stamped_stickies_export_their_original_utc_creation_time(self):
        raw = sample_pdf()
        base = dict(page=1, kind='note', x=.1, y=.3, text='Sticky')
        notes = [dict(base, created=1797878562), dict(base, y=.4),
                 dict(base, y=.5, created=True), dict(base, y=.6, created=10**14),
                 dict(base, y=.7, kind='type', created=1797878562)]
        output, warnings = build_annotated_pdf(raw, notes)
        self.assertTrue(output.startswith(raw))
        self.assertEqual(warnings, 0)
        page = PdfReader(io.BytesIO(output)).pages[0]
        sticky, *others = [a.get_object() for a in page['/Annots']]
        self.assertEqual(sticky['/CreationDate'], 'D:20261221184242Z')
        self.assertEqual(sticky['/Contents'], 'Sticky')
        for annotation in others:
            self.assertNotIn('/CreationDate', annotation)

    def test_preserves_source_and_real_annotations(self):
        raw = sample_pdf()
        notes = [
            dict(page=1, kind='note', x=.1, y=.4, width=.035, height=.03, text='메모'),
            dict(page=1, kind='type', x=.2, y=.5, width=.4, height=.04, text='Type 직접 입력'),
        ]
        original = PdfReader(io.BytesIO(raw))
        output, warnings = build_annotated_pdf(raw, notes, [
            dict(page=1, start=0, end=5, quote='Hello', color='pink', note='')], [
            dict(page=1, text='Hello world')])
        self.assertTrue(output.startswith(raw))
        self.assertEqual(warnings, 0)
        page = PdfReader(io.BytesIO(output)).pages[0]
        self.assertEqual(page.extract_text(), original.pages[0].extract_text())
        self.assertEqual(page.mediabox, original.pages[0].mediabox)
        sticky, typed, highlight = [a.get_object() for a in page['/Annots']]
        self.assertEqual(sticky['/Subtype'], '/Text')
        self.assertEqual(sticky['/Contents'], '메모')
        self.assertEqual(typed['/Subtype'], '/FreeText')
        self.assertEqual(typed['/Contents'], 'Type 직접 입력')
        self.assertNotIn('/C', typed)
        self.assertIn('/AP', typed)
        self.assertEqual(highlight['/Subtype'], '/Highlight')
        self.assertEqual(len(highlight['/QuadPoints']), 8)
        self.assertNotIn('/Annots', original.pages[0])

    def test_rotated_visual_coordinates(self):
        raw = sample_pdf(90)
        visual = dict(page=1, kind='type', x=.1, y=.3, width=.2, height=.05, text='Margin')
        result, warnings = build_annotated_pdf(raw, [visual])
        page = PdfReader(io.BytesIO(result)).pages[0]
        annotation = page['/Annots'][0].get_object()
        expected = visual_rect(visual_page(page), .1, .3, .2, .05)
        for actual, value in zip(annotation['/Rect'], expected):
            self.assertAlmostEqual(float(actual), value)
        self.assertEqual(page.rotation, 90)
        self.assertFalse(warnings)

    def test_missing_text_never_highlights_unrelated_original(self):
        raw = sample_pdf()
        out, warnings = build_annotated_pdf(raw, [], [
            dict(page=1, start=0, end=4, quote='OCR only', color='green', note='')], [
            dict(page=1, text='Other words')])
        self.assertEqual(warnings, 1)
        self.assertEqual(PdfReader(io.BytesIO(out)).pages[0]['/Annots'][0].get_object()['/Subtype'], '/Text')

    def test_embedded_geometry_and_blank_page_skip_ocr(self):
        raw = sample_pdf()
        page = pdf_page_layout(raw, 1, ocr=False)
        self.assertEqual([w['text'] for w in page['words']], ['Hello', 'world'])
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        out = io.BytesIO()
        writer.write(out)
        with patch('pdf_local_ocr.recognize_words') as ocr:
            page = pdf_page_layout(out.getvalue(), 1, ocr=False)
            self.assertEqual(page['source'], 'scan')
            self.assertFalse(page['words'])
            ocr.assert_not_called()

    def test_long_pdf_opens_reads_exports_and_keeps_its_position_on_every_page(self):
        import sqlite3
        from studio_documents import teacher_reader_document
        from studio_reader_library import reader_library_init, reader_library_store
        from studio_reader_routes import apply_library_action
        writer = PdfWriter(clone_from=io.BytesIO(sample_pdf()))
        for _ in range(599):
            writer.add_page(writer.pages[0])
        out = io.BytesIO()
        writer.write(out)
        raw = out.getvalue()
        pages = teacher_reader_document(raw, '.pdf')
        self.assertEqual((len(pages), pages[-1]['page'], pages[-1]['text']), (600, 600, 'Hello world'))
        layout = pdf_page_layout(raw, 600, ocr=False)
        self.assertEqual((layout['count'], [w['text'] for w in layout['words']]), (600, ['Hello', 'world']))
        with self.assertRaises(LookupError):
            pdf_page_layout(raw, 601, ocr=False)
        exported, warnings = build_annotated_pdf(raw, [], [
            dict(page=600, start=0, end=5, quote='Hello', color='green', note='')], pages)
        self.assertEqual((warnings, len(PdfReader(io.BytesIO(exported)).pages[599]['/Annots'])), (0, 1))
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        reader_library_init(c)
        ident = reader_library_store(c, 'a', 'long.pdf', raw, pages, 1)
        apply_library_action(c, 'a', ident, dict(action='position', page=599, offset=3), 2)
        self.assertEqual(apply_library_action(c, 'a', ident, dict(action='open'), 3)['position_page'], 599)

    def test_first_page_thumbnail_is_small_and_does_not_render_word_layout(self):
        import base64
        from PIL import Image
        with patch('studio_pdf_layout.embedded_words') as embedded:
            data=pdf_first_page_thumbnail(sample_pdf())
            with Image.open(io.BytesIO(base64.b64decode(data))) as image:
                self.assertEqual(image.format,'JPEG')
                self.assertLessEqual(max(image.size),220)
                self.assertGreater(min(image.size),100)
            embedded.assert_not_called()

    def test_typewriter_format_is_exported_in_a_native_appearance(self):
        raw=sample_pdf()
        note=dict(page=1,kind='type',x=.2,y=.5,width=.5,height=.1,text='Styled',font_family='serif',font_size=24,font_color='red')
        output,_=build_annotated_pdf(raw,[note])
        annotation=PdfReader(io.BytesIO(output)).pages[0]['/Annots'][0].get_object()
        appearance=annotation['/AP']['/N'].get_object()
        self.assertEqual(appearance['/Resources']['/Font']['/F1']['/BaseFont'],'/Times-Roman')
        self.assertIn(b'12.000 Tf',appearance.get_data())
        self.assertIn(b'0.5725 0.1843 0.2235 rg',appearance.get_data())

    def test_extent_validation(self):
        base = dict(x=.2,y=.3,width=.1,height=.1,kind='type',text='Note')
        self.assertEqual(page_note_payload(base),base)
        for invalid in ({'width':.9}, {'height':float('nan')},{'width':0}):
            with self.assertRaises(ValueError):
                page_note_payload(dict(base,**invalid))
