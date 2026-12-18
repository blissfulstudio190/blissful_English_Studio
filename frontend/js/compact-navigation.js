// Mobile navigation retains the existing role-gated links and their handlers.
(()=>{
 const nav=document.getElementById('studioHeaderNav'),toggle=document.getElementById('studioHeaderMenuToggle');
 if(!nav||!toggle)return;
 function setExpanded(expanded){
  toggle.setAttribute('aria-expanded',String(expanded));
  toggle.querySelector('span').textContent=expanded?'메뉴 닫기':'메뉴';
  if(!expanded)nav.querySelector('#headerCommunity')?.removeAttribute('open');
 }
 toggle.hidden=false;
 toggle.addEventListener('click',()=>setExpanded(toggle.getAttribute('aria-expanded')!=='true'));
 nav.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&toggle.getAttribute('aria-expanded')==='true'){
   event.preventDefault();setExpanded(false);toggle.focus({preventScroll:true});
  }
 });
 nav.addEventListener('click',event=>{
  const destination=event.target.closest('button.link');
  if(!destination||toggle.getAttribute('aria-expanded')!=='true'||!toggle.getClientRects().length)return;
  setExpanded(false);
  if(document.activeElement===destination&&!destination.getClientRects().length)toggle.focus({preventScroll:true});
 });
})();
