// A member keeps words and pictures right on the content home of a phone, with the buttons of the Toofish board.
// The server writes the posts of the home itself; this asks only for their words and for what is already kept.
(function(){
 'use strict';
 const phone=matchMedia('(max-width:600px)');
 let asked=0;
 const posts=()=>[...document.querySelectorAll('#homePosts>li')];
 // As on the board, the comments come first. They open with the post itself.
 function talk(post){
  const open=button('','secondary home-post-talk',()=>{
   sharedTarget.page='daily-beatitudes';sharedTarget.post=post.id;sharedTarget.comments=true;view('dailyBeatitudes');
  });
  studioHomeButton(open,'talk','댓글'+(post.comments?' '+post.comments:''));
  return open;
 }
 // A visitor's own buttons (home-swipe.js) stay until someone signs in.
 const clear=()=>{for(const item of posts())item.querySelector(student?'.home-post-tools':'.home-post-tools:not(.home-post-guest)')?.remove()};
 function mount(item,post){
  const link=item.querySelector('a'),box=make('div','post-slides-side home-post-tools'),actions=make('div','post-slides-actions');
  actions.append(talk(post));
  if(post.slides.length){
   const tools=postCutTools(post,false,true),paint=()=>tools.paint(post.slides[Number(link.dataset.at)||0]||post.slides[0]);
   // Swiping the picture changes which words the buttons keep.
   link.onhomeslide=paint;paint();actions.append(tools.quick);
  }else actions.append(postWholeTools(post));
  box.append(actions);item.querySelector('.home-post-tools')?.remove();link.after(box);
 }
 async function show(){
  const request=++asked;
  if(!posts().length)return;
  if(!phone.matches||!canUseVocabulary()){clear();return}
  const owner=student.id;
  let rows;
  // Without the buttons the home still reads as before, and the board has them too.
  try{rows=(await api('home-post-tools')).posts}catch{return}
  if(request!==asked||student?.id!==owner||!canUseVocabulary())return;
  for(const item of posts()){
   const id=new URL(item.querySelector('a').href).searchParams.get('post'),post=rows.find(p=>p.id===id);
   if(post)mount(item,post);else item.querySelector('.home-post-tools')?.remove();
  }
 }
 document.getElementById('homePosts')?.addEventListener('homeslide',event=>event.target.onhomeslide?.());
 phone.addEventListener('change',()=>{if(currentStudioView==='account')void show()});
 window.studioHomeTools={show,clear};
})();
