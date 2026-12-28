from pathlib import Path

from flask import Response, abort, jsonify, redirect, request, session

from studio_time_blocks import embed_schedule
from studio_http import private_response
import studio_settings as settings
import studio_site_content as site_content
from studio_request_context import auth, db, error
from studio_learning_encouragement import encouragements
from studio_student_preview_data import preview_options, selected_snapshot


def sample_speaking_kit():
    """Reuse the public speaking widgets without cross-origin ES module requests in a sandbox."""
    static = Path(__file__).resolve().parent / 'static'
    files = ('speaking-kit/insights.js', 'speaking-kit/ui.js', 'speaking-kit/exam-report.js',
             'speaking-kit/bridge.js', 'speaking-review.js')
    # These four local modules only use named imports and single-line re-exports.
    body = '\n'.join(line.removeprefix('export ') for file in files
                     for line in (static / file).read_text(encoding='utf-8').splitlines()
                     if not line.startswith(('import ', 'export {')))
    return ("window.studioSampleKit=(()=>{\n" + body +
            "\nreturn {bridge,hub,overview,inbox,pair,compare,answerView};})();\n")


def preview_response(response):
    private_response(response)
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response



def register_routes(app):
    @app.get('/explore')
    def explore_student_screens():
        """Every member screen with invented data, for visitors deciding whether to join."""
        if settings.REVIEW_MODE:
            abort(404)
        if auth() or session.get('student_id'):
            return redirect('/')
        return sample_page(visitor=True)

    @app.get('/api/admin/student-preview-options')
    def teacher_student_preview_options():
        if not auth():
            return error('Admin login required.',403)
        with db() as c:
            rows = preview_options(c)
        return preview_response(jsonify(students=rows))

    @app.get('/teacher/student-preview')
    def teacher_student_preview():
        if not auth():
            return error('Admin login required.',403)
        return sample_page(request.args.get('student_id',''))


def sample_page(selected='', visitor=False):
    # No credentials, payment key or session switching. The sandbox cannot
    # access the parent origin or network APIs; snapshot data lives in memory.
    preview_student=dict(id='preview-student',name='Sample Student',english_first_name='Alex',
        english_last_name='Sample',english_middle_initial='',username='preview_student',
        email='sample@example.invalid',phone='010-0000-0000',phone_verified=1,verified=1,
        guest_trial=False,policy_version=settings.POLICY_VERSION,public_id='Alex S',avatar=None,
        email_notifications=False,push_notifications=False,bank_test_allowed=False)
    snapshot = None
    if selected:
        with db() as c:
            c.execute('PRAGMA query_only=ON')
            snapshot = selected_snapshot(c,selected)
        if snapshot is None:
            return error('Student account unavailable.',404)
        preview_student = snapshot.pop('student')
    preview_settings=dict(demo=False,test=False,review=False,public=True,policyVersion=settings.POLICY_VERSION,
        clientKey='',checkoutEnabled=False,cardRequestEnabled=True,bankTransferEnabled=True,
        bankAutoEnabled=True,bankAccount=dict(bank='샘플은행',account='000-0000',holder='미리보기'),
        cashReceiptEnabled=False,emailEnabled=False,notificationsEnabled=False,pushEnabled=False,
        contact=settings.CONTACT,business=site_content.public_business_details())
    if snapshot is None:
        preview_settings.update(cardInvoiceAuto=True, cashReceiptEnabled=True)
    payload=dict(config=preview_settings,me=dict(student=preview_student,teacher=False),preview=snapshot,visitor=visitor)
    if snapshot is None:
        # The sample student shows the owner's saved lines, never learner data.
        with db() as c:
            payload['encouragements'] = encouragements(c)
    page=embed_schedule(site_content.studio_page_with_business()).replace('<script src="/analytics-client.js"></script>','',1)
    # Inject before all page scripts so even early authentication code sees the mock identity.
    scripts = Path(__file__).resolve().parent / 'frontend' / 'js'
    modules = [] if snapshot is not None else [
        'preview-shell', 'preview-booking', 'preview-account', 'preview-learning',
        'preview-reader', 'preview-speaking', 'preview-community',
    ]
    modules.append('student-preview-runtime')
    preview_source = '\n;\n'.join((scripts / (name+'.js')).read_text(encoding='utf-8')
                                  for name in modules)
    if snapshot is None:
        preview_source += '\n;' + sample_speaking_kit()
    boot='<script type="application/json" id="studioBootstrap">'+site_content.seo_json(payload)+'</script><script>'+preview_source+'</script>'
    page=page.replace('</head>',boot+'</head>',1)
    response=Response(page,mimetype='text/html')
    response.headers['Content-Security-Policy']="sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; media-src blob: data:; connect-src 'none'; form-action 'none'; frame-src 'none'; base-uri 'none'; object-src 'none'; frame-ancestors 'self'"
    return preview_response(response)
