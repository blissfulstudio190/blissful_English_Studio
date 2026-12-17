from flask import Response, jsonify, request

import studio_access_policy as access_policy
import studio_board_routes as board_routes
import studio_booking_changes as booking_changes
import studio_booking_history as booking_history
import studio_booking_routes as booking_routes
import studio_booking_slots as booking_slots
import studio_lesson_reviews as lesson_reviews
import studio_member_sessions as member_sessions
import studio_pass_checkout as pass_checkout
import studio_pass_orders as pass_orders
import studio_payment_results as payment_results
import studio_public_config as public_config
import studio_request_context as context
import studio_settings as settings
import studio_site_content as site_content
import studio_workspace_view as workspace_view
from studio_request_context import body, error


def reviewer_policies():
    return jsonify(version=settings.POLICY_VERSION,approved=False,contact=settings.BUSINESS['BUSINESS_EMAIL'],**{n:site_content.policy_text(n) for n in site_content.POLICY_TITLES})


def register_routes(app):
    # Isolated public reviewer entry. Reuse the real student HTML and a narrow API allowlist.
    @app.get('/review')
    def reviewer_studio():
        if not settings.REVIEW_ENABLED: return error('Not found.',404)
        page=site_content.studio_page_with_business()
        old="fetch('/api/'+path"
        if old not in page: return error('Review frontend is incompatible. Contact the studio.',503)
        page=page.replace(old,"fetch('/review/api/'+path")
        page=page.replace("location.origin+'/payment/success'","location.origin+'/review/payment/success'").replace("location.origin+'/payment/fail'","location.origin+'/review/payment/fail'")
        page=page.replace('</head>','<style>#forgotPassword,#aboutStart,#profileNav,#editProfile,.comment-form,.comment-delete{display:none!important}</style></head>',1)
        page=page.replace('<body>','<body><div style="text-align:center;padding:8px;background:#fff0df;color:#624526;font:14px Georgia,&quot;Times New Roman&quot;,&quot;Liberation Serif&quot;,&quot;Noto Serif&quot;,&quot;Gowun Dodum&quot;,&quot;Noto Sans KR&quot;,serif">심사 전용 테스트 사이트 · 실제 결제 및 실제 수업 예약이 아닙니다.</div>',1)
        response=Response(member_sessions.add_studio_bootstrap(page),mimetype='text/html')
        response.vary.add('Cookie')
        return response

    @app.route('/review/api/<path:operation>',methods=['GET','POST'])
    def reviewer_api(operation):
        if not settings.REVIEW_ENABLED: return error('Not found.',404)
        # Guest reads are restricted to the isolated catalog/calendar. Login is only to the seeded account.
        if request.method=='GET':
            guest={'config':public_config.config,'student/me':member_sessions.student_me,'slots':booking_slots.get_slots,'policies':reviewer_policies,'studio/reviews':lesson_reviews.public_reviews}
            if operation in guest: return guest[operation]()
            allowed={'student/passes':pass_orders.student_passes,'student/history':booking_history.student_history,'studio/workspace':workspace_view.studio_workspace,'board':board_routes.board_list}
        else:
            if operation=='student/login':
                if str(body().get('email','')).strip().lower()!=settings.REVIEW_EMAIL:
                    if context.throttled('review_login'): return error('Too many attempts. Try again later.',429)
                    return error('Use the review account supplied by the studio.',401)
                return member_sessions.student_login()
            allowed={'student/logout':member_sessions.student_logout,'student/accept-policies':access_policy.accept_policies,'passes/purchase':pass_checkout.purchase,'book':booking_routes.book,'student/change':booking_changes.change_booking}
        if operation not in allowed: return error('This feature is unavailable in the review environment.',403)
        with context.db() as c:
            a=context.student(c)
            if not a or a['id']!=settings.REVIEW_ID: return error('Please sign in with the review account.',401)
        return allowed[operation]()

    @app.get('/review/payment/success')
    def reviewer_payment_success():
        if not settings.REVIEW_ENABLED: return error('Not found.',404)
        return payment_results.payment_success()

    @app.get('/review/payment/fail')
    def reviewer_payment_fail():
        if not settings.REVIEW_ENABLED: return error('Not found.',404)
        return payment_results.payment_fail()
