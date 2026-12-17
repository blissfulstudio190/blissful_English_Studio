"""Convert allowlisted rich-editor styles to WordprocessingML run properties."""
import re
from xml.etree import ElementTree as ET

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
XML='http://www.w3.org/XML/1998/namespace'
FONTS={'Gowun Dodum','Georgia','Arial','Times New Roman','Verdana','Tahoma','Courier New','sans-serif','serif'}
SIZES=(10,13,16,18,24,32,48)
SEMANTIC_STYLES={'b':'bold','strong':'bold','i':'italic','em':'italic','u':'underline'}


def tag(name):
    return '{'+W+'}'+name


def element(parent,name,**attrs):
    return ET.SubElement(parent,tag(name),{tag(k):str(v) for k,v in attrs.items()})


def hex_color(value):
    value=value.strip()
    if re.fullmatch(r'#[0-9a-fA-F]{6}',value):
        return value[1:].upper()
    if re.fullmatch(r'#[0-9a-fA-F]{3}',value):
        return ''.join(c*2 for c in value[1:]).upper()
    rgb=re.fullmatch(r'rgb\(\s*(\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\s*\)',value)
    if rgb and all(0<=int(n)<=255 for n in rgb.groups()):
        return ''.join(f'{int(n):02X}' for n in rgb.groups())
    return None


def font_name(value):
    value=value.strip("'\"")
    return value if value in FONTS else None


def pixel_size(value):
    if re.fullmatch(r'\d{1,2}px',value):
        size=int(value[:-2])
        if 8<=size<=50:
            return size
    return None


# One explicit conversion per supported CSS property. Unsupported CSS never
# reaches Word XML. None signifies an unrecognized value, not a new style.
CSS_CONVERTERS={
    'font-family':('font',font_name),
    'font-size':('size',pixel_size),
    'color':('color',hex_color),
    'background-color':('bg',hex_color),
    'font-weight':('bold',lambda v:True if v in ('bold','700') else None),
    'font-style':('italic',lambda v:True if v=='italic' else None),
}


def apply_css(styles,css):
    for declaration in css.split(';'):
        key,sep,value=declaration.partition(':')
        converter=CSS_CONVERTERS.get(key.strip().lower())
        if sep and converter:
            field,transform=converter
            converted=transform(value.strip())
            if converted is not None:
                styles[field]=converted


def apply_font(styles,attrs):
    font=font_name(attrs.get('face',''))
    size=attrs.get('size')
    color=hex_color(attrs.get('color',''))
    if font:
        styles['font']=font
    if size in tuple('1234567'):
        styles['size']=SIZES[int(size)-1]
    if color:
        styles['color']=color


def inherited_style(parent,name,attrs):
    style=dict(parent)
    if name in SEMANTIC_STYLES:
        style[SEMANTIC_STYLES[name]]=True
    if name=='font':
        apply_font(style,attrs)
    apply_css(style,attrs.get('style',''))
    return style


def run_properties(run,style):
    """Only typed values from inherited_style may become attributes."""
    p=element(run,'rPr')
    if style.get('font'):
        font=style['font']
        element(p,'rFonts',ascii=font,hAnsi=font,eastAsia=font)
    if style.get('size'):
        element(p,'sz',val=round(style['size']*1.5))
    if style.get('color'):
        element(p,'color',val=style['color'])
    if style.get('bg'):
        element(p,'shd',val='clear',fill=style['bg'])
    for key,prop in [('bold','b'),('italic','i')]:
        if style.get(key):
            element(p,prop)
    if style.get('underline'):
        element(p,'u',val='single')
