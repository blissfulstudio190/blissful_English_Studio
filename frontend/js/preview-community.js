// Synthetic teacher preview only. Every collection belongs to this iframe's lifetime.
function studioSampleCommunity(state){
 const {entries,topic,today,me,ts,unavailable}=state;
 const name=()=>me.student.nickname||me.student.public_id||me.student.name;
 const copy=value=>JSON.parse(JSON.stringify(value));
 const key=row=>row.entry_id||row.day;
 const stamp=()=>Date.now()/1000;
 const recordings=new Map(),threads=new Map();
 let sequence=1;
 const favbread=state.favbread=[{
  post_key:'a'.repeat(64),day:today,visibility:'member_only',display_name:'Mina',
  topic_title:'A little joy on the bus',corrected:'A stranger made room for me on a crowded bus. That small kindness stayed with me all day.',likes:2,liked:false,comments:1
 }];
 const notes=new Map([[favbread[0].post_key,[{id:sequence++,display_name:'June',text:'What a thoughtful gesture!',liked:false,likes:1}]]]);
 // Explicit consent and version checks still apply even though no post leaves this frame.
 function unpublish(row){
  const index=favbread.findIndex(p=>p.edit_entry_id===key(row));
  if(index>=0)notes.delete(favbread.splice(index,1)[0].post_key);
  row.visibility='private';delete row.share_music;
 }
 // Choosing a song is agreeing to share it with the journal.
 function chosen({design:d}){return d?.track?{track:d.track,...(d.length?{start:d.start,length:d.length}:{})}:null}
 function publish(row,d){
  const shared=d.visibility!=='private';
  if(!['private','member_only','public'].includes(d.visibility)||!row.original.trim()||
    (d.updated!==undefined&&d.updated!==row.updated)||
    (shared&&(d.share_consent!==true||row.updated!==d.updated))||
    (d.visibility==='public'&&d.search_policy!=='public-search-v1'))return unavailable();
  if(shared){
   const post=favbread.find(p=>p.edit_entry_id===key(row))||{post_key:(sequence++).toString(16).padStart(64,'0')};
   if(!post.edit_entry_id)favbread.unshift(post);
   Object.assign(post,{day:row.day,visibility:d.visibility,display_name:name(),
    topic_title:row.topic_title,
    corrected:d.manual_review?row.original:row.corrected||row.original,journal_rich:d.rich_presentation?row.rich:null,
    image_url:row.image_url,image_position:row.image_position,edit_entry_id:key(row),can_delete:true,
    card_design:d.card_design,music:chosen(row)});
   row.visibility=d.visibility;row.share_music=!!chosen(row);
  }else unpublish(row);
  row.completed=true;
  return {ok:true,visibility:row.visibility};
 }
 state.sampleCorrection=original=>{
  const examples=[
   [/\bI goed\b/g,'I went','go의 과거형은 went예요.'],
   [/\bI am agree\b/g,'I agree','agree는 동사라서 am을 붙이지 않아요.'],
   [/\bi\b/g,'I','나를 뜻하는 I는 대문자로 써요.']
  ];
  const feedback=[];
  let text=original;
  for(const [pattern,after,note] of examples){
   const before=text.match(pattern)?.[0];
   if(before){text=text.replace(pattern,after);feedback.push('[필수 교정] '+before+' → '+after+'\n[샘플] '+note)}
  }
  const note=feedback.join('\n\n')||'[샘플] 오늘의 감정을 느꼈던 순간을 한 문장 더 적어 보세요.';
  return {corrected:text,feedback:note};
 };
 function journal(d,write){
  if(!write)return {items:entries,today,ai_enabled:true};
  const day=d.day||today,id=d.entry_id||day,old=entries.find(r=>key(r)===id);
  if(d.action==='preview')return {display_name:name()};
  if(d.action==='save'){
   if(typeof d.original!=='string'||!d.original.trim()||d.original.length>2000)return unavailable();
   const row=old||{day,entry_id:id,visibility:'private',completed:false,recording_count:0};
   const free=!!d.free_topic,title=d.title||'';
   if(d.original!==row.original){row.corrected='';row.feedback=''}
   Object.assign(row,{original:d.original,updated:new Date().toISOString(),free_topic:free,custom_title:title,
    topic_title:title||(free?'Free writing':day===today?topic().topic:''),rich:d.rich||null});
   if(d.design)row.design=d.design;
   if(d.image!==undefined){
    if(d.image){row.image_url='data:image/jpeg;base64,'+d.image;row.image_position=d.image_position??-1}
    else{delete row.image_url;delete row.image_position}
   }
   // A shared journal keeps its audience, and its readers keep the saved version until 게시하기.
   if(old)entries.splice(entries.indexOf(old),1);
   entries.unshift(row);
   return {ok:true,item:row};
  }
  if(!old)return unavailable();
  switch(d.action){
   case 'delete':unpublish(old);entries.splice(entries.indexOf(old),1);recordings.delete(id);return {ok:true};
   case 'design':
    if(!d.design)return unavailable();
    old.design=d.design;return {ok:true,design:old.design};
   case 'publish':return publish(old,d);
   case 'correct':{
    if(!d.consent||!old.original.trim()||d.updated!==old.updated)return unavailable();
    const result=state.sampleCorrection(old.original);Object.assign(old,result);return result;
   }
   default:return unavailable();
  }
 }
 function recording(q,d,write){
  const id=d.entry_id||q.get('entry_id')||d.day||q.get('day'),row=entries.find(r=>key(r)===id);
  const items=recordings.get(id)||[];
  if(write){
   if(!row)return unavailable();
   if(d.action==='save'&&d.consent&&d.audio){
    items.unshift({id:sequence++,reference:d.reference,created:new Date().toISOString(),audio_url:'data:audio/wav;base64,'+d.audio});
   }else if(d.action==='delete'){
    const index=items.findIndex(i=>i.id===d.id);
    if(index<0)return unavailable();
    items.splice(index,1);
   }else return unavailable();
   recordings.set(id,items);row.recording_count=items.length;
  }
  return {items};
 }
 function react(item,field,liked){
  const next=!!liked;
  item[field]=Math.max(0,(item[field]||0)+Number(next)-Number(!!item.liked));
  item.liked=next;
 }
 function community(route,q,d,write){
  if(route==='diary/community'&&!write){
   const day=q.get('day'),only=q.get('post'),rows=favbread.filter(item=>(!day||item.day===day)&&(!only||item.post_key===only));
   const page=Math.max(1,Number(q.get('page'))||1),pages=Math.max(1,Math.ceil(rows.length/10));
   return {items:rows.slice(10*(page-1),10*page),topic:!day||day===today?{day:today,topic:topic().topic}:null,
    page,pages,total:rows.length,has_more:page<pages};
  }
  const post=favbread.find(row=>row.post_key===(d.post||q.get('post')));
  if(!post)return unavailable();
  if(route==='diary/community/delete'&&write&&post.can_delete){
   unpublish(entries.find(row=>key(row)===post.edit_entry_id));return {ok:true};
  }
  if(route==='diary/community/like'&&write){react(post,'likes',d.liked);return {liked:post.liked,likes:post.likes}}
  if(route==='diary/community/report'&&write)return {ok:true};
  if(route!=='diary/community/comments')return unavailable();
  const comments=notes.get(post.post_key)||[];
  if(write){
   const target=comments.find(item=>item.id===d.id);
   if(d.action==='add'&&d.text?.trim()&&d.text.length<=1000){
    comments.unshift({id:String(sequence++),text:d.text.trim(),display_name:name(),created:stamp(),parent:d.parent||null,can_delete:true,likes:0,liked:false});
   }else if(d.action==='like'&&target)react(target,'likes',d.liked);
   else if(d.action==='delete'&&target?.can_delete)comments.splice(comments.indexOf(target),1);
   else return unavailable();
   notes.set(post.post_key,comments);post.comments=comments.length;
  }
  return {comments};
 }
 function posts(rows,action,d,write){
  if(!write&&!action)return {posts:rows};
  if(!write)return unavailable();
  const post=rows.find(p=>p.id===d.post_id);
  if(action==='thanks'&&post&&(!d.thanked||post.scrapped)){
   post.thanks_count=Math.max(0,(post.thanks_count||0)+Number(!!d.thanked)-Number(!!post.thanked));
   post.thanked=!!d.thanked;return {thanked:post.thanked,thanks_count:post.thanks_count};
  }
  if(action==='comment/add'&&post&&d.content?.trim()&&d.content.length<=1000){
   post.comments??=[];
   if(d.parent_id&&!post.comments.some(item=>item.id===d.parent_id&&!item.parent_id))return unavailable();
   const comment={id:'sample-comment-'+sequence++,mine:true,public_id:name(),content:d.content.trim(),created:stamp(),
    parent_id:d.parent_id||null,liked:false,like_count:0};
   post.comments.push(comment);return {ok:true,id:comment.id};
  }
  const parent=rows.find(p=>p.comments?.some(c=>c.id===d.id));
  const target=parent?.comments.find(c=>c.id===d.id);
  if(action==='comment/like'&&target){react(target,'like_count',d.liked);return {liked:target.liked,like_count:target.like_count}}
  if(action==='comment/delete'&&target?.mine){
   parent.comments=parent.comments.filter(c=>c.id!==target.id&&c.parent_id!==target.id);return {ok:true};
  }
  return unavailable();
 }
 const mine=state.gardenPreferences={watered:false,drops:0,wilt:0,audience:'public'};
 const own='0101010101010101';
 let discoverable=false,closed=false;
 const people=[
  {name:'Mina',code:'0202020202020202',state:'following',follower:'following',unread:1},
  {name:'June',code:'0303030303030303',state:'none',follower:'requested'},
  {name:'Alex',code:'0404040404040404',state:'none',follower:'none'}
 ];
 const talks=new Map(),encouraged=new Map();
 const remarks=code=>talks.get(code)||[];
 const garden=(item,code)=>({name:item===mine?name():item.name,watering_nickname:item===mine?null:item.name,seed:code,phase:5,wilt:0,mine:item===mine,
  journal:item!==mine&&favbread.find(row=>!row.can_delete)&&code===people[0].code?{post:favbread.find(row=>!row.can_delete).post_key,day:today}:null,
  comments:remarks(code).length,encouragements:(encouraged.get(code)||[]).length,can_water:true,watered:!!item.watered,drops:item.drops||0,
  growing_place:0,pots:[{place:1,slot:12,glaze:1},{place:2,slot:7,glaze:3}]});
 threads.set(people[0].code,[{id:sequence++,text:'How was your day?',mine:false,created:ts-600}]);
 const person=p=>({code:p.code,name:p.name,state:p.state,follower:p.follower,visit:p.state!=='blocked',message:p.state!=='blocked',unread:p.unread||0,
  ...(threads.get(p.code)?.length?{last:{text:threads.get(p.code).at(-1).text,mine:threads.get(p.code).at(-1).mine,created:threads.get(p.code).at(-1).created}}:{})});
 function friends(d){
  const {code,action}=d;
  switch(action){
   case 'list':return {...mine,code:own,discoverable,private:closed,people:people.filter(p=>p.state!=='none'||p.follower!=='none'||threads.get(p.code)?.length).map(person)};
   case 'count':return {count:people.reduce((n,p)=>n+(p.follower==='requested')+(p.unread||0),0)};
   case 'feed':return {more:false,after:'',items:people.filter(p=>p.state!=='blocked').map(p=>({code:p.code,state:p.state,...garden(p,p.code)}))};
   case 'search':{
    const query=d.query.trim().toLowerCase();
    return {people:people.filter(p=>p.state!=='blocked'&&p.name.toLowerCase().includes(query)).map(person)};
   }
   case 'author':return d.post===favbread.find(item=>!item.can_delete)?.post_key?person(people[0]):unavailable();
   case 'scope':
    if(!['private','members','public','friends'].includes(d.audience)||closed&&['members','public'].includes(d.audience))return unavailable();
    mine.audience=d.audience;return {audience:mine.audience};
   case 'account':
    closed=!!d.private;
    if(closed){if(mine.audience!=='private')mine.audience='friends'}else for(const p of people)if(p.follower==='requested')p.follower='following';
    return {private:closed,audience:mine.audience};
   case 'discoverability':discoverable=!!d.enabled;return {discoverable};
  }
  const p=people.find(item=>item.code===code);
  if(action==='plant_history')return {drops:0,waterers:{people:[],more:false},encouragements:{items:[],count:0,more:false}};
  if(action==='waterers')return {people:mine.watered?[{name:name(),mine:true,times:1,day:today}]:[]};
  if(action==='likers'){
   const post=favbread.find(item=>item.post_key===d.post);if(!post)return unavailable();
   return {people:[...(post.liked?[{name:name(),mine:true}]:[]),...people.slice(1).filter(q=>q.state!=='blocked').slice(0,post.likes-Number(!!post.liked)).map(person)]};
  }
  if(action==='tag')return {people:people.filter(q=>q.state!=='blocked'&&q.name.toLowerCase().startsWith((d.query||'').toLowerCase())).map(q=>({name:q.name,code:q.code}))};
  if(action==='visit'||action==='water'){
   const item=code===own?mine:p;
   if(!item||item.state==='blocked')return unavailable();
   const added=action==='water'&&!item.watered,confirmed=action==='water'&&'encouragement' in d;
   let items=encouraged.get(code)||[];
   if(confirmed){
    if(item===mine||typeof d.encouragement!=='string'||d.encouragement.trim().length>500)return unavailable();
    const text=d.encouragement.trim(),previous=items.find(x=>x.mine);
    if(text&&previous&&previous.text!==text)return unavailable();
    if(text&&!previous){items=[{id:'encourage-'+sequence++,name:name(),text,created:stamp(),mine:true,can_delete:true},...items];encouraged.set(code,items)}
   }
   if(added){item.watered=true;item.drops=(item.drops||0)+1}
   return {...garden(item,code),...(added?{water_added:true,water_message:['Water brings life.','물은 생명을 불어넣어요.']}: {}),...(confirmed?{encouragement_page:{items:items.slice(0,5),more:items.length>5,count:items.length}}:{})};
  }
  if(['encourage','encouragements'].includes(action)){
   if(code!==own&&(!p||p.state==='blocked'))return unavailable();
   let items=encouraged.get(code)||[];
   if(action==='encourage'){
    if(!p?.watered||!d.text?.trim()||d.text.length>500||items.some(item=>item.mine))return unavailable();
    items=[{id:'encourage-'+sequence++,name:name(),text:d.text.trim(),created:stamp(),mine:true,can_delete:true},...items];
    encouraged.set(code,items)
   }
   const at=d.offset||0;return {items:items.slice(at,at+5),more:items.length>at+5,count:items.length}
  }
  if(['comments','comment','uncomment'].includes(action)){
   if(code!==own&&(!p||p.state==='blocked'))return unavailable();
   if(action==='comment'){
    if(!d.text?.trim()||d.text.length>500)return unavailable();
    talks.set(code,[...remarks(code),{id:String(sequence++),name:name(),text:d.text.trim(),created:stamp(),parent:d.parent||null,mine:true,owner:code===own,can_delete:true,
     tags:people.filter(q=>d.tags?.includes(q.code)).map(q=>({name:q.name,code:q.code}))}])
   }
   if(action==='uncomment'){talks.set(code,remarks(code).filter(item=>item.id!==d.id));encouraged.set(code,(encouraged.get(code)||[]).filter(item=>item.id!==d.id))}
   return {comments:remarks(code),can_comment:true};
  }
  if(!p)return unavailable();
  if(['chat','send','react'].includes(action)){
   if(p.state==='blocked')return unavailable();
   const items=threads.get(code)||[];
   if(action==='react'){
    const item=items.find(row=>row.id===d.id&&!row.mine);
    if(!item)return unavailable();
    item.reaction=d.reaction;return {ok:true};
   }
   if(action==='send'){
    if(!d.text?.trim()||d.text.length>2000)return unavailable();
    items.push({id:sequence++,mine:true,text:d.text.trim(),created:stamp()});threads.set(code,items);
   }
   p.unread=0;
   const rows=items.filter(item=>!d.before||item.id<d.before);
   return {items:rows.slice(-50),more:rows.length>50};
  }
  if(action==='block'){p.state='blocked';p.follower='none';return {ok:true,state:p.state}}
  const theirs={requested:{accept:'following',decline:'none'},following:{remove:'none'}}[p.follower]?.[action];
  if(theirs){p.follower=theirs;return {ok:true,state:p.state}}
  const next={none:{request:'following'},requested:{cancel:'none'},following:{unfollow:'none'},blocked:{unblock:'none'}}[p.state]?.[action];
  if(!next)return unavailable();
  p.state=next;return {ok:true,state:next};
 }
 const tracks=['Quiet Garden','A Letter of Joy','On the Bus','Sunday Morning'].map((title,n)=>
  ({track:'apple:'+(91001+n),title,artist:'Blissful Studio · 샘플'}));
 function music(q){
  const query=(q.get('q')||'').trim().toLowerCase(),ids=q.get('ids')?.split(',');
  const items=tracks.filter(s=>ids?ids.includes(s.track.slice(6)):(s.artist+' '+s.title).toLowerCase().includes(query));
  return {items,dates:{kr:today,billboard:today},ranked:false};
 }
 function handle(route,q,d,write){
  if(route==='friends')return friends(d);
  if(route==='student/diary')return journal(d,write);
  if(route==='student/diary/topic'&&!write)return {topic:(q.get('day')||today)===today?topic():null};
  if(route==='student/diary/recordings')return recording(q,d,write);
  if(route==='diary/music'&&!write)return music(q);
  if(route==='diary/community'||route.startsWith('diary/community/'))return community(route,q,d,write);
  const [board,...rest]=route.split('/');
  if(board==='daily-beatitudes'||board==='board')return posts(board==='board'?state.board:state.daily,rest.join('/'),d,write);
 }
 return (route,q,data,write)=>{
  if(!/^(friends|student\/diary|diary|daily-beatitudes|board)(\/|$)/.test(route))return;
  const result=handle(route,q,data?copy(data):{},write);
  return result===undefined?undefined:copy(result);
 };
}

