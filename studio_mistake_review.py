import json
from datetime import timedelta

from flask import jsonify, request

import studio_reader_uploads as reader_uploads
import studio_request_context as context
from studio_diary import diary_entry_key, mistake_candidates
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import body, error


def save_mistakes(c,owner,day,candidates,keys=None,*,source_vocab_id=None):
    existing={r['key']:r for r in studio_read(c,'mistake',owner) if r.get('key')}
    chosen=([r for r in candidates if r['priority']][:2] if not keys else [r for r in candidates if r['key'] in keys])
    saved=0
    for r in chosen:
        if r['key'] in existing:
            if source_vocab_id:
                old = existing[r['key']]
                links = list(dict.fromkeys([*(old.get('source_vocab_ids') or []), source_vocab_id]))[-300:]
                payload = {k:v for k,v in old.items() if k not in ('id','kind','owner','created')}
                payload['source_vocab_ids'] = links
                studio_save(c,'mistake',owner,payload,old['id'])
                old['source_vocab_ids'] = links
            continue
        if len(existing)>=300: break
        payload=dict(r,source_day=day[:10],review_stage=0,next_review=(context.now().date()+timedelta(days=1)).isoformat(),mastered=False)
        if source_vocab_id:
            payload.update(source_kind='vocab',source_vocab_ids=[source_vocab_id])
        ident=studio_save(c,'mistake',owner,payload)
        existing[r['key']]=dict(payload,id=ident);saved+=1
    return saved


def save_important_mistakes(c,owner,day,original,corrected,feedback):
    save_mistakes(c,owner,day,mistake_candidates(original,corrected,feedback))


MISTAKE_REVIEW_INTERVALS=(1,3,7,14,30)


def mistake_review_day(item):
    return item.get('next_review') or item.get('source_day','')


def register_routes(app):
    @app.route('/api/learning/mistakes',methods=['GET','POST'])
    def learning_mistakes():
        owner=reader_uploads.reader_student_id()
        if not owner: return error('Member sign-in required.',403)
        try:
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if request.method=='GET':
                    day=request.args.get('day','')
                    items=studio_read(c,'mistake',owner)
                    if not day and not request.args.get('entry_id'): response=jsonify(items=[dict(r,next_review=mistake_review_day(r)) for r in items],limit=300,today=context.now().date().isoformat())
                    else:
                        entry=diary_entry_key(day,request.args.get('entry_id'))
                        if not entry: raise ValueError('Invalid diary entry.')
                        row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,entry)).fetchone()
                        candidates=mistake_candidates(row['original'],row['corrected'],row['feedback']) if row else []
                        saved={r['key'] for r in items}
                        response=jsonify(candidates=[dict(r,saved=r['key'] in saved) for r in candidates])
                else:
                    x=body();action=x.get('action')
                    if action=='save':
                        day=studio_text(x,'day',10); keys=x.get('keys',[])
                        entry=diary_entry_key(day,x.get('entry_id'))
                        if not entry or not isinstance(keys,list) or len(keys)>8 or any(not isinstance(k,str) or len(k)!=64 for k in keys): raise ValueError('Invalid selection.')
                        row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,entry)).fetchone()
                        if not row: return error('Correction not found.',404)
                        candidates=mistake_candidates(row['original'],row['corrected'],row['feedback'])
                        if any(k not in {r['key'] for r in candidates} for k in keys): return error('Correction changed. Reopen it.',409)
                        count=save_mistakes(c,owner,day,candidates,keys); response=jsonify(saved=count)
                    elif action=='review':
                        ident=studio_text(x,'id',100); remembered=x.get('remembered')
                        if type(remembered) is not bool: raise ValueError('Invalid review.')
                        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner)).fetchone()
                        if not row: return error('Review item not found.',404)
                        item=json.loads(row['payload']); today=context.now().date(); stage=max(0,min(len(MISTAKE_REVIEW_INTERVALS),int(item.get('review_stage',0))))
                        if item.get('mastered') or mistake_review_day(item)>today.isoformat(): return error('아직 복습 날짜가 되지 않았어요.',409)
                        stage=min(stage+1,len(MISTAKE_REVIEW_INTERVALS)) if remembered else 0
                        item.update(review_stage=stage,mastered=stage==len(MISTAKE_REVIEW_INTERVALS),last_review=today.isoformat(),next_review=(today+timedelta(days=MISTAKE_REVIEW_INTERVALS[min(stage,len(MISTAKE_REVIEW_INTERVALS)-1)] if remembered else 1)).isoformat())
                        studio_save(c,'mistake',owner,item,ident);response=jsonify(ok=True)
                    elif action=='delete':
                        ident=studio_text(x,'id',100)
                        c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner));response=jsonify(ok=True)
                    else: raise ValueError('Invalid action.')
                c.commit()
                response.headers['Cache-Control']='private, no-store'
                return response
        except (ValueError,TypeError): return error('복습 항목을 확인해 주세요.',400)
