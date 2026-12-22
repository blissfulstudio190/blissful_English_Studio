"""Validate and store owner-scoped diary photos without trusting client MIME types."""
import base64
from io import BytesIO
from PIL import Image, ImageOps
from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED


def image_from_payload(data):
    if 'image' not in data:
        return None
    value=data['image']
    if value=='':
        return b''
    if not isinstance(value,str) or len(value)>UPLOAD_MAX_ENCODED:
        raise ValueError('이미지는 3MB 이하로 첨부해 주세요.')
    try:
        raw=base64.b64decode(value,validate=True)
        if not raw or len(raw)>UPLOAD_MAX_BYTES:
            raise ValueError()
        with Image.open(BytesIO(raw)) as source:
            if source.format not in ('JPEG','PNG','WEBP') or source.width*source.height>16000000:
                raise ValueError()
            if getattr(source,'is_animated',False):
                raise ValueError()
            image=ImageOps.exif_transpose(source).convert('RGB')
            image.thumbnail((1280,1280))
            output=BytesIO()
            image.save(output,format='JPEG',quality=82,optimize=True)
            result=output.getvalue()
            if len(result)>1024*1024:
                raise ValueError()
            return result
    except (ValueError,OSError,Image.DecompressionBombError,TypeError,OverflowError):
        raise ValueError('JPG, PNG 또는 WebP 사진을 3MB 이하로 첨부해 주세요.')


def image_position(data, max_chars):
    position=data.get('image_position',-1)
    if type(position) is not int or not -1<=position<=max_chars:
        raise ValueError('사진 위치를 확인해 주세요.')
    return position


def set_image(c, scope, owner, day, value, position=None):
    if value is None:
        if position is not None:
            c.execute('UPDATE diary_images SET position=? WHERE scope=? AND owner=? AND day=?',(position,scope,owner,day))
        return
    if not value:
        c.execute('DELETE FROM diary_images WHERE scope=? AND owner=? AND day=?',(scope,owner,day))
    else:
        c.execute("""INSERT INTO diary_images(scope,owner,day,image,position) VALUES(?,?,?,?,?)
            ON CONFLICT(scope,owner,day) DO UPDATE SET image=excluded.image,position=excluded.position""",(scope,owner,day,value,-1 if position is None else position))


def stored_image_position(c,scope,owner,day):
    row=c.execute('SELECT position FROM diary_images WHERE scope=? AND owner=? AND day=?',(scope,owner,day)).fetchone()
    return row['position'] if row else -1


def image_exists(c, scope, owner, day):
    return bool(c.execute('SELECT 1 FROM diary_images WHERE scope=? AND owner=? AND day=?',(scope,owner,day)).fetchone())
