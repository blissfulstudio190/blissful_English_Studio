"""A shared journal stands among the stories for a day; a private one never does."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch


class JournalStories(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ,{'BOOKING_DB':str(Path(folder)/'stories.sqlite3'),'PUBLIC_DEPLOYMENT':'0','STAGING_MODE':'0',
            'REVIEW_MODE':'0','RENDER':'false','ADMIN_KEY':'local-only-password','SESSION_SECRET':'local-only-session-secret-123456'},clear=True))
        import app as studio
        self.studio=studio
        self.enterContext(patch.object(studio.settings,'DB',os.environ['BOOKING_DB']))
        studio.init_schema(os.environ['BOOKING_DB']);studio.init_workspace(os.environ['BOOKING_DB'])
        with studio.db() as c:
            for i in ('a','b'):
                c.execute('INSERT INTO students(id,name,english_first_name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?,?)',
                          (i,'Member',i.upper()*3,i+'@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
        self.a,self.b=self.client('a'),self.client('b')
        self.day=studio.now().date().isoformat()
        self.key=self.day+'~'+'a'*32

    def client(self,ident):
        client=self.studio.app.test_client()
        with client.session_transaction() as session:
            session.update(student_id=ident,student_version=0,review_scope=False)
        return client

    def diary(self,action,**data):
        r=self.a.post('/api/student/diary',json=dict(action=action,day=self.day,entry_id=self.key,**data),headers={'X-Booking-Request':'1'})
        self.assertEqual(r.status_code,200,r.json);return r.json

    def share(self,visibility):
        design=dict(layout='wildflower',font='serif',ratio='post',photo='fit')
        self.diary('design',design=design)
        updated=self.a.get('/api/student/diary').json['items'][0]['updated']
        self.diary('publish',visibility=visibility,updated=updated,share_consent=True,manual_review=True,rich_presentation=False,
                   card_design=None if visibility=='private' else design)

    def stories(self,client,action='list',**data):
        r=client.post('/api/stories',json=dict(action=action,**data),headers={'X-Booking-Request':'1'})
        self.assertEqual(r.status_code,200,r.json)
        return [s for g in r.json['groups'] for s in g['stories']]

    def test_a_shared_journal_is_a_story_once_and_follows_its_entry(self):
        self.diary('save',original='A quiet walk by the river.',title='Walk')
        self.assertEqual(self.stories(self.a),[])
        self.share('private')
        self.assertEqual(self.stories(self.a),[])
        self.share('member_only')
        story,=self.stories(self.b)
        self.assertEqual((story['kind'],story['payload']['text'],story['payload']['layout'],story['payload']['title']),
                         ('journal','A quiet walk by the river.','wildflower','Walk'))
        # Saving again neither repeats it nor restarts the day.
        self.share('member_only')
        self.assertEqual([s['created'] for s in self.stories(self.b)],[story['created']])
        # Private again: gone at once. Shared again: back for the rest of its day.
        self.share('private')
        self.assertEqual(self.stories(self.b),[])
        self.share('public')
        self.assertEqual(len(self.stories(self.b)),1)
        # Removed by its writer: the journal stays, and the story doesn't return.
        self.assertEqual(self.stories(self.a,'delete',id=story['id']),[])
        self.share('public')
        self.assertEqual(self.stories(self.b),[])
        item=self.a.get('/api/student/diary').json['items'][0]
        self.assertEqual((item['likes'],item['comments'],item['post_key']),(0,0,story['payload']['post']))

    def test_the_song_chosen_for_a_journal_reaches_its_story(self):
        clip=dict(track='morning',start=2,length=5)
        self.diary('save',original='A quiet walk.',title='Walk')
        design=dict(layout='wildflower',font='serif',ratio='post',photo='fit')
        def share(song):
            self.diary('design',design=dict(design,**song))
            updated=self.a.get('/api/student/diary').json['items'][0]['updated']
            self.diary('publish',visibility='member_only',updated=updated,share_consent=True,manual_review=True,rich_presentation=False,card_design=design)
            return self.stories(self.b)[0]['payload']
        # Choosing it is agreeing to share it (owner request, December 31, 2026). No song, no music.
        self.assertNotIn('music',share({}))
        self.assertEqual(share(clip)['music'],clip)
        # Another song, or none, chosen after sharing is what the story plays next.
        self.diary('design',design=dict(design,**dict(clip,track='winter')))
        self.assertEqual(self.stories(self.b)[0]['payload']['music'],dict(clip,track='winter'))
        self.diary('design',design=design)
        self.assertNotIn('music',self.stories(self.b)[0]['payload'])

    def test_a_journal_story_ends_after_a_day_and_the_journal_stays(self):
        self.diary('save',original='A quiet walk.',title='Walk')
        self.share('public')
        story,=self.stories(self.b)
        self.assertEqual(round(story['expires']-story['created']),86400)
        with self.studio.db() as c:c.execute('UPDATE stories SET expires=?',(time.time()-1,))
        self.assertEqual(self.stories(self.b),[])
        # Saving the entry again never brings the story back.
        self.share('public')
        self.assertEqual(self.stories(self.b),[])
        self.assertEqual(self.a.get('/api/student/diary').json['items'][0]['visibility'],'public')

    def test_a_private_account_shares_its_journal_story_with_followers(self):
        ask=lambda client,**data:client.post('/api/friends',json=data,headers={'X-Booking-Request':'1'}).json
        ask(self.a,action='account',private=True)
        code=ask(self.a,action='list')['code'];mine=ask(self.b,action='list')['code']
        self.diary('save',original='A quiet walk.',title='Walk')
        self.share('member_only')
        self.assertEqual(self.stories(self.b),[])
        self.assertEqual(ask(self.b,action='request',code=code)['state'],'requested')
        ask(self.a,action='accept',code=mine)
        self.assertEqual(len(self.stories(self.b)),1)

    def test_hearts_are_counted_for_shared_entries_only(self):
        self.diary('save',original='Hello.',title='Hi')
        self.assertNotIn('likes',self.a.get('/api/student/diary').json['items'][0])
        self.share('public')
        key=self.a.get('/api/student/diary').json['items'][0]['post_key']
        self.assertEqual(self.b.post('/api/diary/community/like',json=dict(post=key,liked=True),headers={'X-Booking-Request':'1'}).status_code,200)
        self.assertEqual(self.a.get('/api/student/diary').json['items'][0]['likes'],1)


    def test_the_likes_of_a_post_name_who_left_them(self):
        self.diary('save',original='Hello.',title='Hi')
        self.share('member_only')
        key=self.a.get('/api/student/diary').json['items'][0]['post_key']
        guest,teacher=self.studio.app.test_client(),self.studio.app.test_client()
        with teacher.session_transaction() as session:session.update(teacher=True,review_scope=False)
        def send(client,url,status=200,**data):
            r=client.post(url,json=data,headers={'X-Booking-Request':'1'})
            self.assertEqual(r.status_code,status,r.json);return r.json
        ask=lambda client,status=200,post=key:send(client,'/api/friends',status,action='likers',post=post)
        reader_code=send(self.b,'/api/friends',action='list')['code']
        self.assertEqual(ask(self.a)['people'],[])
        for client in (self.b,teacher):
            send(client,'/api/diary/community/like',post=key,liked=True)
        # The latest first. Everyone who may read the post sees the names; a visitor never does.
        studio,reader=ask(self.a)['people']
        self.assertEqual(set(studio),{'name'})
        self.assertEqual((reader['code'],reader['state']),(reader_code,'none'))
        self.assertTrue(ask(self.b)['people'][1]['mine'])
        self.assertEqual([p.get('mine') for p in ask(teacher)['people']],[True,None])
        ask(guest,403)
        ask(self.a,400,'x')
        ask(self.a,404,'0'*64)
        # A block hides the member. A private entry answers nobody.
        send(self.a,'/api/friends',action='block',code=reader_code)
        self.assertEqual(ask(self.a)['people'],[studio])
        self.share('private')
        for client in (self.a,self.b,teacher):
            ask(client,404)


if __name__=='__main__':
    unittest.main()
