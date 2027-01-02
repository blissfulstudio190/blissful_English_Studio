"""Versioned Claude question banks for teacher-published content only.

The existing caption worker owns scheduling, credentials, transport and cost.
The public-content store and provider-neutral rules keep independent responsibilities.
"""
import json
import logging
import time

from studio_content_question_rules import INSTRUCTIONS, NOTE, clean_bank, passage_sources, source_key
from studio_content_question_store import (
    RETRY_SECONDS, bank_rows, claim_next, finish, generation_coverage, get_post,
    schema, teacher_change,
)

_LOG = logging.getLogger(__name__)
_last_coverage = None


def log_coverage(c, reason, force=False):
    """Aggregate operational evidence, at most once per retry interval plus terminal state."""
    global _last_coverage
    stamp = time.monotonic()
    if not force and _last_coverage is not None and stamp - _last_coverage < RETRY_SECONDS:
        return
    counts = generation_coverage(c)
    _last_coverage = stamp
    _LOG.warning('Content question coverage %s', json.dumps(dict(reason=reason, **counts), sort_keys=True))


def generate_next(context, paid, transport):
    """Called by the existing Claude worker, after captions and PDF passages."""
    day=context.now().date().isoformat()
    with context.db() as c:
        if not paid.allowed(c,'claude',day,8000*transport.INPUT_NANO+6000*transport.OUTPUT_NANO):
            log_coverage(c, 'budget_limited')
            return None
        job,waiting=claim_next(c,time.time())
        if not job:
            log_coverage(c, 'waiting' if waiting else 'queue_idle', force=not waiting)
    if not job:
        return None if waiting else False
    try:
        payload=transport.request_payload(INSTRUCTIONS,[{'type':'text','text':json.dumps({'passage':job[2]},ensure_ascii=False)}],NOTE)
        payload['max_tokens']=6000
        notes=transport.answered_notes(transport.send(payload,day))
        if len(notes)!=1:
            raise ValueError('Invalid note count')
        data=clean_bank(notes[0],job[2])
        continue_other=True
    except (OSError,ValueError,LookupError,TypeError,AttributeError) as exc:
        continue_other=transport.report(exc,day)
        data=None
    with context.db() as c:
        finish(c,job,data,time.time())
        log_coverage(c, 'processing')
    return True if data is not None or continue_other else None


def register_routes(app, transport):
    from flask import request
    import studio_request_context as context
    from studio_http import private_json

    @app.get('/api/learning/content-questions')
    def learning_questions():
        ident=request.args.get('post_id','')
        if not ident or len(ident)>100:
            return context.error('콘텐츠를 확인해 주세요.',400)
        with context.db() as c:
            if not context.learning_member_id(c):
                return context.error('회원 로그인 후 이용해 주세요.',403)
            post=get_post(c,ident)
            if not post or post.get('published') is not True:
                return context.error('공개 콘텐츠를 찾을 수 없어요.',404)
            return private_json(items=bank_rows(c,ident,post))

    @app.route('/api/admin/content-questions',methods=['GET','POST'])
    @context.teacher_required('Admin access required.')
    def admin_questions():
        if context.in_review_scope():
            return context.error('Unavailable in review mode.',403)
        try:
            body=context.body() if request.method=='POST' else {}
            ident=body.get('post_id',request.args.get('post_id',''))
            if not isinstance(ident,str) or not ident or len(ident)>100:
                raise ValueError('콘텐츠를 확인해 주세요.')
            with context.db() as c:
                schema(c)
                if request.method=='POST':
                    c.execute('BEGIN IMMEDIATE')
                post=get_post(c,ident)
                if not post:
                    return context.error('콘텐츠를 찾을 수 없어요.',404)
                if request.method=='POST':
                    if body.get('action') in ('regenerate','regenerate_post') and (not transport.enabled() or not context.is_live_member_environment()):
                        return context.error('Claude 문제 생성을 사용할 수 없어요.',503)
                    teacher_change(c,ident,post,body)
                    c.commit()
                rows=bank_rows(c,ident,post)
            if body.get('action') in ('regenerate','regenerate_post') and transport.enabled():
                transport.wake()
            return private_json(items=rows,enabled=transport.enabled())
        except (ValueError,TypeError,KeyError) as exc:
            return context.error(str(exc),400)
