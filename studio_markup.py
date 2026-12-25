"""Allowlisted rich-text sanitization shared by studio pages."""
import base64, re
from io import BytesIO
from html import escape
from html.parser import HTMLParser
from PIL import Image

HEX_COLOR = r'#[0-9a-fA-F]{3,6}'
COLOR = re.compile(HEX_COLOR + r'|rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)')
STYLE_VALUES = {
    'font-size': re.compile(r'(?:[8-9]|[1-9][0-9]|1[0-3][0-9]|14[0-4])px|small|medium|large|x-large|xx-large'),
    'color': COLOR, 'background-color': COLOR,
    'font-weight': re.compile(r'bold|normal|400|700'), 'font-style': re.compile(r'italic|normal'),
}
IMAGE_DATA = re.compile(r'data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)')


def valid_image(src):
    if len(src) > 900000:
        return False
    match = IMAGE_DATA.fullmatch(src)
    if not match:
        return False
    try:
        raw = base64.b64decode(match[2], validate=True)
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 12000000 or image.format.lower() != match[1]:
                return False
            image.verify()
        return True
    except Exception:
        return False


class RichCleaner(HTMLParser):
    tags={'b','strong','i','em','u','s','strike','div','p','br','span','font','ul','ol','li','img','h1','h2','h3','h4','blockquote','sub','sup'}
    fonts={'Gowun Dodum','Georgia','Arial','Times New Roman','Verdana','Tahoma','Courier New','sans-serif','serif',
           'Gaegu','Nanum Pen Script','Gamja Flower'}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out=[]; self.stack=[]; self.images=0
    def allowed_styles(self, css):
        styles = []
        for item in css.split(';'):
            key, _, value = item.partition(':')
            key, value = key.strip().lower(), value.strip()
            if key == 'font-family':
                value = value.strip("\"'")
                if value not in self.fonts:
                    continue
            elif key not in STYLE_VALUES or not STYLE_VALUES[key].fullmatch(value):
                continue
            styles.append(f'{key}:{value}')
        return ';'.join(styles)

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags:
            return
        attrs = dict(attrs)
        safe = []
        if tag == 'img':
            src = attrs.get('src') or ''
            # Once the output is full, additional images cannot contribute any markup.
            if self.images >= 6 or not valid_image(src):
                return
            self.images += 1
            safe.extend((('src',src), ('alt','첨부 이미지')))
        elif tag == 'font':
            face = (attrs.get('face') or '').strip("\"'")
            if face in self.fonts:
                safe.append(('face',face))
            for attr, pattern in (('size','[1-7]'), ('color',HEX_COLOR)):
                if re.fullmatch(pattern, attrs.get(attr) or ''):
                    safe.append((attr,attrs[attr]))
        style = self.allowed_styles(attrs.get('style') or '')
        if style:
            safe.append(('style',style))
        attributes = ''.join(f' {key}="{escape(value, quote=True)}"' for key,value in safe)
        self.out.append(f'<{tag}{attributes}>')
        if tag not in ('br','img'):
            self.stack.append(tag)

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

