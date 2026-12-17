"""Build a small, editable DOCX study copy from sanitized rich text.
The source file is immutable; this intentionally does not reproduce complex
Word tables, graphics, fields or page layout from the source.
"""
import re
from html.parser import HTMLParser
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED
from studio_markup import RichCleaner

from studio_docx_styles import W, XML, tag, element, inherited_style, run_properties

BLOCKS={'p','div','li','h1','h2','h3','h4','blockquote'}


class StudyDocx(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.document=ET.Element(tag('document'));self.body=element(self.document,'body')
        self.para=None;self.stack=[];self.styles={}
    def paragraph(self):
        self.para=element(self.body,'p')
    def handle_starttag(self,name,attrs):
        if name in BLOCKS and (self.para is None or len(self.para)):
            self.paragraph()
        if name=='br':
            if self.para is None:
                self.paragraph()
            element(element(self.para,'r'),'br')
            return
        if name=='img':
            return
        style=inherited_style(self.styles,name,dict(attrs))
        self.stack.append((name,self.styles))
        self.styles=style

    def handle_endtag(self,name):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==name:
                self.styles=self.stack[i][1];del self.stack[i:];break
        if name in BLOCKS:self.para=None
    def handle_data(self,text):
        # XML 1.0 does not permit most control characters.
        text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',text)
        if not text:return
        if self.para is None:self.paragraph()
        r=element(self.para,'r')
        run_properties(r,self.styles)
        for i,line in enumerate(text.split('\n')):
            if i:element(r,'br')
            t=element(r,'t');t.set('{'+XML+'}space','preserve');t.text=line

class StudyCleaner(RichCleaner):
    """Keep the existing formatting allowlist; omit images and non-content elements."""
    def __init__(self):
        super().__init__();self.blocked=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','iframe','object','svg','math','template'):
            self.blocked.append(tag);return
        if not self.blocked and tag!='img':super().handle_starttag(tag,attrs)
    def handle_endtag(self,tag):
        if self.blocked:
            if tag==self.blocked[-1]:self.blocked.pop()
            return
        super().handle_endtag(tag)
    def handle_data(self,data):
        if not self.blocked:super().handle_data(data)


def editable_docx(rich,text):
    if not isinstance(text,str) or not text.strip() or len(text)>100000:
        raise ValueError('편집할 내용을 10만 자 이내로 입력해 주세요.')
    if rich is not None and (not isinstance(rich,str) or len(rich)>500000):raise ValueError('편집본 서식이 너무 큽니다.')
    cleaner=StudyCleaner();cleaner.feed(rich or '');html=cleaner.result()
    parser=StudyDocx()
    if html:parser.feed(html);parser.close()
    else:
        for line in text.split('\n'):
            parser.paragraph();parser.handle_data(line)
    if not any(n.text and n.text.strip() for n in parser.document.iter(tag('t'))):
        raise ValueError('편집할 텍스트가 없습니다.')
    xml=ET.tostring(parser.document,encoding='utf-8',xml_declaration=True)
    output=BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('_rels/.rels','<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/document.xml',xml)
    return output.getvalue(),html


def save_study_copy(c,owner,ident,data,stamp):
    """Create a new document via the existing retention/quota/ownership rules."""
    from pathlib import Path
    from studio_reader_library import reader_library_store
    from studio_documents import teacher_reader_document

    row=c.execute('SELECT name,filename,folder,tags FROM reader_library WHERE id=? AND owner=?',
                  (ident,owner)).fetchone()
    if not row or not row['filename'].lower().endswith(('.docx','.txt')):
        raise LookupError('Editable document not found.')
    raw,rich=editable_docx(data.get('rich'),data.get('text'))
    pages=teacher_reader_document(raw,'.docx')
    name=(Path(row['name']).stem+' (편집본)')[:230]+'.docx'
    edited=reader_library_store(c,owner,name,raw,pages,stamp)
    c.execute('UPDATE reader_library SET edit_rich=?,folder=?,tags=? WHERE id=? AND owner=?',
              (rich,row['folder'],row['tags'],edited,owner))
    return dict(id=edited)
