"""Scoped customer enquiries and reply persistence, separate from delivery."""
import hashlib
import hmac
import re
import secrets
import time

from studio_items import StudioActionError, decode_item, studio_read, studio_save, studio_text


def contact_email_address(value):
    if not isinstance(value,str): raise ValueError('Invalid email.')
    value=value.strip().lower()
    if len(value)>200 or value.endswith('.invalid') or not re.fullmatch(r'[A-Za-z0-9.!#$%&*+/=?^_{}|~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}',value):
        raise ValueError('Invalid email.')
    return value

def contact_reply_email(c,row):
    if row['owner'].startswith('guest:'):
        return row.get('contact_email','')
    account=c.execute('SELECT email FROM students WHERE id=? AND verified=1',(row['owner'],)).fetchone()
    return account['email'] if account else ''

def contact_public_item(row,teacher=False):
    result={k:v for k,v in row.items() if k not in ('guest_digest','contact_email','resend_order')}
    if not teacher and row.get('resend_order'): result['can_resend']=True
    result['replies']=[dict(r) if teacher else {k:v for k,v in r.items() if k!='email_state'} for r in row.get('replies',[])]
    if teacher and row.get('contact_email'): result['contact_email']=row['contact_email']
    return result


def get_contact(c, ident):
    row=c.execute("SELECT id,kind,owner,payload,created FROM studio_items WHERE id=? AND kind='customer_enquiry'",(ident,)).fetchone()
    return decode_item(row) if row else None


def contact_items(c, teacher, owner, names):
    if not teacher and not owner:
        return []
    items=[]
    for row in studio_read(c,'customer_enquiry',None if teacher else owner,limit=200):
        result=contact_public_item(row,teacher)
        if teacher:
            result['student_display_name']=names.get(row['owner'],row.get('name',''))
        items.append(result)
    return items


def new_contact(c, account, data):
    title=studio_text(data,'title',160)
    text=studio_text(data,'text',6000)
    name=account['name'] if account else studio_text(data,'name',100)
    payload=dict(title=title,text=text,name=name,replies=[])
    if data.get('language')=='en':
        payload['language']='en'
    if not account:
        try:
            payload['contact_email']=contact_email_address(data.get('email'))
        except ValueError:
            raise StudioActionError('답변받으실 이메일 주소를 확인해 주세요.',400)
    c.execute('BEGIN IMMEDIATE')
    ident=studio_save(c,'customer_enquiry',account['id'] if account else 'guest:'+secrets.token_hex(16),payload)
    c.commit()
    return ident


def lookup_contact(c, data):
    # Legacy issued tokens only; no new tokens are created.
    code=studio_text(data,'code',150)
    ident,sep,token=code.partition('.')
    row=get_contact(c,ident)
    if (not sep or not row or not row['owner'].startswith('guest:') or
            not hmac.compare_digest(row.get('guest_digest',''),hashlib.sha256(token.encode()).hexdigest())):
        raise StudioActionError('접수번호를 확인해 주세요.',404)
    return contact_public_item(row)


def contact_payload(row):
    return {k:v for k,v in row.items() if k not in ('id','kind','owner','created')}


def update_reply_delivery(c, ident, reply_id, state):
    fresh=get_contact(c,ident)
    if not fresh:
        return
    saved=contact_payload(fresh)
    for item in saved['replies']:
        if item['id']==reply_id:
            item['email_state']=state
    studio_save(c,'customer_enquiry',fresh['owner'],saved,ident)


def reply_contact(c, data, notify, deliver):
    ident=studio_text(data,'id',100)
    text=studio_text(data,'text',6000)
    c.execute('BEGIN IMMEDIATE')
    row=get_contact(c,ident)
    if not row:
        raise StudioActionError('Inquiry not found.',404)
    payload=contact_payload(row)
    if len(payload['replies'])>=100:
        raise StudioActionError('Reply limit reached.',409)
    address=contact_reply_email(c,row)
    reply=dict(id=secrets.token_hex(12),text=text,created=time.time(),
               email_state='sending' if address else 'no_email')
    payload['replies'].append(reply)
    # A person has taken over: nothing is waiting, and no invoice may be sent beside theirs.
    payload.pop('needs_person',None);payload.pop('resend_order',None)
    studio_save(c,'customer_enquiry',row['owner'],payload,ident)
    notify(c,'contact_reply_notice',reply['id'],owner=row['owner'])
    c.commit()
    # Never hold a write transaction across external email delivery.
    state=deliver(address,text,not row['owner'].startswith('guest:')) if address else 'no_email'
    c.execute('BEGIN IMMEDIATE')
    update_reply_delivery(c,ident,reply['id'],state)
    c.commit()
    return state
