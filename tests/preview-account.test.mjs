import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const source=readFileSync(new URL('../frontend/js/preview-account.js',import.meta.url),'utf8');
function session(){
 const me={student:{id:'sample',name:'Alex',phone:'010-0000-0000',phone_verified:1,policy_version:'v1'}};
 const state={me,ts:Date.now()/1000,completed:{id:'lesson'},notes:[{id:'a',kind:'note'},{id:'b',kind:'note'}],
  unavailable(){throw Error('unavailable')}};
 const handler=vm.runInNewContext(source+';studioSampleAccount')(state);
 return (url,data)=>{
  const [key,query]=url.split('?');
  return structuredClone(handler(key,new URLSearchParams(query),data,!!data));
 };
}

test('Sample linked accounts use no credentials and unlink only in the current session',()=>{
 const request=session(),accounts='student/social/accounts',unlink='student/social/unlink';
 assert.deepEqual(request(accounts).providers,['google','kakao','naver']);
 assert.throws(()=>request(unlink,{provider:'other'}));
 assert.equal(request(unlink,{provider:'google'}).ok,true);
 assert.deepEqual(request(accounts).providers,['kakao','naver']);
 assert.throws(()=>request(unlink,{provider:'google'}));
 assert.deepEqual(session()(accounts).providers,['google','kakao','naver']);
});

test('Sample edits stay in one session and never store credentials or replace the owner',()=>{
 const request=session();
 const {student}=request('student/profile',{name:'Alex Kim',email:'demo@example.invalid',
  phone:'010-0000-0001',password:'ignored',id:'other'});
 assert.equal(student.id,'sample');
 assert.equal(student.phone_verified,0);
 assert.ok(!Object.hasOwn(student,'password'));
 const fields={purpose:'member',phone:student.phone,consent:true,policy_version:'v1'};
 request('guest-trial/send',fields);
 const verify=code=>request('student/phone-verify',{...fields,code});
 assert.throws(()=>verify('000000'));
 assert.equal(verify('123456').student.phone_verified,1);
 assert.throws(()=>verify('123456'));
 assert.equal(request('student/english-name',{english_first_name:'Mina',english_last_name:'Han'}).student.public_id,'Mina H');
 assert.equal(request('student/nickname',{nickname:' Sunny '}).student.nickname,'Sunny');
 assert.equal(request('student/nickname',{nickname:''}).student.nickname,null);
 request('student/speech-voice',{voice:'device'});
 assert.equal(request('student/speech-voice').voice,'device');
 assert.equal(session()('student/speech-voice').voice,'');
 assert.equal(request('student/withdraw',{confirm:true}),undefined);
 assert.equal(request('admin/login',{}),undefined);
});

test('Sample messages, lesson questions, contact and notices are independent',()=>{
 const request=session();
 const {messages}=request('studio/direct-messages');
 assert.equal(request('studio/notification-center').unread,1);
 request('studio/direct-messages',{action:'read',ids:[messages[0].id]});
 assert.equal(request('studio/notification-center').unread,0);
 request('studio/direct-messages',{action:'react',id:messages[0].id,reaction:'heart'});
 assert.equal(request('studio/direct-messages').messages[0].reaction,'heart');
 request('studio/direct-messages',{action:'send',text:'Thank you.'});
 request('studio/note-conversation',{action:'send',note_id:'a',text:'What is a gerund?'});
 assert.equal(request('studio/note-conversation?note_id=a').messages.length,1);
 assert.equal(request('studio/note-conversation?note_id=b').messages.length,0);
 assert.throws(()=>request('studio/note-conversation?note_id=other'));
 assert.equal(request('studio/direct-messages').messages.at(-1).text,'Thank you.');
 request('studio/contact',{action:'new',title:'Help',text:'A sample ticket'});
 assert.equal(request('studio/contact').items.length,1);
 request('studio/notification-center',{action:'dismiss_all'});
 assert.equal(request('studio/notification-center').items.length,0);
 assert.equal(request('studio/direct-messages').messages.length,2);
 assert.throws(()=>request('student/push-subscription',{endpoint:'not-a-sample'}));
 request('student/push-subscription',{sample:true});
 const prefs=request('student/notification-preferences',{scope:'profile',booking_reminder_push:true,
  review_gift_select_notice_web:false,id:'other'});
 assert.equal(prefs.preferences.booking_reminder_push,true);
 assert.equal(prefs.preferences.sampleDeviceConnected,true);
 assert.equal(prefs.preferences.review_gift_select_notice_web,true);
 assert.equal(prefs.preferences.id,'sample');
});

test('A sample review and drink selection cannot be submitted twice or become public',()=>{
 const request=session();
 const path='studio/lesson-reviews',review={booking:'lesson',rating:5,text:'Our test lesson.'};
 assert.equal(request(path).pending,0);
 assert.equal(request(path,review).options.length,0);
 assert.throws(()=>request(path,review));
 const gift=request('studio/notification-center').items.find(row=>row.target==='gift_selection');
 const choice={notification_id:gift.id,gift_id:gift.gift_id,drink:'icedtea'};
 assert.equal(request('studio/gift-selection',choice).ok,true);
 assert.throws(()=>request('studio/gift-selection',choice));
 assert.equal(request(path).reviews[0].gift_status,'selected');
 assert.equal(request('studio/reviews').items.some(row=>row.text===review.text),false);
});
