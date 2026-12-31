"""A small PDF with real text, made without a drawing library."""
from io import BytesIO


def text_pdf(*pages):
    objects = ['<</Type/Catalog/Pages 2 0 R>>', None, '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
    kids = []
    for lines in pages:
        text = ' '.join('(' + line.replace('(', r'\(').replace(')', r'\)') + ") '" for line in lines)
        stream = f'BT /F1 20 Tf 28 TL 60 720 Td {text} ET'
        objects.append(f'<</Length {len(stream)}>>stream\n{stream}\nendstream')
        objects.append(f'<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents {len(objects)} 0 R/Resources<</Font<</F1 3 0 R>>>>>>')
        kids.append(f'{len(objects)} 0 R')
    objects[1] = f'<</Type/Pages/Kids[{" ".join(kids)}]/Count {len(kids)}>>'
    out, places = '%PDF-1.4\n', []
    for number, body in enumerate(objects, 1):
        places.append(len(out))
        out += f'{number} 0 obj\n{body}\nendobj\n'
    start = len(out)
    out += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n' + ''.join(f'{at:010d} 00000 n \n' for at in places)
    return (out + f'trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF').encode('latin-1')


def scanned_pdf(*pages):
    """The same pages as pictures, so the document holds no text."""
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument(text_pdf(*pages))
    pictures = [page.render(scale=2).to_pil().convert('L') for page in document]
    document.close()
    out = BytesIO()
    pictures[0].save(out, 'PDF', resolution=144, save_all=True, append_images=pictures[1:])
    return out.getvalue()


STORY = (["Sherlock Holmes and the Duke's Son"],
         ['A strange visitor came to Baker Street.', 'He fell down on the floor at once.', 'Holmes put a cushion under his head.',
          'The man opened his eyes slowly.', 'He asked for a glass of milk.', 'Then he began to tell his story to us.'],
         ["The Duke's only son has disappeared.", 'Nobody saw him leave the school.'])
