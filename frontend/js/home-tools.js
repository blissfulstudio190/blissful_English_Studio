// A member keeps words and pictures right on the content home of a phone, with the buttons of the Toofish board.
// The server writes the posts of the home itself; this asks only for their words and for what is already kept.
(function(){
 'use strict';
 const phone=matchMedia('(max-width:600px)');
 let asked=0;
 const posts=()=>[...document.querySelectorAll('#homePosts>li')];
 const clear=()=>{for(const item of posts())item.querySelector('.home-post-tools')?.remove()};
 function mount(item,post){
  const link=item.querySelector('a'),box=make('div','post-slides-side home-post-tools'),actions=make('div','post-slides-actions');
  if(post.slides.length){
   const tools=postCutTools(post),paint=()=>tools.paint(post.slides[Number(link.dataset.at)||0]||post.slides[0]);
   // Swiping the picture changes which words the buttons keep.
   link.onhomeslide=paint;paint();actions.append(tools.quick);
  }else actions.append(scrapBookmark(control=>saveDailyScrap(post,control),post.scrapped));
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
