from email.message import EmailMessage

from flask import jsonify, request, session

import studio_account_mail as account_mail
import studio_contact_agent as contact_agent
import studio_kakao_contact as kakao_contact
import studio_notice_visibility as notice_visibility
import studio_pass_orders as pass_orders
import studio_request_context as context
import studio_settings as settings
from studio_contact import (
    get_contact, contact_email_address, contact_items, contact_public_item, lookup_contact, new_contact, reply_contact,
)
from studio_items import StudioActionError, studio_text
from studio_request_context import auth, body, error, review_request
from studio_web import app


def send_contact_reply_email(address,reply_text,member):
    if not (settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and settings.MAIL_READY and (settings.BANK_ENABLED or (settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_')))):
        return 'unavailable'
    try:
        address=contact_email_address(address)
        msg=EmailMessage();msg['From']=settings.MAIL_FROM;msg['To']=address;msg['Subject']='[Blissful English Studio] 고객센터 답변'
        body_text='안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n문의하신 내용에 대한 답변입니다.\n\n'+reply_text
        if member: body_text+='\n\n로그인 후 고객센터에서도 답변을 확인하실 수 있습니다.\n'+settings.BASE_URL.rstrip('/')+'/?page=home&entry=contactCenterOpen'
        msg.set_content(body_text+'\n\n감사합니다.\nBlissful English Studio')
        return 'sent' if account_mail.deliver_email(msg) else 'failed_or_uncertain'
    except Exception:
        app.logger.warning('Contact reply delivery failed (details withheld)')
        return 'failed_or_uncertain'


def remember_guest_enquiry(account,ident):
    # A guest has no account. This signed session alone may ask a person to follow up.
    if not account: session['contact_enquiries']=[*session.get('contact_enquiries',[]),ident][-5:]


def follow_up(c,x,owner,teacher):
    """The asker's next step after an automatic answer, or None for any other request."""
    if teacher: return None
    if x.get('action')=='person':
        mine=lambda row: row['owner']==owner if owner else row['id'] in session.get('contact_enquiries',[])
        return contact_public_item(contact_agent.request_person(c,studio_text(x,'id',100),mine))
    if x.get('action')=='resend' and owner:
        return contact_public_item(contact_agent.resend_invoice(c,studio_text(x,'id',100),owner))
    return None


def register_routes(app):
    kakao_contact.register_routes(app)
    @app.route('/api/studio/contact',methods=['GET','POST'])
    def customer_contact():
        if review_request(): return error('Unavailable in review mode.',403)
        # Opening history must not consume the allowance for sending or handing off.
        if context.throttled('contact-history' if request.method=='GET' else 'customer-contact'): return error('잠시 후 다시 시도해 주세요.',429)
        with context.db() as c:
            teacher=auth()
            account=context.student(c)
            account=account if account and not account['guest_trial'] else None
            owner=account['id'] if account else None
            try:
                if request.method=='GET':
                    names=pass_orders.admin_student_display_names(c) if teacher else {}
                    if not teacher and not owner:
                        items=[contact_public_item(r) for ident in reversed(session.get('support_chats',[]))
                               if (r:=get_contact(c,ident)) and r['owner'].startswith('guest:')]
                        return jsonify(items=items)
                    return jsonify(items=contact_items(c,teacher,owner,names))
                x=body()
                action=x.get('action')
                if action=='new' and not teacher:
                    ident=new_contact(c,account,x)
                    # Only this explicit choice sends the enquiry's text to the provider.
                    chat=x.get('chat') is True
                    if chat and not account:
                        session['support_chats']=[*session.get('support_chats',[]),ident][-5:]
                    if x.get('ai') is not True:
                        if chat: return jsonify(ok=True,item=contact_public_item(get_contact(c,ident)))
                        return jsonify(ok=True)
                    remember_guest_enquiry(account,ident)
                elif action=='lookup' and not teacher:
                    return jsonify(items=[lookup_contact(c,x)])
                elif action=='reply' and teacher:
                    state=reply_contact(c,x,notice_visibility.queue_content_notification,send_contact_reply_email)
                    return jsonify(ok=True,email_state=state)
                elif item:=follow_up(c,x,owner,teacher):
                    return jsonify(ok=True,item=item)
                else: return error('Invalid request.',403)
            except StudioActionError as e: return error(str(e),e.status)
            except (ValueError,TypeError,KeyError): return error('문의 내용을 확인해 주세요.')
        # The enquiry is already saved, so no database connection waits for the provider.
        return jsonify(ok=True,item=contact_public_item(contact_agent.answer(ident,app.logger)))