// A quiet, generated arpeggio replaces all external sources in the opaque sample.
// Reuse the PCM loop for long clip seeks. Blob URLs expire with the iframe.
const studioSampleSong=(()=>{
 const tracks=new Map();
 return (seconds=8)=>{
  const rate=8000,size=rate*Math.ceil(seconds);
  if(tracks.has(size))return tracks.get(size);
  const wave=new Uint8Array(44+rate*4),view=new DataView(wave.buffer);
  const tag=(index,s)=>{for(let i=0;i<s.length;i++)wave[index+i]=s.charCodeAt(i)};
  tag(0,'RIFF');view.setUint32(4,size+36,true);tag(8,'WAVEfmt ');
  view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
  view.setUint32(24,rate,true);view.setUint32(28,rate,true);
  view.setUint16(32,1,true);view.setUint16(34,8,true);tag(36,'data');view.setUint32(40,size,true);
  const notes=[261.63,329.63,392,493.88,440,392,329.63,293.66];
  for(let i=0;i<4*rate;i++){
   const time=(i%(rate/2))/rate,pitch=notes[Math.floor(2*i/rate)];
   wave[44+i]=Math.round(128+22*Math.sin(2*Math.PI*pitch*time)*Math.sin(2*Math.PI*time));
  }
  const chunks=[wave.subarray(0,44)];
  for(let left=size;left>0;left-=rate*4)chunks.push(wave.subarray(44,44+left));
  const url=URL.createObjectURL(new Blob(chunks,{type:'audio/wav'}));
  if(tracks.size>=4){
   const oldest=tracks.keys().next().value;
   URL.revokeObjectURL(tracks.get(oldest));tracks.delete(oldest);
  }
  tracks.set(size,url);return url;
 };
})();
