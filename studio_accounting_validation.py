"""Validate manual ledger entries, reporting periods and KRW amounts."""
import base64
import binascii
import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED

CATEGORIES=('Rent','Utilities','Hosting / software','Azure Speech','OpenAI','Marketing','Teaching materials','Equipment','Office supplies','Payment fees','Bank fees','Professional fees','Travel','Other')
# Card is a credit card; it was the only card method before Debit card.
METHODS=('Card','Debit card','Bank transfer','Cash','Other')
KINDS=('expense','sale','settlement','refund')


def money(x,name,minimum=0):
    if type(x) is not int or not minimum<=x<=1000000000: raise ValueError('Invalid '+name+'.')
    return x


def field(x,key,limit,required=False):
    v=x.get(key,'')
    if not isinstance(v,str) or len(v)>limit or (required and not v.strip()) or '\x00' in v: raise ValueError('Invalid '+key+'.')
    return v.strip()


def entry_details(x, today):
    kind=x.get('kind')
    if kind not in KINDS: raise ValueError('Invalid entry type.')
    day=field(x,'day',10) or today.isoformat()
    if date.fromisoformat(day).isoformat()!=day or day>today.isoformat(): raise ValueError('Choose a valid date up to today.')
    category=field(x,'category',60) or 'Other'
    # The teacher's own words are a category too; the listed names keep one spelling.
    category=next((name for name in CATEGORIES if name.lower()==category.lower()),category)
    if kind!='expense': category={'sale':'Manual revenue','refund':'Manual refund','settlement':'Bank settlement'}[kind]
    student_id=field(x,'student_id',200)
    if student_id and kind not in ('sale','refund'): raise ValueError('Only receipts and refunds can be linked to a student.')
    description=field(x,'description',200) or (category if kind=='expense' else {'sale':'Tuition payment','refund':'Tuition refund','settlement':'Bank settlement'}[kind])
    return kind, day, category, student_id, description


def receipt_type(raw):
    if raw.startswith(b'%PDF-'): return 'application/pdf'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if raw.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    raise ValueError('Receipt must be PDF, PNG or JPEG.')


def receipt_payload(x):
    name=''; mime=''; raw=None
    if x.get('receipt'):
        name=field(x,'receipt_name',120,True)
        name=name.replace('/','_').replace('\\','_').replace('\r','').replace('\n','')
        encoded=x['receipt']
        if not isinstance(encoded,str) or len(encoded)>UPLOAD_MAX_ENCODED: raise ValueError('Receipt max. 3 MB.')
        try: raw=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error): raise ValueError('Invalid receipt.')
        if not raw or len(raw)>UPLOAD_MAX_BYTES: raise ValueError('Receipt max. 3 MB.')
        mime=receipt_type(raw)
    return name, mime, raw


def entry(x,today):
    kind, day, category, student_id, description = entry_details(x, today)
    amount=money(x.get('amount'),'amount',0 if kind=='settlement' else 1)
    vat=x.get('vat')
    if vat is not None:
        vat=money(vat,'VAT')
        if vat>amount or kind=='settlement': raise ValueError('Invalid VAT amount.')
    method=x.get('method','Other')
    if method not in METHODS: raise ValueError('Invalid payment method.')
    reference=field(x,'reference',160,kind=='settlement')
    fees=x.get('fees',0)
    # A card company's fee refund is stored as a negative fee of the same amount.
    if not (kind=='settlement' and type(fees) is int and fees==-amount): fees=money(fees,'fees')
    if kind!='settlement' and fees: raise ValueError('Fees are only for settlement records.')
    recurring=x.get('recurring',False)
    if type(recurring) is not bool or recurring and kind!='expense': raise ValueError('Invalid recurring expense.')
    name, mime, raw = receipt_payload(x)
    return dict(kind=kind,day=day,category=category,description=description,amount=amount,vat=vat,method=method,reference=reference,fees=fees,recurring=int(recurring),receipt_name=name,receipt_type=mime,receipt=raw,student_id=student_id)


def period(month,basis,today):
    if basis not in ('month','quarter','year','all'): raise ValueError('Invalid period.')
    if not isinstance(month,str) or len(month)!=7: raise ValueError('Choose a month.')
    d=date.fromisoformat(month+'-01')
    if d.strftime('%Y-%m')!=month: raise ValueError('Choose a month.')
    if basis=='all': return '0001-01-01','9999-12-31'
    months={'month':1,'quarter':3,'year':12}[basis]
    m=((d.month-1)//months)*months+1
    endm=m+months-1
    return date(d.year,m,1).isoformat(),date(d.year,endm,calendar.monthrange(d.year,endm)[1]).isoformat()


def won(value):
    return int(Decimal(str(value)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
