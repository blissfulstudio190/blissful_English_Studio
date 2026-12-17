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

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
XML='http://www.w3.org/XML/1998/namespace'
FONTS={'Gowun Dodum','Georgia','Arial','Times New Roman','Verdana','Tahoma','Courier New','sans-serif','serif'}
SIZES=(10,13,16,18,24,32,48)
def tag(name):return '{'+W+'}'+name
def element(parent,name,**attrs):return ET.SubElement(parent,tag(name),{tag(k):str(v) for k,v in attrs.items()})

def hex_color(value):
    value=value.strip()
    if re.fullmatch(r'#[0-9a-fA-F]{6}',value):return value[1:].upper()
    if re.fullmatch(r'#[0-9a-fA-F]{3}',value):return ''.join(c*2 for c in value[1:]).upper()
    rgb=re.fullmatch(r'rgb\(\s*(\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\s*\)',value)
    if rgb and all(0<=int(n)<=255 for n in rgb.groups()):return ''.join(f'{int(n):02X}' for n in rgb.groups())
    return None

class StudyDocx(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.document=ET.Element(tag('document'));self.body=element(self.document,'body')
        self.para=None;self.stack=[];self.styles={}
    def paragraph(self):
        self.para=element(self.body,'p')
    def handle_starttag(self,name,attrs):
        attrs=dict(attrs);style=dict(self.styles)
        if name in ('p','div','li','h1','h2','h3','h4','blockquote'):
            if self.para is None or len(self.para):self.paragraph()
        if name=='br':
            if self.para is None:self.paragraph()
            element(element(self.para,'r'),'br');return
        if name=='img':return
        if name in ('b','strong'):style['bold']=True
        if name in ('i','em'):style['italic']=True
        if name=='u':style['underline']=True
        if name=='font':
            if attrs.get('face') in FONTS:style['font']=attrs['face']
            if attrs.get('size') in tuple('1234567'):style['size']=SIZES[int(attrs['size'])-1]
            if hex_color(attrs.get('color','')):style['color']=hex_color(attrs['color'])
        for declaration in attrs.get('style','').split(';'):
            key,sep,value=declaration.partition(':');value=value.strip()
            if not sep:continue
            key=key.strip().lower()
            if key=='font-family' and value.strip("'\"") in FONTS:style['font']=value.strip("'\"")
            elif key=='font-size' and re.fullmatch(r'\d{1,2}px',value) and 8<=int(value[:-2])<=50:style['size']=int(value[:-2])
            elif key in ('color','background-color') and hex_color(value):style['color' if key=='color' else 'bg']=hex_color(value)
            elif key=='font-weight' and value in ('bold','700'):style['bold']=True
            elif key=='font-style' and value=='italic':style['italic']=True
        self.stack.append((name,self.styles));self.styles=style
    def handle_endtag(self,name):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==name:
                self.styles=self.stack[i][1];del self.stack[i:];break
        if name in ('p','div','li','blockquote','h1','h2','h3','h4'):self.para=None
    def handle_data(self,text):
        # XML 1.0 does not permit most control characters.
        text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',text)
        if not text:return
        if self.para is None:self.paragraph()
        r=element(self.para,'r');p=element(r,'rPr');s=self.styles
        if s.get('font'):element(p,'rFonts',ascii=s['font'],hAnsi=s['font'],eastAsia=s['font'])
        if s.get('size'):element(p,'sz',val=round(s['size']*1.5))
        if s.get('color'):element(p,'color',val=s['color'])
        if s.get('bg'):element(p,'shd',val='clear',fill=s['bg'])
        for style,prop in [('bold','b'),('italic','i')]:
            if s.get(style):element(p,prop)
        if s.get('underline'):element(p,'u',val='single')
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
