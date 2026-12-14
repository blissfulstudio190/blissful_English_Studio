"""Allowlisted rich-text sanitization shared by studio pages."""
import base64, re
from io import BytesIO
from html import escape
from html.parser import HTMLParser
from PIL import Image

class RichCleaner(HTMLParser):
    tags={'b','strong','i','em','u','s','strike','div','p','br','span','font','ul','ol','li','img','h1','h2','h3','h4','blockquote','sub','sup'}
    fonts={'Gowun Dodum','Georgia','Arial','Times New Roman','Verdana','Tahoma','Courier New','sans-serif','serif'}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out=[]; self.stack=[]; self.images=0
    def handle_starttag(self,tag,attrs):
        if tag not in self.tags: return
        a=dict(attrs); safe=[]
        if tag=='img':
            src=a.get('src') or ''
            if not re.fullmatch(r'data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+',src) or len(src)>900000: return
            try:
                raw=base64.b64decode(src.split(',',1)[1],validate=True)
                with Image.open(BytesIO(raw)) as im:
                    if im.width*im.height>12000000 or im.format.lower()!=src.split('/')[1].split(';')[0]: return
                    im.verify()
            except Exception: return
            self.images+=1
            if self.images>6: return
            safe.append(('src',src)); safe.append(('alt','첨부 이미지'))
        if tag=='font':
            if a.get('face','').strip("\"'") in self.fonts: safe.append(('face',a['face'].strip("\"'")))
            if re.fullmatch('[1-7]',a.get('size') or ''): safe.append(('size',a['size']))
            if re.fullmatch(r'#[0-9a-fA-F]{3,6}',a.get('color') or ''): safe.append(('color',a['color']))
        styles=[]
        for item in (a.get('style') or '').split(';'):
            key,sep,val=item.partition(':'); key=key.strip().lower(); val=val.strip()
            if not sep: continue
            if key=='font-family' and val.strip("\"'") in self.fonts: styles.append(key+':'+val.strip("\"'"))
            elif key=='font-size' and re.fullmatch(r'(?:[8-9]|[1-4][0-9]|50)px|small|medium|large|x-large|xx-large',val): styles.append(key+':'+val)
            elif key in ('color','background-color') and re.fullmatch(r'#[0-9a-fA-F]{3,6}|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)',val): styles.append(key+':'+val)
            elif key=='font-weight' and val in ('bold','normal','400','700'): styles.append(key+':'+val)
            elif key=='font-style' and val in ('italic','normal'): styles.append(key+':'+val)
        if styles: safe.append(('style',';'.join(styles)))
        self.out.append('<'+tag+''.join(' '+k+'="'+escape(v,quote=True)+'"' for k,v in safe)+'>')
        if tag not in ('br','img'): self.stack.append(tag)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in ('br','img'): self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag in self.stack:
            while self.stack:
                last=self.stack.pop();self.out.append('</'+last+'>')
                if last==tag: break
    def handle_data(self,data): self.out.append(escape(data))
    def result(self):
        self.close()
        while self.stack: self.out.append('</'+self.stack.pop()+'>')
        return ''.join(self.out)

def clean_rich(value):
    if value is None or value=='': return None
    if not isinstance(value,str) or len(value)>1500000: raise ValueError('본문 이미지 용량을 줄여 주세요 (서식 포함 최대 1.5 MB).')
    c=RichCleaner(); c.feed(value); return c.result()

