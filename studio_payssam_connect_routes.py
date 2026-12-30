"""Teacher-only sign-in to Payssam. Request bodies hold a password: never log them."""
import studio_invoice_resend as invoice_resend
import studio_payssam_connect as connect
import studio_payssam_session as payssam_session
import studio_request_context as context
import studio_settings as settings
from studio_http import private_json
from studio_request_context import body, error, teacher_required


def register_routes(app):
    @app.get('/api/admin/payssam-connect')
    @teacher_required('선생님 로그인이 필요합니다.')
    def payssam_connect_state():
        with context.db(settings.DB) as c:
            return private_json(available=connect.available(), needed=payssam_session.needs_login(c))

    @app.post('/api/admin/payssam-connect')
    @teacher_required('선생님 로그인이 필요합니다.')
    def payssam_connect():
        if not connect.available():
            return error('결제선생 자동 발송이 꺼져 있어요.', 409)
        try:
            data = body()
            action = data.get('action')
            if action == 'stop':
                connect.close()
                return private_json(step='closed')
            if action in ('start', 'login') and context.throttled('payssam-connect'):
                return error('여러 번 시도했어요. 5분 뒤 다시 해 주세요.', 429)
            reply = connect.start() if action == 'start' else connect.ask(
                data.get('token', ''), connect.command_from(data))
        except ValueError as exc:
            return error(str(exc))
        except connect.ConnectError as exc:
            return error(str(exc), 409)
        if reply['step'] == 'connected':
            payssam_session.renewed(settings.DB)
            # Waiting invoices go out now instead of at the worker's next turn.
            invoice_resend.wake()
        return private_json(reply)
