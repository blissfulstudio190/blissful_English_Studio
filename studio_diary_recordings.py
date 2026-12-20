"""Private diary recordings; owner-scoped writes and WAV validation."""
import base64
import uuid
import wave
from io import BytesIO
from flask import request, Response
from studio_http import PRIVATE_CACHE
from studio_diary_schema import ensure_diary_schema as schema


def delete_recording(c, owner, day, data, reply):
    ident=data.get('id')
    if not isinstance(ident,str):
        return reply(400,error='녹음을 확인해 주세요.')
    if not c.execute('DELETE FROM diary_recordings WHERE id=? AND owner=? AND day=?',(ident,owner,day)).rowcount:
        return reply(404,error='녹음을 찾을 수 없습니다.')


def decode_audio(encoded):
    raw=base64.b64decode(encoded,validate=True)
    with wave.open(BytesIO(raw),'rb') as wav:
        frames=wav.getnframes()
        if wav.getparams()[:3]!=(1,2,16000) or not 0<frames<=480000 or len(wav.readframes(frames))!=frames*2 or len(raw)>960044:
            raise ValueError()
    return raw


def save_recording(c, owner, day, data, reply, now):
    if data.get('consent') is not True:
        return reply(403,error='개인 녹음 저장에 동의해 주세요.')
    reference=data.get('reference')
    encoded=data.get('audio')
    if not isinstance(reference,str) or not 1<=len(reference)<=500 or not isinstance(encoded,str) or len(encoded)>1300000:
        return reply(400,error='녹음 또는 연습 문장을 확인해 주세요.')
    try:
        raw = decode_audio(encoded)
    except (ValueError,EOFError,wave.Error):
        return reply(400,error='30초 이하의 녹음을 저장해 주세요.')
    if c.execute('SELECT COUNT(*) FROM diary_recordings WHERE owner=? AND day=?',(owner,day)).fetchone()[0]>=5:
        return reply(409,error='일기당 녹음 5개까지 저장할 수 있어요. 이전 녹음을 삭제해 주세요.')
    if c.execute('SELECT COALESCE(SUM(length(audio)),0) FROM diary_recordings WHERE owner=?',(owner,)).fetchone()[0]+len(raw)>50*1024*1024:
        return reply(409,error='녹음 저장 용량을 초과했어요. 이전 녹음을 삭제해 주세요.')
    c.execute('INSERT INTO diary_recordings VALUES(?,?,?,?,?,?)',(uuid.uuid4().hex,owner,day,reference,raw,now().isoformat()))


def register_diary_recordings(app, db, diary_owner, now, reply, diary_entry_key):
    @app.route('/api/student/diary/recordings',methods=['GET','POST'])
    def diary_recordings():
        owner=diary_owner()
        if not owner:
            return reply(403,error='회원 로그인 후 이용해 주세요.')
        data=request.get_json(silent=True) if request.method=='POST' else request.args
        if not hasattr(data,'get'):
            return reply(400,error='잘못된 요청입니다.')
        day=data.get('day','')
        key=diary_entry_key(day,data.get('entry_id'))
        if not key or day>now().date().isoformat():
            return reply(400,error='일기 날짜 또는 항목을 확인해 주세요.')
        day=key
        with db() as c:
            schema(c)
            if request.method=='POST':
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM private_diary WHERE owner=? AND day=?',(owner,day)).fetchone():
                    return reply(404,error='일기를 먼저 저장해 주세요.')
                action=data.get('action')
                if action == 'delete':
                    failure = delete_recording(c, owner, day, data, reply)
                elif action == 'save':
                    failure = save_recording(c, owner, day, data, reply, now)
                else:
                    return reply(400,error='잘못된 요청입니다.')
                if failure is not None:
                    return failure
                c.commit()
            rows=c.execute('SELECT id,reference,created FROM diary_recordings WHERE owner=? AND day=? ORDER BY created DESC,id DESC',(owner,day)).fetchall()
            return reply(items=[dict(r) for r in rows])

    @app.get('/api/student/diary/recordings/audio')
    def diary_recording_audio():
        owner=diary_owner()
        if not owner:
            return reply(403,error='회원 로그인 후 이용해 주세요.')
        with db() as c:
            schema(c)
            row=c.execute('SELECT audio FROM diary_recordings WHERE owner=? AND id=?',(owner,request.args.get('id',''))).fetchone()
            if not row:
                return reply(404,error='녹음을 찾을 수 없습니다.')
            return Response(row['audio'],mimetype='audio/wav',headers={'Cache-Control':PRIVATE_CACHE,'X-Content-Type-Options':'nosniff'})
