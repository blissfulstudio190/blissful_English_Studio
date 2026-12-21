import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const source=readFileSync(new URL('../frontend/js/preview-reader.js',import.meta.url),'utf8');
const create=vm.runInNewContext(source+'\n;studioSampleReader',{atob,TextEncoder,TextDecoder});
function session(){
 const state={ts:100,unavailable(){throw Error('unsupported')}};
 const handle=create(state);
 function request(path,data){
  const [key,search]=path.split('?');
  return structuredClone(handle(key,new URLSearchParams(search),data,!!data));
 }
 const library=payload=>request('reader/library',payload);
 return {state,request,library};
}
test('Each sample library is private to its preview session and only returns metadata in lists',()=>{
 const {state,request,library}=session(),second=session();
 const [text,pdf]=library().items;
 assert.equal(text.name,'A Letter of Joy');
 assert.equal(text.pages,undefined);
 assert.equal(request('reader/library/'+pdf.id+'/outline').items.length,2);
 assert.match(request('reader/library/'+text.id+'/thumbnail').text,/Paul was/);
 library({action:'position',id:pdf.id,page:1,offset:9});
 assert.equal(state.readerOverview({}).latest_document.name,pdf.name);
 assert.equal(state.readerSearch('umbrella')[0].id,pdf.id);
 assert.equal(library({action:'open',id:pdf.id}).position_offset,9);
 library({action:'favorite',id:pdf.id,favorite:true});
 library({action:'rename',id:pdf.id,name:'New name'});
 assert.equal(library().items[0].favorite,true);
 assert.equal(library().items[0].name,'New name');
 library({action:'delete',id:pdf.id});
 assert.throws(()=>library({action:'open',id:pdf.id}));
 assert.equal(second.library({action:'open',id:pdf.id}).position_offset,0);
 assert.equal(request('admin/reader/policy'),undefined);
 assert.equal(request('studio/tts',{text:'never send'}),undefined);
 assert.equal(request('studio/tts').enabled,false);
 assert.equal(request('studio/pronunciation').enabled,true);
 const feedback=request('studio/pronunciation',{reference:'Learning to listen.',audio:'private'});
 assert.equal(feedback.sample,true);
 assert.match(feedback.tips[0],/샘플/);
 assert.ok(!JSON.stringify(feedback).includes('private'));
});
test('TXT input, duplicate detection, folders, tags and independent edited copy',()=>{
 const {library,request}=session();
 const upload={name:'example.txt',data:Buffer.from('기쁨 😊 in the morning.').toString('base64')};
 const {id}=request('student/reader/document',upload);
 assert.equal(request('student/reader/document',upload).id,id);
 assert.throws(()=>request('student/reader/document',{...upload,name:'example.pdf'}));
 library({action:'create_folder',folder:'One'});
 library({action:'organize',id,folder:'One',tags:['joy','joy']});
 library({action:'rename_folder',folder:'One',name:'Two'});
 const edited=library({action:'save_edit',id,text:'After editing',rich:'After editing'});
 assert.notEqual(edited.id,id);
 assert.equal(library({action:'open',id:edited.id}).folder,'Two');
 assert.deepEqual(library({action:'open',id}).tags,['joy']);
 library({action:'delete_folder',folder:'Two'});
 const original=library({action:'open',id});
 assert.equal(original.folder,'');
 assert.equal(original.pages[0].text,'기쁨 😊 in the morning.');
 assert.equal(library({action:'annotate',id,page:1,start:3,end:5}).annotations[0].quote,'😊');
});
test('Bookmarks, highlight, notes and reversible edits stay on the selected sample document',()=>{
 const {library}=session(),[text,pdf]=library().items;
 const act=(action,x={})=>library({action,id:text.id,...x});
 const {bookmarks}=act('bookmark',{page:1,offset:0});
 assert.equal(act('bookmark',{page:1,offset:0}).bookmarks.length,1);
 assert.deepEqual(act('delete_bookmark',{bookmark_id:bookmarks[0].id}).bookmarks,[]);
 const span={page:1,start:0,end:4};
 const mark=act('annotate',span).annotations[0];
 assert.equal(mark.quote,'Paul');
 act('edit_annotation',{annotation_id:mark.id,note:'Remember this'});
 const result=act('annotate_ranges',{ranges:[span],color:'green'});
 assert.equal(result.annotations[0].note,'Remember this');
 assert.equal(result.annotations.length,1);
 const undo=result.changes.map(({before,after})=>({before:after,after:before}));
 assert.equal(act('restore_edit',{group:result.group,changes:undo}).annotations[0].color,'yellow');
 assert.equal(act('restore_edit',{group:result.group,changes:result.changes}).annotations[0].color,'green');
 assert.throws(()=>act('annotate_ranges',{ranges:[{page:1,start:5,end:8},{page:100,start:0,end:5}]}));
 assert.equal(act('open').annotations.length,1);
 const note=act('page_note',{id:pdf.id,page:1,kind:'note',x:0.1,y:0.2,text:'Test'}).page_notes[0];
 assert.equal(act('open',{id:pdf.id}).annotations.length,0);
 assert.equal(act('open').page_notes.length,0);
 assert.equal(act('delete_page_note',{id:pdf.id,note_id:note.id}).page_notes.length,0);
 act('reading_area',{id:pdf.id,scope:'all',page:1,area:{skips:[],bounds:{x:0,y:0,w:1,h:0.5}}});
 assert.equal(act('open',{id:pdf.id}).reading_areas.all.bounds.h,0.5);
});
