from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_request_context as context
import studio_settings as settings
import studio_site_content as site_content
from studio_certificates import CertificateError, certificate_payload
from studio_request_context import error


def register_routes(app):
    @app.get('/api/student/certificates')
    def student_certificates():
        # Only the authenticated member's real production records can be certified.
        if not context.is_live_member_environment():
            return error('정식 운영에서만 증빙서류를 발급할 수 있습니다.',403)
        with context.db(settings.DB) as c:
            account=context.student(c)
            if not account or account['guest_trial']:
                return error('회원 로그인 후 이용해 주세요.',401)
            try:
                payload = certificate_payload(c, account, context.now(), booking_slots.order_rows(c, account['id']),
                                              request.args, site_content.public_business_details)
            except CertificateError as exc:
                return error(str(exc), exc.status)
            response = jsonify(**payload)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
