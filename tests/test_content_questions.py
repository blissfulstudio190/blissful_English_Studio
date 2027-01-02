import json
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace
from studio_content_questions import (bank_rows, claim_next, clean_bank, finish, generate_next,
                                      generation_coverage, passage_sources, schema, source_key, teacher_change)


SOURCE='Nine judges sit around one big table.'
QUESTION=dict(question='How many judges sit together?',answer='Nine judges sit together.',
              evidence=SOURCE,discussion='Would you like to be a judge?',blank='judges',hint='판사',
              distractors=[],blank_distractors=[],speaking='Explain the meeting.')
def fixture():
    return {level:dict(QUESTION, translation='판사 아홉 명이 큰 탁자에 앉아요.', personal_prompt='언제 회의에 참석했나요?', personal_question='When did you attend a meeting?', alternate_prompts=['회의에서 어떤 질문을 했나요?','회의를 어떻게 준비했나요?'],alternate_questions=['What did you ask at the meeting?','How did you prepare for the meeting?'], writing_hints=['sit around'] if level=='normal' else ['judges'], distractors=['Three judges sit.','Five judges sit.'] if level=='easy' else [],
                        blank_distractors=['teachers','students'] if level=='easy' else [])
            for level in ('easy','normal','hard')}


class ContentQuestionTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:',isolation_level=None)
        self.c.row_factory=sqlite3.Row
        self.c.execute('CREATE TABLE studio_items(id,kind,owner,payload,created)')
        self.post=dict(published=True,slides=[dict(id='a',text=SOURCE),dict(id='b',text='The next meeting begins soon.')])
        self.save()
        schema(self.c)
    def tearDown(self):
        self.c.close()
    def save(self):
        self.c.execute("DELETE FROM studio_items")
        self.c.execute("INSERT INTO studio_items VALUES('post','daily_marketing','public_marketing',?,1)",(json.dumps(self.post),))
    def test_source_mapping_and_validation(self):
        self.assertEqual(passage_sources(dict(content='Nine judges sit. 판사입니다.\nThey wait.')),[('text:0','Nine judges sit. They wait.')])
        self.assertEqual(passage_sources(dict(slides=[dict(id='a',text=SOURCE,activity='read')])),[])
        self.assertEqual(clean_bank(fixture(),SOURCE),fixture())
        for key,val in [('evidence','Other text'),('blank','fire'),('hint','judges'),('distractors',['same','same'])]:
            data=fixture();data['easy'][key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):clean_bank(data,SOURCE)
    def test_alternate_questions_must_be_distinct_and_aligned(self):
        for key, bad in [('alternate_prompts',['회의에 참석했나요?']),('alternate_questions',['When did you attend a meeting?','How did you prepare?']),('alternate_questions',['Not a question','How did you prepare?'])]:
            data=fixture();data['normal'][key]=bad
            with self.subTest(key=key),self.assertRaises(ValueError):clean_bank(data,SOURCE)

    def test_versioned_cache_and_concurrent_lease(self):
        first,_=claim_next(self.c,1)
        second,_=claim_next(self.c,1)
        self.assertEqual((first[1],second[1]),('a','b'))
        self.assertIsNone(claim_next(self.c,1)[0])
        finish(self.c,first,clean_bank(fixture(),SOURCE),2)
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['state'],'ready')
        self.post['slides'][0]['text']='Ten judges wait.';self.save()
        self.assertIsNone(bank_rows(self.c,'post',self.post)[0]['levels'])
        new,_=claim_next(self.c,3)
        self.assertNotEqual(new[3],first[3])
        self.assertEqual(self.c.execute('SELECT count(*) FROM studio_content_questions').fetchone()[0],3)
    def test_teacher_edit_delete_and_late_result(self):
        job,_=claim_next(self.c,1)
        finish(self.c,job,fixture(),2)
        row=bank_rows(self.c,'post',self.post)[0]
        common=dict(cut_id='a',source=SOURCE,revision=row['revision'],level='normal')
        teacher_change(self.c,'post',self.post,dict(common,action='delete'))
        self.assertIsNone(bank_rows(self.c,'post',self.post)[0]['levels']['normal'])
        with self.assertRaises(ValueError):teacher_change(self.c,'post',self.post,dict(common,action='regenerate'))
        row=bank_rows(self.c,'post',self.post)[0];common['revision']=row['revision']
        teacher_change(self.c,'post',self.post,dict(common,action='regenerate'))
        claimed,_=claim_next(self.c,3)
        self.assertEqual(claimed[1],'a')
        common['revision']=bank_rows(self.c,'post',self.post)[0]['revision']
        changed=dict(fixture()['normal'],discussion='What is your view of fair trials?')
        teacher_change(self.c,'post',self.post,dict(common,action='edit',value=changed))
        finish(self.c,claimed,fixture(),4)
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['levels']['normal'],changed)
    def test_whole_post_regeneration_is_atomic_and_preserves_existing_bank(self):
        job,_=claim_next(self.c,1)
        finish(self.c,job,fixture(),2)
        def snapshot():
            return [{k:r[k] for k in ('id','revision','source')} for r in bank_rows(self.c,'post',self.post)]
        stale=snapshot()
        stale[1]['revision']=999
        with self.assertRaises(ValueError):
            teacher_change(self.c,'post',self.post,dict(action='regenerate_post',passages=stale))
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['state'],'ready')
        request=dict(action='regenerate_post',passages=snapshot())
        teacher_change(self.c,'post',self.post,request)
        rows=bank_rows(self.c,'post',self.post)
        self.assertEqual([r['state'] for r in rows],['pending','pending'])
        self.assertEqual(rows[0]['levels'],fixture())
        with self.assertRaises(ValueError):
            teacher_change(self.c,'post',self.post,request)
        running,_=claim_next(self.c,3)
        before=bank_rows(self.c,'post',self.post)
        teacher_change(self.c,'post',self.post,dict(action='regenerate_post',passages=snapshot()))
        self.assertEqual(bank_rows(self.c,'post',self.post),before)
        finish(self.c,running,fixture(),4)
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['state'],'ready')
        self.post['published']=False
        with self.assertRaises(ValueError):
            teacher_change(self.c,'post',self.post,dict(action='regenerate_post',passages=snapshot()))

    def test_coverage_counts_only_current_public_sources(self):
        job,_=claim_next(self.c,1)
        finish(self.c,job,fixture(),2)
        for ident,payload in (
            ('pdf',dict(published=True,pdf_study=dict(cuts=[
                dict(id='pdf1',text='A quiet morning began with tea.'),
                dict(id='pdf2',text='Read this.',activity='read'),
                dict(id='pdf3',text=''),
                dict(text='Missing identifier.')]))),
            ('text',dict(published=True,content='They read a book.')),
            ('empty',dict(published=True,content='한글만 있습니다.')),
            ('private',dict(published=False,content='Private passage.')),
        ):
            self.c.execute("INSERT INTO studio_items VALUES(?,'daily_marketing','public_marketing',?,1)",
                           (ident,json.dumps(payload)))
        counts=generation_coverage(self.c)
        self.assertEqual(counts,dict(public_posts=4,eligible_posts=3,eligible_passages=4,
            ready=1,pending=3,running=0,failed=0,excluded_no_source=2,
            excluded_read_only=1,excluded_other=1))
        self.post['slides'][0]['text']='Changed passage.'
        self.c.execute("UPDATE studio_items SET payload=? WHERE id='post'",(json.dumps(self.post),))
        self.assertEqual(generation_coverage(self.c)['ready'],0)
        self.assertEqual(generation_coverage(self.c)['pending'],4)

    def test_private_and_provider_budget(self):
        self.post['published']=False;self.save()
        self.assertIsNone(claim_next(self.c,1)[0])
        self.post['published']=True;self.save()
        @contextmanager
        def db():yield self.c
        context=SimpleNamespace(db=db,now=lambda:datetime(2027,1,2))
        calls=[]
        transport=SimpleNamespace(INPUT_NANO=4000,OUTPUT_NANO=20000,
            request_payload=lambda instructions,content,note:dict(content=content),
            send=lambda payload,day:calls.append(payload) or {'notes':[fixture()]},
            answered_notes=lambda response:response['notes'],report=lambda *a:None)
        self.assertIsNone(generate_next(context,SimpleNamespace(allowed=lambda *a:False),transport))
        self.assertEqual(calls,[])
        self.assertTrue(generate_next(context,SimpleNamespace(allowed=lambda *a:True),transport))
        self.assertEqual(json.loads(calls[0]['content'][0]['text']),{'passage':SOURCE})
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['state'],'ready')
    def test_failed_generation_retries_without_fake_bank(self):
        job,_=claim_next(self.c,1);finish(self.c,job,None,2)
        self.assertIsNone(bank_rows(self.c,'post',self.post)[0]['levels'])
        self.assertNotEqual(claim_next(self.c,3)[0][1],'a')
        for now in (603,1206):
            again,_=claim_next(self.c,now);self.assertEqual(again[1],'a');finish(self.c,again,None,now+1)
        self.assertEqual(bank_rows(self.c,'post',self.post)[0]['state'],'failed')
