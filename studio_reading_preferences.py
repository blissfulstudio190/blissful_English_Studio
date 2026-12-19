"""Private teacher and member reading voice preferences."""
from flask import jsonify, request, session
from studio_speech_config import DEFAULT_READING_VOICE


def teacher_reading_voice(c):
    row=c.execute('SELECT speech_voice FROM teacher_identity WHERE id=1').fetchone()
    return row['speech_voice'] if row and row['speech_voice'] else DEFAULT_READING_VOICE


def valid_reading_voice(choice, voices):
    return isinstance(choice,str) and choice in ((set(voices)-{'ana'})|{'device:google','device:microsoft'})


def register_reading_preference_routes(app, *, connect, auth, review_request, student, body, error, voices):
    @app.route('/api/admin/speech-voice',methods=['GET','POST'])
    def admin_speech_voice():
        if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
        with connect() as c:
            if request.method=='POST':
                choice=body().get('voice')
                if not valid_reading_voice(choice,voices()): return error('Invalid voice.',400)
                c.execute('UPDATE teacher_identity SET speech_voice=? WHERE id=1',(choice,))
            response=jsonify(voice=teacher_reading_voice(c))
            response.headers['Cache-Control']='private, no-store'
            return response

    @app.post('/api/student/speech-voice')
    def student_speech_voice():
        if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
        try:
            x=body(); choice=x.get('voice')
            if not valid_reading_voice(choice,voices()): raise ValueError('Invalid voice.')
            with connect() as c:
                member=student(c)
                if not member or member['guest_trial'] or auth(): return error('Member sign-in required.',403)
                c.execute('UPDATE students SET speech_voice=? WHERE id=?',(choice,member['id']))
            return jsonify(voice=choice)
        except (ValueError,TypeError) as e: return error(str(e),400)
