import base64
import time
import wave
from io import BytesIO

from flask import jsonify, request, session

import studio_request_context as context
from studio_items import studio_text
from studio_request_context import auth, body, error, review_request


def register_routes(app):
    @app.route('/api/studio/shared-recording/<item_id>',methods=['GET','POST'])
    def shared_recording(item_id):
        if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
        with context.db() as c:
            teacher=auth(); member=context.student(c)
            if not teacher and (not member or member['guest_trial']): return error('Sign in first.',403)
            if request.method=='POST' and teacher: return error('Only the student can share or remove a recording.',403)
            if request.method=='POST': c.execute('BEGIN IMMEDIATE')
            item=c.execute("SELECT i.id,i.owner FROM studio_items i JOIN students s ON s.id=i.owner WHERE i.id=? AND i.kind IN ('vocab','scrap')",(item_id,)).fetchone()
            if not item or (not teacher and item['owner']!=member['id']): return error('Learning item not found.',404)
            if request.method=='GET':
                if request.args.get('audio')=='1':
                    r=c.execute('SELECT audio FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
                    if not r: return error('Recording not found.',404)
                    from flask import send_file
                    response=send_file(BytesIO(r['audio']),mimetype='audio/wav',conditional=True,download_name='student-recording.wav',max_age=0)
                    response.headers['Cache-Control']='private, no-store';response.headers['X-Content-Type-Options']='nosniff'
                    return response
                r=c.execute('SELECT reference,duration,created FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
                response=jsonify(recording=dict(r) if r else None);response.headers['Cache-Control']='private, no-store';return response
            try: x=body()
            except ValueError: return error('Invalid request.')
            if x.get('action')=='delete':
                c.execute('DELETE FROM student_shared_recordings WHERE item_id=?',(item_id,));c.commit();return jsonify(recording=None)
            if x.get('action')!='share' or x.get('consent') is not True: return error('Choose to share the recording with your teacher.',403)
            if context.throttled('shared_recording'): return error('잠시 후 다시 시도해 주세요.',429)
            try:
                reference=studio_text(x,'reference',500)
                encoded=x.get('audio','')
                if not isinstance(encoded,str) or len(encoded)>1300000: raise ValueError('30초 이하 녹음만 공유할 수 있습니다.')
                audio=base64.b64decode(encoded,validate=True)
                if len(audio)>960044: raise ValueError('녹음 용량이 너무 큽니다.')
                with wave.open(BytesIO(audio),'rb') as w:
                    frames=w.getnframes()
                    if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000) or not 1600<=frames<=480000 or len(w.readframes(frames))!=frames*2: raise ValueError('녹음 형식을 확인해 주세요.')
                duration=round(frames/16000,1)
            except (ValueError,TypeError,wave.Error,EOFError): return error('녹음을 다시 시도해 주세요. (30초 이하)')
            previous=c.execute('SELECT 1 FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
            if not previous and c.execute('SELECT COUNT(*) FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(item['owner'],)).fetchone()[0]>=50: return error('공유 녹음은 최대 50개까지 저장할 수 있습니다. 기존 녹음을 삭제해 주세요.',409)
            created=time.time()
            c.execute('INSERT INTO student_shared_recordings(item_id,reference,audio,duration,created) VALUES(?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET reference=excluded.reference,audio=excluded.audio,duration=excluded.duration,created=excluded.created',(item_id,reference,audio,duration,created));c.commit()
            return jsonify(recording=dict(reference=reference,duration=duration,created=created))
