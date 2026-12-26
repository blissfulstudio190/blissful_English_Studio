"""Read one small .xlsx sheet with the standard library, within fixed size limits."""
import base64
import binascii
from datetime import date, timedelta
from io import BytesIO
from posixpath import normpath
import re
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED

M = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
LINK = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
MAX_XML_BYTES = 8 * 1024 * 1024


def xml_part(archive, name):
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise ValueError('This Excel file is too large.')
    with archive.open(name) as part:
        xml = part.read(MAX_XML_BYTES + 1)
    if len(xml) > MAX_XML_BYTES or re.search(br'<!DOCTYPE|<!ENTITY', xml, re.IGNORECASE):
        raise ValueError('This Excel file cannot be read.')
    return ElementTree.fromstring(xml)


def cell_text(node):
    return ''.join(t.text or '' for t in node.iter(M+'t'))


def sheet_rows(archive):
    """Yield (Excel row number, {column letters: text or number}) from the first sheet."""
    book = xml_part(archive, 'xl/workbook.xml')
    sheet = book.find(f'{M}sheets/{M}sheet')
    if sheet is None:
        raise ValueError('This Excel file has no sheet.')
    target = next(r.get('Target') for r in xml_part(archive, 'xl/_rels/workbook.xml.rels')
                  if r.get('Id') == sheet.get(LINK))
    path = target.lstrip('/') if target.startswith('/') else normpath('xl/' + target)
    shared = ([cell_text(s) for s in xml_part(archive, 'xl/sharedStrings.xml').findall(M+'si')]
              if 'xl/sharedStrings.xml' in archive.namelist() else [])
    for number, row in enumerate(xml_part(archive, path).iter(M+'row'), 1):
        values = {}
        for cell in row.findall(M+'c'):
            value, kind = cell.findtext(M+'v'), cell.get('t', 'n')
            if kind == 'inlineStr':
                value = cell_text(cell)
            elif value and kind == 's':
                value = shared[int(value)]
            elif value and kind == 'n':
                value = float(value)
            if value not in (None, ''):
                values[re.sub(r'\d', '', cell.get('r', ''))] = value.strip() if isinstance(value, str) else value
        yield int(row.get('r', number)), values


def read_day(value):
    """Banks add the time to the date, as a fraction of a day or after a space. Keep the date."""
    try:
        if isinstance(value, float):
            return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
        parts = re.fullmatch(r'(\d{4})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})\.?(?:[\sT]+.*)?', value or '')
        return date(*map(int, parts.groups())).isoformat() if parts else ''
    except (ValueError, OverflowError):
        return ''


def read_won(value):
    """Return whole won, or None for anything that should be checked by the teacher."""
    if isinstance(value, str):
        digits = re.sub(r'[,\s₩원]', '', value)
        value = float(digits) if re.fullmatch(r'\d{1,10}', digits) else None
    return int(value) if value is not None and value == int(value) and 0 <= value <= 1000000000 else None


def read_text(value, limit):
    if isinstance(value, float):
        value = str(int(value)) if value.is_integer() else str(value)
    return (value or '')[:limit]


def open_rows(encoded):
    """Decode an uploaded workbook and return the filled rows of its first sheet."""
    if not isinstance(encoded, str) or not encoded or len(encoded) > UPLOAD_MAX_ENCODED:
        raise ValueError('Choose an Excel file up to 3 MB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > UPLOAD_MAX_BYTES:
            raise ValueError('Choose an Excel file up to 3 MB.')
        with ZipFile(BytesIO(raw)) as archive:
            return [r for r in sheet_rows(archive) if r[1]]
    except (binascii.Error, BadZipFile, KeyError, IndexError, StopIteration, ElementTree.ParseError):
        raise ValueError('Upload the .xlsx template. Files with a password cannot be read.') from None
