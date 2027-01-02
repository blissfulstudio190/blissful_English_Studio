// A phone turns a post's pictures right on the content home, as in a photo app, without opening the post.
// The server gives each picture post its picture count and, for a series, the episode that comes next.
(function(){
 'use strict';
 const phone=matchMedia('(max-width:600px)'),undo=[];
 function mount(link){
  const face=link.firstElementChild,first=face.querySelector('picture'),count=face.querySelector('small'),total=Number(link.dataset.slides);
  if(!first||!count||link.dataset.swipe)return;
  link.dataset.swipe='1';
  const track=document.createElement('span'),source=first.querySelector('source').srcset,item=link.parentNode;
  track.className='home-post-track';first.before(track);track.append(first);
  for(let i=1;i<total;i++){const image=document.createElement('img');image.alt='';image.decoding='async';track.append(image)}
  // Below the picture, so it never covers the artwork.
  const foot=document.createElement('span'),bar=document.createElement('span');
  foot.className='home-post-foot';bar.className='home-post-bar';count.className='home-post-count';
  // A phone turned back upright goes on from the same picture.
  let at=Math.min(Number(link.dataset.at)||0,total-1),next=null;
  const paintDots=studioPageDots(bar,total),label=count.textContent;paintDots(at);foot.append(bar,count);face.after(foot);
  if(link.dataset.next){
   next=document.createElement('a');next.className='home-post-next';next.hidden=true;
   next.href='/?page=daily-beatitudes&post='+encodeURIComponent(link.dataset.next);next.textContent='다음 화 · '+link.dataset.nextTitle;
   item.append(next);
  }
  function paint(){
   count.textContent=(at+1)+' / '+total;paintDots(at);
   // The next two pictures are ready before the finger moves.
   for(const i of [at,at+1,at+2]){const image=track.children[i];if(i&&image&&!image.src)image.src=source+'&slide='+(i+1)}
   // Opening the post goes on from this picture.
   const url=new URL(link.href);if(at)url.searchParams.set('slide',at+1);else url.searchParams.delete('slide');link.href=url.pathname+url.search;
   if(next)next.hidden=at<total-1;
   link.dataset.at=at;link.dispatchEvent(new Event('homeslide',{bubbles:true}));
  }
  if(at)track.scrollTo({left:at*track.clientWidth,behavior:'instant'});
  let gone=false;
  track.addEventListener('scroll',()=>{
   if(gone)return;
   const now=Math.round(track.scrollLeft/(track.clientWidth||1));
   if(now!==at&&now>=0&&now<total){at=now;paint()}
  },{passive:true});
  // The first swipe needs its picture, but a post nobody reaches loads nothing more.
  const watch=new IntersectionObserver(seen=>{if(seen.some(e=>e.isIntersecting)){watch.disconnect();paint()}});watch.observe(track);
  // The swipe is styled for a phone only. A phone turned on its side, or a widened window, gets the server's card back.
  undo.push(()=>{
   gone=true;watch.disconnect();track.replaceWith(first);face.append(count);count.className='';count.textContent=label;foot.remove();next?.remove();
   const url=new URL(link.href);url.searchParams.delete('slide');link.href=url.pathname+url.search;delete link.dataset.swipe;
  });
 }
 const start=()=>{if(phone.matches)for(const link of document.querySelectorAll('#homePosts a[data-slides]'))mount(link);else for(const back of undo.splice(0))back()};
 phone.addEventListener('change',start);start();
 // A visitor sees what a member can do with a post, and signs in to do it (owner request, December 31, 2026).
 const drawing={
  talk:'M20 11.5a7.5 7.5 0 0 1-8 7.4 8.6 8.6 0 0 1-3.3-.6L4.5 20l1.3-3.8A7.2 7.2 0 0 1 4 11.5C4 7.4 7.6 4 12 4s8 3.4 8 7.5Z',
  words:'M12 5.5C9.5 4 6.5 3.7 3 4.5v14c3.5-.8 6.5-.5 9 1 2.5-1.5 5.5-1.8 9-1v-14c-3.5-.8-6.5-.5-9 1Zm0 0v14',
  scrap:'M7 4h10v16l-5-3.5L7 20Z'
 };
 function dress(item,kind,text){
  item.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="'+drawing[kind]+'"/></svg>';
  item.append(make('span','',text));
 }
 window.studioHomeButton=dress;
 if(document.getElementById('homeSections')?.dataset.for==='guest')for(const link of document.querySelectorAll('#homePosts>li>a')){
  const box=make('div','post-slides-side home-post-tools home-post-guest'),row=make('div','post-slides-actions'),quick=make('div','post-cut-quick');
  const ask=(kind,text)=>{
   const item=button('','secondary home-post-'+kind,()=>document.getElementById('headerStudentSignIn').click());
   dress(item,kind,text);item.setAttribute('aria-label',text+' · 로그인');return item;
  };
  if('words' in link.dataset)quick.append(ask('words','+ 모든단어'));
  quick.append(ask('scrap','스크랩'));row.append(ask('talk','댓글'),quick);box.append(row);link.after(box);
 }
})();
