"""Read WordprocessingML for the private text reader and the structured lesson preview."""
import re
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SEPARATORS = {W+'tab': '\t', W+'br': '\n', W+'cr': '\n'}
MAX_XML_BYTES = 5 * 1024 * 1024


def document_element(raw):
    with ZipFile(BytesIO(raw)) as archive:
        info = archive.getinfo('word/document.xml')
        if info.file_size > MAX_XML_BYTES:
            raise ValueError('Word document is too large.')
        with archive.open(info) as document:
            xml = document.read(MAX_XML_BYTES + 1)
    # Check actual inflated data too. Word content has no need for DTD declarations.
    if len(xml) > MAX_XML_BYTES or re.search(br'<!DOCTYPE|<!ENTITY', xml, re.IGNORECASE):
        raise ValueError('Unsupported Word document.')
    return ElementTree.fromstring(xml)


def paragraph_text(paragraph):
    return ''.join((node.text or '') if node.tag == W+'t' else SEPARATORS.get(node.tag, '')
                   for node in paragraph.iter())


def document_text(raw):
    return '\n\n'.join(paragraph_text(p) for p in document_element(raw).iter(W+'p'))


def preview_blocks(raw):
    body = document_element(raw).find(W+'body')
    if body is None:
        raise ValueError('Missing body')
    length = 0

    def bounded_text(paragraph):
        nonlocal length
        text = paragraph_text(paragraph)
        length += len(text)
        if length > 95000:
            raise ValueError('Document too long')
        return text

    blocks = []
    for node in body:
        if node.tag == W+'p':
            style = node.find(W+'pPr/'+W+'pStyle')
            blocks.append(dict(kind='paragraph', text=bounded_text(node), style=style.get(W+'val','') if style is not None else ''))
        elif node.tag == W+'tbl':
            rows = [['\n'.join(bounded_text(p) for p in cell.iter(W+'p')) for cell in row.findall(W+'tc')]
                    for row in node.findall(W+'tr')]
            blocks.append(dict(kind='table', rows=rows))
        if len(blocks) > 3000:
            raise ValueError('Too many blocks')
    return blocks
