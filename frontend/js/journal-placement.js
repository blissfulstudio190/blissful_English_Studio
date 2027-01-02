// Journal decoration geometry. No Studio identity, booking, API or storage dependencies.
// Legacy v1 (x,y,pixels,angle) remains readable. V2 uses per-mille paper coordinates,
// long-edge per-mille width, angle, aspect ratio (width/height * 1000), layer.
// A photo in a set is not a decoration of its own: the set is chosen, and removed, as one.
const journalDecorSelector='[data-journal-photos],[data-journal-photo]:not([data-journal-photos] *),[data-journal-sticker]';
// Photos chosen together stay in one place and turn sideways, with dots below (owner request, December 31, 2026).
// Saved as a plain span around its pictures; the dots and arrows are added when it is shown and never saved.
function journalPhotoSet(ratio){
 const set=document.createElement('span'),n=Math.round(Number(ratio))||1000;
 set.dataset.journalPhotos=Math.max(200,Math.min(5000,n));set.contentEditable='false';
 return set;
}
const journalPhotoSetAt=set=>{const track=set.querySelector('.journal-photos-track');return track?.clientWidth?Math.round(track.scrollLeft/track.clientWidth):0};
function showJournalPhotoSets(root){
 for(const set of root.matches?.('[data-journal-photos]')?[root]:root.querySelectorAll('[data-journal-photos]')){
  const photos=[...set.querySelectorAll('img')],el=(tag,cls)=>{const x=document.createElement(tag);x.className=cls;return x};
  const track=el('span','journal-photos-track'),dots=el('span','journal-photos-dots');
  const turn=step=>track.scrollTo({left:(journalPhotoSetAt(set)+step)*track.clientWidth,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});
  const arrows=[[-1,'이전 사진','before'],[1,'다음 사진','after']].map(([step,label,cls])=>{
   const arrow=el('button','journal-photos-turn '+cls);arrow.type='button';arrow.tabIndex=-1;arrow.setAttribute('aria-label',label);
   arrow.onclick=event=>{event.preventDefault();turn(step)};return arrow;
  });
  photos.forEach((photo,i)=>{photo.alt='일기 사진 '+(i+1)+' / '+photos.length;dots.append(el('span',''))});
  dots.setAttribute('aria-hidden','true');track.tabIndex=-1;track.append(...photos);
  function paint(){
   const at=journalPhotoSetAt(set);
   [...dots.children].forEach((dot,i)=>dot.classList.toggle('on',i===at));
   arrows[0].hidden=at<=0;arrows[1].hidden=at>=photos.length-1;
  }
  track.addEventListener('scroll',paint,{passive:true});
  set.style.setProperty('--photo-ratio',set.dataset.journalPhotos/1000);
  set.tabIndex=0;set.setAttribute('role','group');set.setAttribute('aria-label','사진 '+photos.length+'장. 옆으로 넘겨 보기');
  set.onkeydown=event=>{
   const step={ArrowLeft:-1,ArrowRight:1}[event.key];
   if(step&&!event.altKey&&!event.ctrlKey&&!event.metaKey){event.preventDefault();event.stopPropagation();turn(step)}
  };
  set.replaceChildren(track,...arrows,dots);paint();
 }
}
const journalStickerPacks={
 watercolor:[['wc-poppy','양귀비'],['wc-lavender','라벤더'],['wc-eucalyptus','유칼립투스'],['wc-fern','고사리 잎'],['wc-moon','초승달'],['wc-wash','물감 자국']],
 vintage:[['ticket','빈티지 티켓'],['receipt','영수증'],['newsprint','영자신문'],['doily','레이스 페이퍼'],['tag','크라프트 태그'],['postage','우표와 소인']],
 tape:[['tape-floral','꽃 테이프'],['tape-kraft','크라프트 테이프'],['tape-grid','모눈 테이프'],['tape-sage','줄무늬 테이프'],['tape-lavender','도트 테이프'],['tape-peach','체크 테이프']],
 memo:[['memo-yellow','떡메모지'],['memo-grid','모눈 메모지'],['memo-check','체크리스트'],['tracing','트레이싱지'],['torn','찢은 종이'],['label','견출지']],
 words:[['dymo','다이모 라벨'],['word-thanks','Thank you'],['word-goodday','Good day'],['word-grateful','Grateful'],['word-hope','Hope'],['word-rest','Rest']],
 stamp:[['date','날짜 스탬프'],['postmark','소인'],['wax','실링 왁스'],['check','체크'],['doodle','낙서 별'],['star','별']],
 goods:[['clip','금색 클립'],['binder','집게'],['corner','포토 코너'],['pin','압정'],['ribbon','리본'],['bookmark','책갈피']],
 daily:[['book','책'],['pencil','연필'],['camera','카메라'],['headphones','음악 시간'],['gift','선물'],['letter','편지']],
 nature:[['leaf','잎사귀'],['tulip','튤립'],['daisy','데이지'],['sun','햇살'],['cloud','구름'],['umbrella','우산']],
 food:[['coffee','아이스커피'],['cake','딸기 케이크'],['toast','식빵'],['strawberry','딸기'],['icecream','아이스크림'],['cookie','쿠키']],
 running:[['sport-runner','러닝'],['sport-stretch','스트레칭'],['sport-shoes','러닝화'],['sport-cyclist','자전거']],
 sport:[['sport-yoga','요가'],['sport-lift','웨이트'],['sport-hiker','등산'],['sport-tennis','테니스'],['dumbbell','덤벨'],['sneaker','운동화'],['yogamat','요가 매트'],['sportbottle','물병'],['stopwatch','스톱워치'],['medal','메달']],
 ball:[['soccer','축구공'],['basketball','농구공'],['tennis','테니스'],['baseball','야구공'],['shuttlecock','셔틀콕'],['bowling','볼링']],
 swim:[['sport-freestyle','자유형'],['sport-backstroke','배영'],['sport-breaststroke','평영'],['sport-swim-face','수영 중'],['sport-goggles','수경'],['sport-pullbuoy','풀부이'],['sport-kickboard','킥판'],['sport-fins','오리발'],['goggles','물안경'],['swimcap','수영모'],['swimring','튜브'],['kickboard','킥보드'],['swimmer','수영하는 사람'],['towel','수건']],
 beach:[['shell','조개'],['starfish','불가사리'],['fish','물고기'],['whale','고래'],['palm','야자수'],['surf','파도']],
 travel:[['suitcase','여행 가방'],['plane','비행기'],['mappin','지도 핀'],['bicycle','자전거'],['tent','텐트'],['train','기차']],
 party:[['balloon','풍선'],['partyhat','고깔모자'],['trophy','트로피'],['crown','왕관'],['firework','불꽃놀이'],['candle','촛불']],
 static:[['bear','곰'],['rabbit','토끼'],['cat','고양이'],['flower','꽃'],['tea','티타임'],['heart','하트']],
 motion:[['bounce','폴짝 토끼'],['wave','손 흔드는 곰'],['love','두근두근'],['sparkle','반짝 꽃'],['dance','춤추는 고양이'],['sleep','따뜻한 차']]
};
const journalStickerCategories=[['watercolor','수채화'],['vintage','빈티지'],['tape','테이프'],['memo','메모지'],['words','글자'],['stamp','스탬프'],['goods','소품'],['daily','일상'],['nature','자연'],['food','카페'],['swim','수영장'],['running','러닝'],['sport','운동'],['ball','구기'],['beach','바다'],['travel','여행'],['party','축하'],['static','캐릭터'],['motion','움직임']];
// Painted and paper artwork made by scripts/paint-journal-*.py. Fetched only when shown.
const journalArtUrl=name=>'/static/journal/art/'+name+'.webp?v=1';
const journalPaintedStickers=['sport-freestyle','sport-backstroke','sport-breaststroke','sport-swim-face','sport-goggles','sport-pullbuoy','sport-kickboard','sport-fins','sport-runner','sport-stretch','sport-shoes','sport-cyclist','sport-yoga','sport-lift','sport-hiker','sport-tennis','wc-poppy','wc-lavender','wc-eucalyptus','wc-fern','wc-moon','wc-wash','ticket','receipt','newsprint','doily','tag','postage',
 'tape-floral','tape-kraft','tape-grid','tape-sage','tape-lavender','tape-peach','memo-yellow','memo-grid','memo-check','tracing','torn','label','dymo','wax','clip','binder','corner','pin'];
// Original line art, 104 units square. Ids stay in step with JOURNAL_STICKERS on the server.
const journalStickerArt={
 "date":"<g fill='none' stroke='#9c4a45' stroke-width='2'><path d='M3 34H101M3 70H101'/><path d='M8 39H96V65H8Z' stroke-width='1.200'/></g>",
 "bear":"<g fill='#d9b48a'><circle cx='26' cy='27' r='12'/><circle cx='78' cy='27' r='12'/></g><g fill='#f1d4b4' stroke='none'><circle cx='26' cy='27' r='5.5'/><circle cx='78' cy='27' r='5.5'/></g><path fill='#d9b48a' d='M52 18C78 18 91 34 91 53C91 74 75 86 52 86S13 74 13 53C13 34 26 18 52 18Z'/><ellipse cx='52' cy='64' rx='15' ry='11' fill='#fbeedd' stroke='none'/><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><path fill='#59483f' stroke='none' d='M47 58h10q-1 6-5 6t-5-6Z'/><path fill='none' d='M52 64v3M45 68q3.500 4 7 0q3.500 4 7 0'/>",
 "rabbit":"<path fill='#fbf1f2' d='M36 40C24 22 24 5 33 5S46 20 46 38ZM68 40C80 22 80 5 71 5S58 20 58 38Z'/><path fill='#f4bcc6' stroke='none' d='M37 33C31 21 31 12 34 12S41 21 42 32ZM67 33C73 21 73 12 70 12S63 21 62 32Z'/><path fill='#fbf1f2' d='M52 33C76 33 89 45 89 62C89 80 74 91 52 91S15 80 15 62C15 45 28 33 52 33Z'/><g transform='translate(0 7)'><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><path fill='#e58f9d' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M52 63v3M46 67q3 4 6 0q3 4 6 0'/></g>",
 "cat":"<path fill='#f4c99c' d='M20 46L19 13Q32 16 41 26Q52 23 63 26Q72 16 85 13L84 46C94 68 80 87 52 87S10 68 20 46Z'/><path fill='#f4b6b0' stroke='none' d='M25 32L25 21Q31 23 35 28ZM79 32L79 21Q73 23 69 28Z'/><path fill='none' stroke='#d99a62' stroke-width='3.500' d='M52 27v10M43 29v6M61 29v6'/><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><path fill='#59483f' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M45 65q3.500 5 7 0q3.500 5 7 0M8 56l12 2M8 67l12-2M96 56l-12 2M96 67l-12-2'/>",
 "flower":"<g fill='#f0b4c6'><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(0 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(60 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(120 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(180 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(240 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(300 52 52)'/></g><circle cx='52' cy='52' r='20' fill='#f9d98a'/><g transform='translate(15.600 14) scale(.7 .7)'></g>",
 "tea":"<path fill='none' stroke='#b69ad8' stroke-width='3.500' d='M36 28q-6-7 0-13t0-11M54 28q-6-7 0-13t0-11'/><path fill='none' stroke-width='5' d='M76 46h6a12 12 0 0 1 0 24h-9'/><path fill='#e8dff5' d='M12 38H78V62Q78 88 54 88H36Q12 88 12 62Z'/><ellipse cx='45' cy='38' rx='33' ry='7' fill='#b98663'/><g transform='translate(-7 10)'></g><path fill='none' d='M18 95H74'/>",
 "heart":"<path fill='#f2a0b0' d='M52 91C18 70 8 52 11 35C14 16 38 11 52 31C66 11 90 16 93 35C96 52 86 70 52 91Z'/><path fill='none' stroke='#fbdbe1' stroke-width='5' d='M22 36q2-10 11-11'/><g transform='translate(0 -3)'></g>",
 "bounce":"<path fill='#fbf1f2' d='M36 40C24 22 24 5 33 5S46 20 46 38ZM68 40C80 22 80 5 71 5S58 20 58 38Z'/><path fill='#f4bcc6' stroke='none' d='M37 33C31 21 31 12 34 12S41 21 42 32ZM67 33C73 21 73 12 70 12S63 21 62 32Z'/><path fill='#fbf1f2' d='M52 33C76 33 89 45 89 62C89 80 74 91 52 91S15 80 15 62C15 45 28 33 52 33Z'/><g transform='translate(0 7)'><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><path fill='#e58f9d' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M52 63v3M46 67q3 4 6 0q3 4 6 0'/></g><path fill='none' stroke='#b69ad8' d='M32 99h40M8 84q-4 5 0 10M96 84q4 5 0 10'/>",
 "wave":"<g fill='#d9b48a'><circle cx='26' cy='27' r='12'/><circle cx='78' cy='27' r='12'/></g><g fill='#f1d4b4' stroke='none'><circle cx='26' cy='27' r='5.5'/><circle cx='78' cy='27' r='5.5'/></g><path fill='#d9b48a' d='M52 18C78 18 91 34 91 53C91 74 75 86 52 86S13 74 13 53C13 34 26 18 52 18Z'/><ellipse cx='52' cy='64' rx='15' ry='11' fill='#fbeedd' stroke='none'/><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><path fill='#59483f' stroke='none' d='M47 58h10q-1 6-5 6t-5-6Z'/><path fill='none' d='M52 64v3M45 68q3.500 4 7 0q3.500 4 7 0'/><ellipse cx='88' cy='78' rx='9' ry='12' fill='#d9b48a' transform='rotate(24 88 78)'/>",
 "love":"<path fill='#f2a0b0' d='M52 91C18 70 8 52 11 35C14 16 38 11 52 31C66 11 90 16 93 35C96 52 86 70 52 91Z'/><path fill='none' stroke='#fbdbe1' stroke-width='5' d='M22 36q2-10 11-11'/><g transform='translate(0 -3)'></g><path fill='#f7c6cf' d='M86 18c-9-6-8-14-3-14q3 0 3 3q0-3 3-3c5 0 6 8-3 14Z'/>",
 "sparkle":"<g fill='#f0b4c6'><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(0 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(60 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(120 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(180 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(240 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(300 52 52)'/></g><circle cx='52' cy='52' r='20' fill='#f9d98a'/><g transform='translate(15.600 14) scale(.7 .7)'></g><path fill='#f9d67c' stroke='none' d='M88 4l3 9l9 3l-9 3l-3 9l-3-9l-9-3l9-3ZM14 74l2 7l7 2l-7 2l-2 7l-2-7l-7-2l7-2Z'/>",
 "dance":"<path fill='#f4c99c' d='M20 46L19 13Q32 16 41 26Q52 23 63 26Q72 16 85 13L84 46C94 68 80 87 52 87S10 68 20 46Z'/><path fill='#f4b6b0' stroke='none' d='M25 32L25 21Q31 23 35 28ZM79 32L79 21Q73 23 69 28Z'/><path fill='none' stroke='#d99a62' stroke-width='3.500' d='M52 27v10M43 29v6M61 29v6'/><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><path fill='#59483f' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M45 65q3.500 5 7 0q3.500 5 7 0M8 56l12 2M8 67l12-2M96 56l-12 2M96 67l-12-2'/><path fill='none' stroke='#8d78b4' d='M88 9v-7l9-1v7M85 10a2 2 0 1 0 3-1M94 9a2 2 0 1 0 3-1'/>",
 "sleep":"<path fill='none' stroke='#b69ad8' stroke-width='3.500' d='M36 28q-6-7 0-13t0-11M54 28q-6-7 0-13t0-11'/><path fill='none' stroke-width='5' d='M76 46h6a12 12 0 0 1 0 24h-9'/><path fill='#e8dff5' d='M12 38H78V62Q78 88 54 88H36Q12 88 12 62Z'/><ellipse cx='45' cy='38' rx='33' ry='7' fill='#b98663'/><g transform='translate(-7 10)'></g><path fill='none' d='M18 95H74'/><path fill='none' stroke='#8d78b4' d='M72 12h9l-9 10h9M86 4h6l-6 7h6'/>",
 "postmark":"<g fill='none' stroke='#5f6f8c'><circle cx='42' cy='52' r='30'/><circle cx='42' cy='52' r='20'/><path d='M66 38Q76 32 84 38T100 38M71 48Q79 42 86 48T100 48M71 58Q79 52 86 58T100 58M66 68Q76 62 84 68T100 68M42 42V62M32 52H52'/></g>",
 "check":"<rect x='16' y='16' width='72' height='72' rx='14' fill='#fff'/><path fill='none' stroke='#6f9562' stroke-width='9' d='M30 54L46 70L78 32'/>",
 "bookmark":"<path fill='#cdbce8' d='M32 8H72V94L52 78L32 94Z'/><path fill='#f9d67c' d='M52 26L57 37L69 38L60 46L63 58L52 52L41 58L44 46L35 38L47 37Z'/>",
 "doodle":"<g fill='none' stroke='#8d78b4'><path d='M50 12L62 44L94 44L68 62L78 92L51 73L24 92L34 62L10 44L40 43Z'/><path d='M84 12V26M77 19H91M14 14V24M9 19H19'/></g>",
 "dumbbell":"<path fill='none' stroke-width='9' stroke='#8d8478' d='M30 52H74'/><rect x='18' y='26' width='16' height='52' rx='6' fill='#c9b6e4'/><rect x='70' y='26' width='16' height='52' rx='6' fill='#c9b6e4'/><rect x='7' y='36' width='11' height='32' rx='5' fill='#a992cf'/><rect x='86' y='36' width='11' height='32' rx='5' fill='#a992cf'/><path fill='none' stroke='#efe8f8' stroke-width='3.500' d='M24 34V50M76 34V50'/>",
 "sneaker":"<path fill='#a9cfe0' d='M10 38Q20 46 32 40L40 32Q52 52 74 56Q94 60 94 74H10Z'/><path fill='#fffdf6' d='M8 72H96Q97 84 86 84H18Q8 84 8 72Z'/><path fill='#f4b6b0' d='M72 56Q94 60 94 73H76Q70 64 72 56Z'/><path fill='none' stroke='#fffdf6' stroke-width='4' d='M42 46L52 40M51 53L61 46'/><path fill='none' d='M42 46L52 40M51 53L61 46' stroke-width='1.5'/><path fill='none' stroke='#fffdf6' stroke-width='5' d='M20 66Q34 66 46 58'/>",
 "yogamat":"<path fill='#b9cfae' d='M30 36H92L78 88H18Z'/><path fill='none' stroke='#e3eddc' stroke-width='3' d='M40 46H78M36 60H75M33 74H71'/><path fill='#9dbb8d' d='M30 36Q18 36 14 26Q12 14 24 14H86Q98 16 92 36Z'/><circle cx='24' cy='26' r='11' fill='#d7e5cf'/><path fill='none' d='M24 26m-5 0a5 5 0 1 1 5 5'/><path fill='none' stroke='#f9d67c' stroke-width='5' d='M58 15V35'/>",
 "sportbottle":"<path fill='#bfe3ec' d='M32 36H72V84Q72 96 60 96H44Q32 96 32 84Z'/><path fill='#7fc1d3' stroke='none' d='M34 58Q44 52 52 58T70 58V84Q70 94 60 94H44Q34 94 34 84Z'/><path fill='none' d='M32 36H72V84Q72 96 60 96H44Q32 96 32 84Z'/><path fill='#f4a99b' d='M36 22H68L72 36H32Z'/><path fill='#fffdf6' d='M45 8H59V22H45Z'/><path fill='none' d='M62 66H72M62 76H72'/><path fill='none' stroke='#fff' stroke-width='4' d='M41 44V74'/>",
 "stopwatch":"<path fill='#f9d67c' d='M45 8H59V20H45ZM78 20L87 29L80 36L71 27Z'/><circle cx='52' cy='58' r='37' fill='#f4b6b0'/><circle cx='52' cy='58' r='27' fill='#fffdf6'/><path fill='none' d='M52 35V40M52 76V81M29 58H34M70 58H75'/><path fill='none' stroke='#e4717c' stroke-width='4' d='M52 58L63 45'/><circle cx='52' cy='58' r='3.500' fill='#59483f'/>",
 "medal":"<path fill='#a9cfe0' d='M26 8H46L56 46L42 52Z'/><path fill='#f4b6b0' d='M78 8H58L48 46L62 52Z'/><circle cx='52' cy='68' r='27' fill='#f9d67c'/><circle cx='52' cy='68' r='19' fill='#fce7ad'/><path fill='#eab54f' d='M52 54L56 63L66 64L58.500 70.500L61 80L52 75L43 80L45.500 70.500L38 64L48 63Z'/>",
 "soccer":"<circle cx='52' cy='52' r='42' fill='#fffdf6'/><path fill='#6d6470' d='M52 36L67 47L61 64H43L37 47Z'/><path fill='#6d6470' d='M40 12L52 20L64 12Q52 8 40 12ZM12 42L20 52L15 66Q8 54 12 42ZM92 42L84 52L89 66Q96 54 92 42ZM28 86L33 75L45 78L48 94Q36 93 28 86ZM76 86L71 75L59 78L56 94Q68 93 76 86Z'/><path fill='none' d='M52 20V36M67 47L84 52M61 64L71 75M43 64L33 75M37 47L20 52'/>",
 "basketball":"<circle cx='52' cy='52' r='42' fill='#f0a874'/><path fill='none' d='M52 10V94M10 52H94M22 23Q46 52 22 81M82 23Q58 52 82 81'/><path fill='none' stroke='#fbd3b2' stroke-width='5' d='M30 25Q36 19 43 17'/>",
 "tennis":"<path fill='none' stroke='#a5714f' stroke-width='8' d='M50 66L26 96'/><g transform='rotate(38 62 38)'><ellipse cx='62' cy='38' rx='25' ry='32' fill='#fffdf6'/><path fill='none' stroke='#b8c9b0' stroke-width='2' d='M50 11V65M62 7V69M74 11V65M39 26H85M37 38H87M39 50H85'/><ellipse cx='62' cy='38' rx='25' ry='32' fill='none' stroke='#8fb08a' stroke-width='6'/></g><circle cx='80' cy='82' r='13' fill='#e3ea8b'/><path fill='none' stroke='#fffdf6' stroke-width='3' d='M70 76Q80 82 76 94'/>",
 "baseball":"<circle cx='52' cy='52' r='42' fill='#fffdf6'/><path fill='none' stroke='#d9737a' stroke-width='3' d='M24 21Q46 52 24 83M80 21Q58 52 80 83M29 34L38 31M33 46L42 45M33 58L42 59M29 70L38 73M75 34L66 31M71 46L62 45M71 58L62 59M75 70L66 73'/>",
 "shuttlecock":"<path fill='#fffdf6' d='M38 70L12 26L26 14L37 22L47 9L58 20L72 10L80 24L94 26L66 70Z'/><path fill='none' d='M43 68L26 14M49 68L47 9M55 68L72 10M61 68L94 26M22 43Q52 28 82 43M30 57Q52 46 74 57'/><path fill='#f4b6b0' d='M36 70H68V78H36Z'/><path fill='#fce7ad' d='M36 78H68Q68 96 52 96T36 78Z'/>",
 "bowling":"<path fill='#fffdf6' d='M58 10C70 10 72 22 68 32C65 42 82 54 80 72Q79 88 72 94H46Q39 88 38 72C36 54 52 42 49 32C45 22 47 10 58 10Z'/><path fill='none' stroke='#e4717c' stroke-width='5' d='M51 33H67M49 41H69'/><circle cx='32' cy='72' r='23' fill='#a992cf'/><g fill='#59483f' stroke='none'><circle cx='27' cy='62' r='3'/><circle cx='36' cy='61' r='3'/><circle cx='33' cy='70' r='3'/></g>",
 "goggles":"<path fill='none' stroke='#f4a99b' stroke-width='8' d='M12 50Q4 34 18 26M92 50Q100 34 86 26'/><path fill='#7fc1d3' d='M12 46Q12 34 26 34H38Q48 34 48 46Q48 66 30 68Q12 68 12 46ZM92 46Q92 34 78 34H66Q56 34 56 46Q56 66 74 68Q92 68 92 46Z'/><path fill='none' stroke-width='5' d='M47 47Q52 42 57 47'/><path fill='none' stroke='#e4f5f8' stroke-width='5' d='M21 50Q21 43 28 42M65 50Q65 43 72 42'/><path fill='#bfe3ec' d='M30 80q-7 9 0 11q7-2 0-11ZM74 78q-6 8 0 10q6-2 0-10Z'/>",
 "swimcap":"<path fill='#f4a99b' d='M14 70C12 34 30 16 52 16S92 34 90 70Q52 56 14 70Z'/><path fill='none' stroke='#fffdf6' stroke-width='5' d='M34 24Q28 40 30 61M52 17V58M70 24Q76 40 74 61'/><path fill='#fffdf6' d='M14 70Q52 56 90 70L88 80Q52 66 16 80Z'/><path fill='#7fc1d3' d='M26 84q-6 8 0 10q6-2 0-10ZM78 84q-6 8 0 10q6-2 0-10Z'/>",
 "swimring":"<circle cx='52' cy='52' r='41' fill='#fffdf6'/><path fill='#f4a0a0' stroke='none' d='M52 11A41 41 0 0 1 81 23L65 39A18 18 0 0 0 52 34ZM93 52A41 41 0 0 1 81 81L65 65A18 18 0 0 0 70 52ZM52 93A41 41 0 0 1 23 81L39 65A18 18 0 0 0 52 70ZM11 52A41 41 0 0 1 23 23L39 39A18 18 0 0 0 34 52Z'/><circle cx='52' cy='52' r='41' fill='none'/><circle cx='52' cy='52' r='18' fill='#bfe8ee'/><path fill='none' stroke='#fff' stroke-width='3' d='M42 52q5-5 10 0t10 0'/>",
 "kickboard":"<path fill='#8fcfdb' d='M26 92V42C26 20 38 10 52 10S78 20 78 42V92Q65 84 52 92Q39 84 26 92Z'/><path fill='#fce7ad' d='M26 56H78V70H26Z'/><path fill='none' stroke='#e4f5f8' stroke-width='5' d='M36 46Q35 28 46 22'/><circle cx='52' cy='38' r='6' fill='#fffdf6'/>",
 "swimmer":"<path fill='none' stroke='#eec3a2' stroke-width='11' d='M40 60L52 36L74 34'/><path fill='none' d='M34 58L48 31L74 28M47 62L56 42L74 40' stroke-width='2'/><circle cx='76' cy='56' r='13' fill='#f3cfb1'/><path fill='#f4a99b' d='M63 54Q64 42 77 42Q89 43 90 53Q76 47 63 54Z'/><path fill='#8fcfdb' d='M6 68Q16 58 28 66T52 66T76 68T98 66V94H6Z'/><path fill='none' stroke='#e4f5f8' stroke-width='4' d='M14 80q8-6 16 0t16 0t16 0t16 0t12-2'/>",
 "towel":"<path fill='#fffdf6' d='M22 14H72Q84 14 84 26V88H34V28Q34 14 22 14Z'/><path fill='#8fcfdb' d='M34 36H84V48H34ZM34 60H84V72H34Z'/><path fill='#d5edf2' d='M22 14Q10 14 10 27V38H34V28Q34 14 22 14Z'/><path fill='none' d='M40 88V95M50 88V95M60 88V95M70 88V95M79 88V95'/>",
 "shell":"<path fill='#f8cdbf' d='M52 88L18 62C4 34 30 12 52 14C74 12 100 34 86 62Z'/><path fill='none' stroke='#d99a88' d='M52 86V16M50 86L30 22M54 86L74 22M47 84L14 44M57 84L90 44'/><path fill='#f4b6a4' d='M38 80H66L62 94H42Z'/>",
 "starfish":"<path fill='#f5b98a' d='M52 8Q58 10 63 36Q92 34 97 41Q97 48 73 60Q86 88 80 94Q73 97 52 78Q31 97 24 94Q18 88 31 60Q7 48 7 41Q12 34 41 36Q46 10 52 8Z'/><g fill='#fbe0c6' stroke='none'><circle cx='52' cy='26' r='3'/><circle cx='52' cy='38' r='3'/><circle cx='78' cy='45' r='3'/><circle cx='26' cy='45' r='3'/><circle cx='70' cy='80' r='3'/><circle cx='34' cy='80' r='3'/></g><path fill='none' d='M43 54v3M61 54v3M47 63q5 5 10 0'/>",
 "fish":"<path fill='#f4a99b' d='M70 52L96 28Q90 52 96 76Z'/><path fill='#f9c98a' d='M8 54Q26 24 52 26Q72 30 80 52Q72 76 52 80Q26 82 8 54Z'/><path fill='#f4a99b' d='M44 27Q52 10 66 16L62 30Z'/><path fill='none' stroke='#fffdf6' stroke-width='6' d='M40 30Q50 52 40 77M58 31Q68 52 58 77'/><circle cx='25' cy='48' r='4' fill='#59483f'/><path fill='none' d='M14 60q6 3 10 0'/>",
 "whale":"<path fill='none' stroke='#7fc1d3' stroke-width='4' d='M42 26V16M42 16Q32 4 26 14M42 16Q52 4 58 14'/><path fill='#9fb9dc' d='M8 60C8 36 28 28 46 30C66 32 70 52 80 52Q86 48 82 36Q92 34 94 44Q100 34 102 40Q102 56 90 62C84 84 64 90 42 88C20 86 8 78 8 60Z'/><path fill='#eef3fa' d='M10 66Q34 76 62 70Q58 88 40 88Q16 86 10 66Z'/><circle cx='26' cy='54' r='3.500' fill='#59483f'/><path fill='none' d='M22 72V80M34 74V84M46 74V84'/>",
 "palm":"<path fill='#fbe3b4' d='M8 94Q30 78 54 80T98 94Z'/><path fill='#c79a6c' d='M46 84Q56 60 50 36L59 34Q66 60 58 84Z'/><path fill='none' d='M52 50L62 48M54 62L63 61M52 73L61 73'/><path fill='#8fb984' d='M54 36Q32 14 10 32Q34 28 50 42ZM54 36Q34 34 20 58Q38 42 56 42ZM54 36Q60 8 94 20Q70 22 60 40ZM54 36Q80 26 94 52Q74 40 56 42ZM54 36Q42 12 54 6Q62 20 58 38Z'/><circle cx='50' cy='42' r='5' fill='#a5714f'/><circle cx='60' cy='43' r='5' fill='#a5714f'/>",
 "surf":"<path fill='#8fcfdb' d='M6 88C6 40 34 12 66 16C88 20 96 40 84 52C82 40 70 36 62 44C52 56 66 74 98 74V88Z'/><path fill='none' stroke='#e4f5f8' stroke-width='5' d='M20 78C22 50 38 30 58 28M36 80C36 62 42 50 50 42'/><path fill='#fffdf6' d='M66 16C88 20 96 40 84 52Q82 44 76 44Q76 36 68 36Q66 28 58 30Q56 22 66 16Z'/><path fill='#8fcfdb' d='M94 14q-5 7 0 9q5-2 0-9ZM84 6q-4 6 0 7q4-1 0-7Z'/>",
 "suitcase":"<path fill='none' stroke-width='6' d='M38 26V12H66V26'/><rect x='14' y='26' width='76' height='62' rx='10' fill='#f4b6a4'/><path fill='#fbe0c6' d='M28 26H38V88H28ZM66 26H76V88H66Z'/><circle cx='30' cy='93' r='5' fill='#8d8478'/><circle cx='74' cy='93' r='5' fill='#8d8478'/><path fill='#f9d67c' d='M52 44L55.500 52L64 53L57.500 58.500L59.500 67L52 62.500L44.500 67L46.500 58.500L40 53L48.500 52Z'/>",
 "plane":"<g transform='rotate(40 52 52)'><path fill='#a9cfe0' d='M45 40L6 62V70L45 60ZM59 40L98 62V70L59 60ZM46 76L30 88V94L52 88L74 94V88L58 76Z'/><path fill='#fffdf6' d='M52 4Q60 12 60 26V78Q58 90 52 94Q46 90 44 78V26Q44 12 52 4Z'/><path fill='#7fc1d3' d='M46 22Q52 16 58 22V28H46Z'/><path fill='none' d='M52 40v4M52 50v4M52 60v4'/></g>",
 "mappin":"<path fill='#dce8d4' d='M8 66L34 58L68 70L96 60V86L68 96L34 84L8 92Z'/><path fill='none' d='M34 58V84M68 70V96'/><path fill='#ef8f93' d='M52 80C34 58 26 46 26 32A26 26 0 0 1 78 32C78 46 70 58 52 80Z'/><circle cx='52' cy='32' r='11' fill='#fffdf6'/>",
 "bicycle":"<circle cx='24' cy='68' r='19' fill='#fffdf6'/><circle cx='80' cy='68' r='19' fill='#fffdf6'/><path fill='none' stroke='#d5cfc4' stroke-width='1.8' d='M24 50V86M6 68H42M80 50V86M62 68H98'/><path fill='none' stroke='#7fb0a2' stroke-width='6' d='M24 68L38 38H68L50 68ZM38 38L50 68M68 38L80 68'/><path fill='none' stroke-width='5' d='M68 38L64 24H78M31 30H45'/><path fill='none' stroke-width='4' d='M38 38L36 30'/><circle cx='50' cy='68' r='6' fill='#f9d67c'/>",
 "tent":"<path fill='#b9cfae' d='M4 90Q52 78 100 90V96H4Z'/><path fill='#f9c98a' d='M52 20L94 88H10Z'/><path fill='#fbe3b4' d='M52 20L38 88H10Z'/><path fill='#8d7466' d='M52 42L66 88H38Z'/><path fill='#fbe3b4' d='M52 42L62 88H74Z'/><path fill='none' d='M47 12L52 20L57 12'/><path fill='#f9d67c' d='M84 10L87 17L94 18L89 23L90 30L84 26L78 30L79 23L74 18L81 17Z'/>",
 "train":"<path fill='none' stroke='#a99c8c' stroke-width='4' d='M28 84L16 98M76 84L88 98M24 92H80'/><rect x='20' y='8' width='64' height='78' rx='16' fill='#9fc7b8'/><path fill='#fffdf6' d='M20 52H84V62H20Z'/><rect x='29' y='22' width='20' height='22' rx='4' fill='#d5edf2'/><rect x='55' y='22' width='20' height='22' rx='4' fill='#d5edf2'/><circle cx='34' cy='74' r='5' fill='#f9d67c'/><circle cx='70' cy='74' r='5' fill='#f9d67c'/><path fill='none' d='M42 15H62'/>",
 "balloon":"<path fill='none' d='M34 60Q36 78 52 96M70 56Q68 78 52 96M52 48V96'/><ellipse cx='32' cy='36' rx='19' ry='24' fill='#a9cfe0'/><ellipse cx='72' cy='34' rx='19' ry='24' fill='#f9d67c'/><ellipse cx='52' cy='28' rx='19' ry='23' fill='#f2a0b0'/><path fill='none' stroke='#fbdbe1' stroke-width='4' d='M42 27Q42 17 49 14'/><path fill='#fffdf6' d='M42 78L52 84L62 78V90L52 84L42 90Z'/>",
 "partyhat":"<path fill='#c9b6e4' d='M52 18L82 86Q52 98 22 86Z'/><path fill='none' stroke='#fce7ad' stroke-width='7' d='M43 40L64 47M34 60L73 68'/><g fill='#f4a0a0' stroke='none'><circle cx='52' cy='34' r='3.500'/><circle cx='48' cy='54' r='3.500'/><circle cx='36' cy='78' r='3.500'/><circle cx='56' cy='80' r='3.500'/><circle cx='71' cy='80' r='3.500'/></g><path fill='none' d='M52 18L82 86Q52 98 22 86Z'/><circle cx='52' cy='15' r='9' fill='#f9d67c'/><path fill='none' stroke='#e4717c' stroke-width='3.500' d='M14 30l5 6M88 34l5-6M12 54h7M86 56h7'/>",
 "trophy":"<path fill='none' stroke='#eab54f' stroke-width='7' d='M28 22H12Q12 48 32 48M76 22H92Q92 48 72 48'/><path fill='#f9d67c' d='M26 10H78V34Q78 62 52 64Q26 62 26 34Z'/><path fill='#eab54f' d='M46 63H58V78H46Z'/><path fill='#a5714f' d='M30 78H74V94H30Z'/><path fill='#fffdf6' d='M52 20L56 29L66 30L58.500 36.500L61 46L52 41L43 46L45.500 36.500L38 30L48 29Z'/>",
 "crown":"<path fill='#f9d67c' d='M14 78L8 30L32 50L52 16L72 50L96 30L90 78Z'/><path fill='#eab54f' d='M14 78H90V90H14Z'/><circle cx='8' cy='28' r='6' fill='#f2a0b0'/><circle cx='52' cy='14' r='7' fill='#a9cfe0'/><circle cx='96' cy='28' r='6' fill='#f2a0b0'/><path fill='#f2a0b0' d='M52 54L60 64L52 74L44 64Z'/><circle cx='28' cy='66' r='4' fill='#fffdf6'/><circle cx='76' cy='66' r='4' fill='#fffdf6'/>",
 "firework":"<g fill='none' stroke-width='5'><g stroke='#ef8f93'><path d='M44 28V12' transform='rotate(0 44 44)'/><path d='M44 28V12' transform='rotate(45 44 44)'/><path d='M44 28V12' transform='rotate(90 44 44)'/><path d='M44 28V12' transform='rotate(135 44 44)'/><path d='M44 28V12' transform='rotate(180 44 44)'/><path d='M44 28V12' transform='rotate(225 44 44)'/><path d='M44 28V12' transform='rotate(270 44 44)'/><path d='M44 28V12' transform='rotate(315 44 44)'/></g><g stroke='#f0c052'><path d='M44 33V24' transform='rotate(22.5 44 44)'/><path d='M44 33V24' transform='rotate(67.5 44 44)'/><path d='M44 33V24' transform='rotate(112.5 44 44)'/><path d='M44 33V24' transform='rotate(157.5 44 44)'/><path d='M44 33V24' transform='rotate(202.5 44 44)'/><path d='M44 33V24' transform='rotate(247.5 44 44)'/><path d='M44 33V24' transform='rotate(292.5 44 44)'/><path d='M44 33V24' transform='rotate(337.5 44 44)'/></g><g stroke='#8fb7dc' stroke-width='4'><path d='M78 68V58' transform='rotate(0 78 78)'/><path d='M78 68V58' transform='rotate(60 78 78)'/><path d='M78 68V58' transform='rotate(120 78 78)'/><path d='M78 68V58' transform='rotate(180 78 78)'/><path d='M78 68V58' transform='rotate(240 78 78)'/><path d='M78 68V58' transform='rotate(300 78 78)'/></g></g><g fill='#c9b6e4' stroke='none'><circle cx='20' cy='86' r='4'/><circle cx='86' cy='20' r='5'/><circle cx='36' cy='94' r='3'/></g>",
 "candle":"<path fill='#fdeedd' d='M36 44H68V88H36Z'/><path fill='#fffdf6' d='M36 44H68V54Q62 66 58 54Q52 62 48 54Q42 72 36 56Z'/><path fill='none' d='M52 44V36'/><path fill='#f9c98a' d='M52 6C66 22 64 36 52 36S38 22 52 6Z'/><path fill='#fdf0b8' stroke='none' d='M52 20C58 28 57 34 52 34S46 28 52 20Z'/><path fill='#c9b6e4' d='M22 84H82Q80 96 68 96H36Q24 96 22 84Z'/>",
 "leaf":"<path fill='#a9c39a' d='M22 84C18 40 44 16 86 18C90 62 66 88 22 84Z'/><path fill='none' d='M22 84L66 38M42 64V46M54 52V34M42 64H60'/>",
 "tulip":"<path fill='none' d='M52 52V94'/><path fill='#9dbb8d' d='M52 90C34 88 26 76 26 64C42 66 50 76 52 90C54 76 64 68 78 68C76 80 68 90 52 90Z'/><path fill='#f2a7b5' d='M30 18L42 28L52 14L62 28L74 18C80 44 70 56 52 56S24 44 30 18Z'/>",
 "daisy":"<g fill='#fffdf6'><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(0 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(45 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(90 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(135 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(180 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(225 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(270 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(315 52 52)'/></g><circle cx='52' cy='52' r='15' fill='#f6cf72'/>",
 "sun":"<g fill='none'><path d='M52 8V18' transform='rotate(0 52 52)'/><path d='M52 8V18' transform='rotate(45 52 52)'/><path d='M52 8V18' transform='rotate(90 52 52)'/><path d='M52 8V18' transform='rotate(135 52 52)'/><path d='M52 8V18' transform='rotate(180 52 52)'/><path d='M52 8V18' transform='rotate(225 52 52)'/><path d='M52 8V18' transform='rotate(270 52 52)'/><path d='M52 8V18' transform='rotate(315 52 52)'/></g><circle cx='52' cy='52' r='25' fill='#f9d67c'/>",
 "cloud":"<path fill='#e4eefa' d='M28 80C8 80 8 54 26 52C26 28 58 22 66 42C88 38 100 76 74 80Z'/>",
 "umbrella":"<path fill='none' d='M52 50V84Q52 94 62 94T72 86'/><path fill='#c9b6e4' d='M12 54C14 10 90 10 92 54Q82 44 72 54Q62 44 52 54Q42 44 32 54Q22 44 12 54Z'/><path fill='none' d='M52 21V12'/>",
 "coffee":"<path fill='#f8efe4' d='M28 30H76L70 94H34Z'/><path fill='#b98663' d='M31 50H73L70 92H34Z'/><path fill='#d9c3ec' d='M24 22H80V32H24Z'/><path fill='none' d='M56 22L62 6'/>",
 "cake":"<path fill='#fff3e3' d='M14 50L82 34Q92 40 92 50V84H14Z'/><path fill='#f3b2bd' d='M14 62H92V70H14Z'/><path fill='none' d='M14 50H92'/><path fill='#e4717c' d='M52 14Q68 14 66 28Q60 42 54 40Q42 34 44 22Q46 14 52 14Z'/><path fill='#9dbb8d' d='M46 16L54 6L62 14Z'/>",
 "toast":"<path fill='#e2b27c' d='M22 48C6 34 20 14 52 14S98 34 82 48V88H22Z'/><path fill='#fdebcb' d='M31 46C18 34 32 23 52 23S86 34 73 46V79H31Z'/>",
 "strawberry":"<path fill='#ec8088' d='M52 94C26 78 14 50 24 34Q52 24 80 34C90 50 78 78 52 94Z'/><path fill='#9dbb8d' d='M52 36L30 38L38 26L28 16L46 20L52 8L58 20L76 16L66 26L74 38Z'/><g fill='#fff0c9' stroke='none'><circle cx='36' cy='50' r='2.5'/><circle cx='68' cy='50' r='2.5'/><circle cx='42' cy='72' r='2.5'/><circle cx='62' cy='72' r='2.5'/></g>",
 "icecream":"<path fill='#e7b77f' d='M32 52H72L52 98Z'/><path fill='none' d='M40 54L60 80M64 54L46 78'/><path fill='#f7c6d2' d='M24 50C20 8 84 8 80 50Q72 60 64 50Q58 62 52 50Q44 62 40 50Q32 60 24 50Z'/>",
 "cookie":"<circle cx='52' cy='52' r='38' fill='#ddab74'/><g fill='#8a5a3c' stroke='none'><circle cx='34' cy='34' r='5'/><circle cx='64' cy='26' r='4'/><circle cx='76' cy='48' r='5'/><circle cx='30' cy='66' r='4'/><circle cx='64' cy='76' r='5'/></g>",
 "book":"<path fill='#fffaf0' d='M52 28Q34 16 12 22V80Q34 74 52 86Q70 74 92 80V22Q70 16 52 28Z'/><path fill='none' d='M52 28V86M22 36Q34 34 42 40M22 50Q34 48 42 54M82 36Q70 34 62 40M82 50Q70 48 62 54'/>",
 "pencil":"<path fill='#f6d27c' d='M24 66L70 20L86 36L40 82Z'/><path fill='#fdebcb' d='M24 66L16 90L40 82Z'/><path fill='#eda3ad' d='M70 20L78 12Q86 8 92 14T94 28L86 36Z'/><path fill='none' d='M32 74L78 28'/>",
 "camera":"<path fill='#d6c8ea' d='M12 36Q12 30 18 30H34L40 20H64L70 30H86Q92 30 92 36V80Q92 86 86 86H18Q12 86 12 80Z'/><circle cx='52' cy='57' r='19' fill='#fff'/><circle cx='52' cy='57' r='10' fill='#a9c6de'/><circle cx='80' cy='41' r='3' fill='#f6cf72'/>",
 "headphones":"<path fill='none' stroke-width='5' d='M18 64V52A34 34 0 0 1 86 52V64'/><rect x='10' y='56' width='20' height='32' rx='9' fill='#b9cfae'/><rect x='74' y='56' width='20' height='32' rx='9' fill='#b9cfae'/><path fill='#59483f' d='M48 78V56L64 52V74'/><circle cx='43' cy='78' r='5' fill='#59483f'/><circle cx='59' cy='74' r='5' fill='#59483f'/>",
 "gift":"<path fill='#f6c9d2' d='M18 48H86V92H18Z'/><path fill='#fbe3e7' d='M12 34H92V50H12Z'/><path fill='#b69ad8' d='M45 34H59V92H45ZM52 34C30 34 26 12 40 12Q50 14 52 34C54 14 64 12 68 14C80 16 74 34 52 34Z'/>",
 "letter":"<path fill='#fff6e8' d='M10 26H94V82H10Z'/><path fill='none' d='M10 82L42 54M94 82L62 54'/><path fill='#fdeedd' d='M10 26L52 62L94 26Z'/><path fill='#e4717c' d='M52 68C38 58 42 46 52 54C62 46 66 58 52 68Z'/>",
 "ribbon":"<path fill='#eeb0bd' d='M46 46C20 20 8 30 12 50S24 74 46 54ZM58 46C84 20 96 30 92 50S80 74 58 54Z'/><path fill='#f6c9d2' d='M46 56L30 92L42 86L50 60ZM58 56L74 92L62 86L54 60Z'/><rect x='43' y='42' width='18' height='18' rx='6' fill='#e28fa0'/>",
 "star":"<path fill='#f9d67c' d='M52 10L64 38L94 41L71 61L78 91L52 75L26 91L33 61L10 41L40 38Z'/>",
 "word-thanks":"<path fill='#4a4038' stroke='none' d='M-0.1 55.5Q-0.1 55.3 -0 55.2Q0 55 0.3 55Q0.8 55 1.3 54.9Q1.8 54.8 2.1 54.6Q2.5 54.4 2.5 54L4.4 41.1H1.7Q1.4 41.1 1 41.3Q0.7 41.6 0.4 42.1Q0.1 42.5 -0.2 43Q-0.4 43.5 -0.5 43.9Q-0.7 44.3 -0.7 44.6Q-0.8 44.8 -1 44.8Q-1.2 44.9 -1.3 44.9Q-1.4 44.9 -1.5 44.9Q-1.7 44.8 -1.8 44.8Q-1.9 44.7 -1.8 44.5Q-1.8 44.1 -1.7 43.5Q-1.6 42.9 -1.4 42.3Q-1.3 41.7 -1.1 41.2Q-1 40.7 -0.9 40.4Q-0.8 40.1 -0.8 40.1H11.8Q11.8 40.8 11.7 41.6Q11.7 42.3 11.6 43Q11.6 43.8 11.6 44.5Q11.5 44.7 11.2 44.8Q11 44.9 10.8 44.9Q10.7 44.9 10.6 44.8Q10.4 44.8 10.5 44.6Q10.5 44.3 10.4 43.7Q10.4 43.1 10.3 42.5Q10.2 41.9 9.9 41.5Q9.7 41.1 9.2 41.1H6.8L4.9 53.9Q4.8 54.4 5.2 54.6Q5.6 54.8 6.2 54.9Q6.7 55 7.2 55Q7.4 55 7.5 55.1Q7.6 55.2 7.6 55.4Q7.5 55.6 7.4 55.8Q7.3 56 7.1 56H0.2Q0 56 -0 55.8Q-0.1 55.6 -0.1 55.5ZM11.9 56 14.3 40.8Q14.3 40.7 14.3 40.7Q14.3 40.7 14.3 40.6Q14.3 40.2 14 40.1Q13.8 39.9 13.5 39.9Q13.2 39.8 13 39.7Q12.9 39.6 12.8 39.5Q12.8 39.4 12.8 39.2Q12.8 39.1 12.9 38.9Q13 38.7 13.1 38.7Q14.2 38.6 15.1 38.6Q16 38.6 16.4 38.6Q16.5 38.6 16.6 38.7Q16.7 38.8 16.7 39.1L15.8 44.7L15.3 47.5Q15.6 47.1 16.1 46.7Q16.6 46.2 17.2 45.7Q17.8 45.2 18.6 44.9Q19.3 44.6 20.1 44.6Q21 44.6 21.6 44.9Q22.1 45.3 22.3 45.9Q22.5 46.5 22.4 47.4L21.3 54.3Q21.3 54.6 21.4 54.7Q21.6 54.9 22 54.9Q22.2 54.9 22.6 54.8Q22.9 54.7 23.1 54.7Q23.2 54.7 23.3 54.8Q23.4 54.8 23.4 55.1Q23.4 55.2 23.3 55.3Q23.2 55.5 23.1 55.5Q22.3 55.8 21.6 56Q20.9 56.1 20.5 56.1Q19.8 56.1 19.5 55.9Q19.2 55.7 19.2 55.4Q19.1 55.1 19.1 54.9L20.2 46.9Q20.2 46.7 20.2 46.5Q20.1 46.4 19.9 46.3Q19.7 46.2 19.2 46.2Q18.5 46.2 17.7 46.6Q17 47 16.3 47.5Q15.7 48.1 15.2 48.6L14 56ZM28.2 56.3Q27 56.3 26.3 55.8Q25.5 55.3 25.2 54.5Q24.9 53.6 24.9 52.6Q24.9 51.2 25.5 49.8Q26.1 48.4 27 47.2Q28 46 29.2 45.3Q30.5 44.6 31.8 44.6Q32.8 44.6 33.3 44.8Q33.8 45.1 34.3 45.5Q34.6 45.3 34.9 45.1Q35.3 44.8 35.5 44.8Q35.7 44.8 35.7 44.9Q35.8 44.9 35.8 45.1L34.2 54.1Q34.2 54.3 34.2 54.3Q34.2 54.6 34.4 54.8Q34.5 54.9 34.9 54.9Q35.1 54.9 35.5 54.8Q35.8 54.7 36 54.7Q36.1 54.7 36.2 54.8Q36.3 54.8 36.3 55.1Q36.3 55.2 36.2 55.3Q36.2 55.5 36 55.5Q35.5 55.8 34.7 56Q34 56.1 33.4 56.1Q32.7 56.1 32.4 55.8Q32 55.4 32 54.8Q32 54.7 32.1 54.4Q32.1 54.1 32.2 53.6Q32.3 53.2 32.3 52.8Q32.4 52.3 32.5 52Q32.3 52.6 31.8 53.3Q31.4 54 30.9 54.7Q30.3 55.4 29.6 55.9Q28.9 56.3 28.2 56.3ZM28.8 54.8Q29.2 54.8 29.7 54.4Q30.2 54.1 30.7 53.4Q31.2 52.8 31.6 52.1Q32 51.4 32.4 50.6Q32.7 49.9 32.9 49.3L33.4 46.8Q33.2 46.3 32.9 46Q32.6 45.7 31.9 45.7Q30.8 45.7 29.9 46.3Q29.1 46.9 28.5 48Q27.9 49 27.6 50.1Q27.3 51.3 27.3 52.3Q27.3 53.6 27.7 54.2Q28.1 54.8 28.8 54.8ZM48.9 47.4 47.8 54Q47.8 54.2 47.8 54.3Q47.8 54.6 47.9 54.7Q48.1 54.9 48.5 54.9Q48.7 54.9 49.1 54.8Q49.4 54.7 49.6 54.7Q49.7 54.7 49.8 54.8Q49.9 54.8 49.9 55.1Q49.9 55.4 49.6 55.5Q48.8 55.9 48.1 56Q47.4 56.1 47 56.1Q46.3 56.1 46 55.9Q45.7 55.7 45.7 55.4Q45.6 55.1 45.6 54.9Q45.6 54.7 45.6 54.5Q45.6 54.4 45.6 54.4L46.7 47.2Q46.7 47.1 46.7 47Q46.7 47 46.7 46.9Q46.7 46.5 46.5 46.3Q46.2 46.2 45.7 46.2Q45.1 46.2 44.4 46.5Q43.7 46.8 43.1 47.3Q42.4 47.8 42.1 48.3L40.8 56H38.7L40 47.3Q40.1 47.2 40.1 47.1Q40.1 47 40.1 46.9Q40.1 46.4 39.8 46.2Q39.5 46 39.2 46Q38.8 45.9 38.6 45.9Q38.5 45.8 38.4 45.7Q38.3 45.6 38.4 45.4Q38.4 45.3 38.5 45.1Q38.6 44.9 38.7 44.9Q39.8 44.8 40.7 44.8Q41.6 44.8 42.1 44.8Q42.2 44.8 42.3 44.9Q42.4 45 42.4 45.3L42.1 47.2Q42.3 46.9 42.7 46.5Q43.2 46.1 43.8 45.7Q44.4 45.2 45.1 44.9Q45.8 44.6 46.6 44.6Q47.2 44.6 47.7 44.8Q48.2 44.9 48.6 45.4Q48.9 45.9 48.9 46.8Q48.9 46.9 48.9 47.1Q48.9 47.2 48.9 47.4ZM55.4 47.7 54.8 50.4 59.3 46.5Q59.5 46.3 59.5 46.2Q59.5 46 59.2 46Q58.8 45.9 58.4 45.9Q58.1 45.8 58.1 45.5Q58.1 45.3 58.3 45.1Q58.4 44.9 58.6 44.9L62.8 44.9Q62.9 44.9 63 45.1Q63.1 45.2 63.1 45.3Q63.1 45.6 63 45.7Q62.8 45.9 62.6 45.9Q62.3 45.9 61.9 46.1Q61.6 46.2 61.2 46.4Q60.9 46.6 60.6 46.9L57.2 49.6Q57.7 50 58.2 50.7Q58.7 51.5 59.3 52.4Q59.8 53.3 60.4 54.1Q60.6 54.4 60.8 54.6Q61.1 54.9 61.4 54.9Q61.6 54.9 61.9 54.9Q62.1 54.8 62.2 54.8Q62.4 54.8 62.5 54.9Q62.5 55.1 62.5 55.2Q62.5 55.3 62.5 55.5Q62.4 55.6 62.3 55.7Q61.5 55.9 60.9 56.1Q60.3 56.2 59.9 56.2Q59.4 56.2 59 56Q58.7 55.9 58.6 55.6Q58.1 54.9 57.7 53.9Q57.2 53 56.7 52.1Q56.2 51.2 55.7 50.7L54.7 51.5L54 56H51.9L54.3 40.6Q54.3 40.2 54 40.1Q53.7 39.9 53.3 39.9Q52.9 39.8 52.6 39.7Q52.4 39.5 52.4 39.2Q52.4 39.1 52.6 38.9Q52.7 38.7 52.8 38.7Q53.9 38.6 54.9 38.6Q55.9 38.6 56.4 38.6Q56.5 38.6 56.6 38.7Q56.7 38.8 56.7 39.1ZM69.4 61Q68.5 61 68.2 60.7Q68 60.4 68 60.2Q68 59.6 68.5 59.4Q69 59.1 69.6 59.1Q70.6 59.1 71.1 59.1Q71.7 59.1 72.2 58.7Q72.6 58.3 72.9 58Q73.2 57.7 73.4 57.4Q73.7 57.1 73.9 56.8Q74.1 56.5 74.4 56.1Q74 56.1 73.6 56.1Q73.3 56.1 73.2 56Q73 55.9 73 55.6Q73 54.3 72.9 53Q72.7 51.7 72.5 50.5Q72.2 49.3 71.9 48.3Q71.5 47.3 71.2 46.6Q71.1 46.4 71 46.3Q70.9 46.3 70.8 46.3Q70.5 46.3 70.2 46.5Q69.9 46.8 69.7 47Q69.6 47.2 69.4 47.2Q69.3 47.2 69.2 47.1Q69.1 46.9 69.1 46.7Q69.1 46.6 69.2 46.4Q69.5 45.8 70 45.4Q70.5 45 70.9 44.8Q71.4 44.6 71.8 44.6Q72.3 44.6 72.7 44.8Q73.1 45.1 73.4 45.8Q73.8 46.6 74 47.7Q74.3 48.7 74.5 50Q74.6 51.2 74.8 52.4Q74.9 53.7 74.9 54.7Q74.9 54.9 74.9 55.1Q74.9 55.3 74.9 55.4Q75.4 54.8 75.9 54Q76.4 53.2 76.8 52.4Q77.3 51.6 77.6 50.7Q78 49.9 78.2 49.1Q78.4 48.3 78.4 47.6Q78.4 47.2 78.3 47Q78.3 46.7 78.3 46.4Q78.2 46.2 78.2 45.8Q78.2 45.2 78.5 44.9Q78.9 44.6 79.3 44.6Q79.8 44.6 80.1 44.9Q80.4 45.1 80.5 45.5Q80.6 45.9 80.6 46.3Q80.6 47.3 80.2 48.5Q79.7 49.7 79 51.1Q78.2 52.4 77.1 54Q76.1 55.5 74.9 57.2Q74.4 57.8 73.9 58.5Q73.3 59.1 72.6 59.7Q71.9 60.3 71.1 60.7Q70.3 61 69.4 61ZM82.5 51.2Q82.5 50 82.9 48.8Q83.3 47.7 84.1 46.7Q84.8 45.7 85.9 45.2Q87 44.6 88.3 44.6Q89.9 44.6 90.9 45.3Q91.8 45.9 92.3 47.1Q92.7 48.2 92.7 49.6Q92.7 51.4 92 53Q91.3 54.5 90 55.4Q88.8 56.3 86.9 56.3Q85.4 56.3 84.4 55.7Q83.4 55 83 53.8Q82.5 52.7 82.5 51.2ZM86.9 55.3Q87.8 55.3 88.5 54.8Q89.1 54.2 89.5 53.3Q90 52.4 90.1 51.3Q90.3 50.2 90.3 49.1Q90.3 47.5 89.9 46.6Q89.5 45.6 88.3 45.6Q87.4 45.6 86.7 46.1Q86.1 46.7 85.7 47.6Q85.2 48.5 85.1 49.6Q84.9 50.7 84.9 51.8Q84.9 53.3 85.3 54.3Q85.7 55.3 86.9 55.3ZM98.4 56.3Q97.6 56.3 97 56.1Q96.3 56 95.9 55.4Q95.5 54.9 95.5 53.9Q95.5 53.5 95.6 53.1L96.5 46.8Q96.5 46.7 96.5 46.6Q96.5 46.2 96.3 46.1Q96.1 46 95.9 46Q95.6 46 95.4 46Q95.1 46.1 95 46.1Q94.7 46.1 94.6 45.8Q94.6 45.6 94.7 45.5Q94.8 45.3 95 45.3Q96.5 44.7 97.3 44.7Q97.9 44.7 98.2 44.9Q98.6 45.1 98.7 45.4Q98.8 45.8 98.8 46Q98.8 46.2 98.8 46.3Q98.7 46.4 98.7 46.4L97.7 53.3Q97.7 53.4 97.7 53.5Q97.7 53.7 97.7 53.8Q97.7 54.3 98 54.6Q98.2 55 99 55Q100 55 100.7 54.6Q101.4 54.2 101.9 53.7L103.1 44.8L105 44.8Q105.4 44.8 105.4 45.2L104.1 54.3Q104 54.6 104.2 54.7Q104.3 54.9 104.7 54.9Q105 54.9 105.3 54.8Q105.7 54.7 105.8 54.7Q105.9 54.7 106 54.8Q106.1 54.8 106.1 55.1Q106.1 55.2 106.1 55.3Q106 55.5 105.8 55.5Q105.1 55.8 104.3 56Q103.6 56.1 103.2 56.1Q102.6 56.1 102.3 55.9Q102 55.7 101.9 55.4Q101.8 55.1 101.8 54.9Q101.8 54.8 101.8 54.8Q101.8 54.7 101.8 54.7Q101.5 55.1 100.9 55.4Q100.4 55.8 99.7 56.1Q99 56.3 98.4 56.3Z'/><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-goodday":"<path fill='#4a4038' stroke='none' d='M9.1 56.4Q7.6 56.4 6.3 55.9Q4.9 55.4 3.9 54.4Q2.8 53.5 2.2 52Q1.6 50.5 1.6 48.4Q1.6 46.1 2.5 44.3Q3.4 42.6 4.8 41.4Q6.2 40.2 7.9 39.6Q9.6 39 11.2 39Q12.7 39 13.7 39.2Q14.7 39.4 15.4 39.6Q16.1 39.9 16.5 40.1L16 43.7Q16 44 15.7 44.1Q15.5 44.2 15.3 44.2Q15.2 44.2 15.1 44.1Q15 44 14.9 43.9Q14.9 42.9 14.6 42.2Q14.3 41.6 13.8 41.1Q13.3 40.6 12.6 40.4Q11.9 40.1 11 40.1Q9.6 40.1 8.5 40.6Q7.5 41.1 6.7 42Q5.9 42.8 5.4 43.9Q4.9 44.9 4.7 46.1Q4.4 47.3 4.4 48.4Q4.4 50.7 5.1 52.2Q5.7 53.7 6.8 54.5Q7.9 55.2 9.1 55.2Q10.3 55.2 11 55Q11.7 54.8 12.1 54.5Q12.4 54.2 12.5 54L13 50.4Q13 50 12.7 49.9Q12.3 49.7 11.8 49.6Q11.4 49.6 10.9 49.5Q10.6 49.5 10.6 49.3Q10.6 49.1 10.6 48.8Q10.7 48.5 11.1 48.5H17.1Q17.2 48.5 17.3 48.6Q17.4 48.8 17.4 48.9Q17.4 49.5 16.9 49.5Q16.4 49.6 16 49.7Q15.5 49.9 15.5 50.3L15 54.6Q14.8 54.8 14 55.2Q13.2 55.7 11.9 56Q10.7 56.4 9.1 56.4ZM18.6 51Q18.6 49.8 19 48.5Q19.5 47.3 20.3 46.3Q21.1 45.3 22.2 44.7Q23.3 44.1 24.7 44.1Q26.3 44.1 27.4 44.8Q28.4 45.5 28.8 46.7Q29.3 47.9 29.3 49.3Q29.3 51.2 28.6 52.8Q27.9 54.4 26.5 55.4Q25.2 56.3 23.3 56.3Q21.7 56.3 20.6 55.6Q19.6 54.9 19.1 53.8Q18.6 52.6 18.6 51ZM23.2 55.3Q24.2 55.3 24.9 54.7Q25.6 54.2 26 53.2Q26.4 52.3 26.6 51.1Q26.8 50 26.8 48.8Q26.8 47.2 26.4 46.2Q26 45.1 24.7 45.1Q23.7 45.1 23 45.7Q22.3 46.3 21.9 47.2Q21.5 48.1 21.3 49.3Q21.1 50.4 21.1 51.6Q21.1 53.2 21.5 54.3Q21.9 55.3 23.2 55.3ZM31.5 51Q31.5 49.8 31.9 48.5Q32.4 47.3 33.2 46.3Q34 45.3 35.1 44.7Q36.2 44.1 37.6 44.1Q39.2 44.1 40.3 44.8Q41.3 45.5 41.7 46.7Q42.2 47.9 42.2 49.3Q42.2 51.2 41.5 52.8Q40.8 54.4 39.4 55.4Q38 56.3 36.2 56.3Q34.6 56.3 33.5 55.6Q32.5 54.9 32 53.8Q31.5 52.6 31.5 51ZM36.1 55.3Q37.1 55.3 37.8 54.7Q38.5 54.2 38.9 53.2Q39.3 52.3 39.5 51.1Q39.7 50 39.7 48.8Q39.7 47.2 39.3 46.2Q38.9 45.1 37.6 45.1Q36.6 45.1 35.9 45.7Q35.2 46.3 34.8 47.2Q34.4 48.1 34.2 49.3Q34 50.4 34 51.6Q34 53.2 34.4 54.3Q34.8 55.3 36.1 55.3ZM47.9 56.4Q46.5 56.4 45.7 55.7Q44.9 55 44.6 53.9Q44.2 52.8 44.2 51.5Q44.2 50.1 44.7 48.7Q45.1 47.4 45.9 46.4Q46.7 45.3 47.8 44.7Q48.9 44.1 50.2 44.1Q51.3 44.1 52 44.3Q52.7 44.5 53.3 44.8L53.5 43.1L53.8 40.1Q53.8 40.1 53.8 40Q53.8 39.5 53.4 39.4Q53.1 39.2 52.6 39.1Q52.2 39 51.9 39Q51.6 38.9 51.6 38.6Q51.6 38.6 51.6 38.6Q51.6 38.5 51.6 38.5Q51.6 38.4 51.7 38.3Q51.8 38.2 51.8 38.1Q51.9 38 52 38Q52.8 37.9 53.6 37.9Q54.4 37.9 55 37.9Q55.7 37.9 56 37.9Q56.1 37.9 56.2 38Q56.4 38.1 56.3 38.4L54.1 54Q54.1 54.2 54.1 54.3Q54.1 54.5 54.3 54.7Q54.4 54.9 54.8 54.9Q55.1 54.9 55.4 54.8Q55.8 54.7 56 54.7Q56.1 54.7 56.2 54.7Q56.3 54.8 56.3 55Q56.3 55.2 56.2 55.3Q56.1 55.5 56 55.5Q55.2 55.8 54.4 56Q53.6 56.2 53.2 56.2Q52.5 56.2 52.2 55.9Q51.9 55.7 51.8 55.4Q51.7 55.1 51.7 54.9Q51.7 54.9 51.8 54.1Q51.3 54.9 50.6 55.4Q49.9 55.9 49.2 56.1Q48.5 56.4 47.9 56.4ZM48.6 55Q49.1 55 49.8 54.6Q50.5 54.3 51.1 53.7Q51.7 53.2 52 52.6L52.9 46.7Q52.7 46.3 52.3 45.9Q51.9 45.6 51.4 45.4Q50.9 45.2 50.3 45.2Q49.2 45.2 48.5 45.9Q47.8 46.5 47.4 47.5Q46.9 48.5 46.8 49.6Q46.6 50.8 46.6 51.7Q46.6 52.5 46.8 53.2Q46.9 54 47.4 54.5Q47.8 55 48.6 55ZM67.5 56.4Q66.1 56.4 65.3 55.7Q64.5 55 64.2 53.9Q63.8 52.8 63.8 51.5Q63.8 50.1 64.3 48.7Q64.7 47.4 65.5 46.4Q66.3 45.3 67.4 44.7Q68.5 44.1 69.8 44.1Q70.9 44.1 71.6 44.3Q72.3 44.5 72.8 44.8L73.1 43.1L73.4 40.1Q73.4 40.1 73.4 40Q73.4 39.5 73 39.4Q72.7 39.2 72.2 39.1Q71.7 39 71.5 39Q71.2 38.9 71.2 38.6Q71.2 38.6 71.2 38.6Q71.2 38.5 71.2 38.5Q71.2 38.4 71.3 38.3Q71.3 38.2 71.4 38.1Q71.5 38 71.6 38Q72.4 37.9 73.2 37.9Q74 37.9 74.6 37.9Q75.3 37.9 75.6 37.9Q75.7 37.9 75.8 38Q76 38.1 75.9 38.4L73.7 54Q73.7 54.2 73.7 54.3Q73.7 54.5 73.9 54.7Q74 54.9 74.4 54.9Q74.7 54.9 75 54.8Q75.4 54.7 75.6 54.7Q75.7 54.7 75.8 54.7Q75.9 54.8 75.9 55Q75.9 55.2 75.8 55.3Q75.7 55.5 75.6 55.5Q74.8 55.8 74 56Q73.2 56.2 72.8 56.2Q72.1 56.2 71.8 55.9Q71.5 55.7 71.4 55.4Q71.3 55.1 71.3 54.9Q71.3 54.9 71.4 54.1Q70.9 54.9 70.2 55.4Q69.5 55.9 68.8 56.1Q68.1 56.4 67.5 56.4ZM68.2 55Q68.7 55 69.4 54.6Q70.1 54.3 70.7 53.7Q71.3 53.2 71.6 52.6L72.5 46.7Q72.3 46.3 71.9 45.9Q71.5 45.6 71 45.4Q70.4 45.2 69.9 45.2Q68.8 45.2 68.1 45.9Q67.4 46.5 66.9 47.5Q66.5 48.5 66.4 49.6Q66.2 50.8 66.2 51.7Q66.2 52.5 66.4 53.2Q66.5 54 67 54.5Q67.4 55 68.2 55ZM80.9 56.4Q79.6 56.4 78.9 55.8Q78.2 55.3 77.8 54.4Q77.5 53.5 77.5 52.4Q77.5 51 78.1 49.5Q78.7 48 79.7 46.8Q80.7 45.6 82 44.9Q83.3 44.1 84.7 44.1Q85.8 44.1 86.3 44.4Q86.8 44.6 87.3 45Q87.6 44.8 88 44.6Q88.3 44.3 88.6 44.3Q88.7 44.3 88.8 44.4Q88.9 44.5 88.9 44.7L87.2 54Q87.2 54.2 87.2 54.3Q87.2 54.5 87.4 54.7Q87.5 54.9 87.9 54.9Q88.2 54.9 88.5 54.8Q88.9 54.7 89.1 54.7Q89.2 54.7 89.3 54.7Q89.4 54.8 89.4 55Q89.4 55.2 89.3 55.3Q89.2 55.4 89.1 55.5Q88.5 55.8 87.7 56Q87 56.2 86.3 56.2Q85.7 56.2 85.3 55.8Q84.9 55.4 84.9 54.7Q84.9 54.6 85 54.3Q85 54 85.1 53.5Q85.2 53.1 85.3 52.6Q85.3 52.2 85.4 51.8Q85.2 52.4 84.7 53.2Q84.3 53.9 83.7 54.7Q83.1 55.4 82.4 55.9Q81.7 56.4 80.9 56.4ZM81.5 54.7Q82 54.7 82.5 54.4Q83 54 83.5 53.3Q84 52.7 84.5 51.9Q84.9 51.2 85.3 50.4Q85.6 49.6 85.8 49L86.4 46.4Q86.2 45.9 85.8 45.6Q85.5 45.2 84.8 45.2Q83.6 45.2 82.7 45.9Q81.9 46.6 81.2 47.6Q80.6 48.7 80.3 49.9Q80 51.1 80 52.2Q80 53.5 80.4 54.1Q80.9 54.7 81.5 54.7ZM91.3 61.3Q90.4 61.3 90.1 60.9Q89.8 60.6 89.8 60.4Q89.8 59.8 90.3 59.5Q90.9 59.3 91.6 59.3Q92.5 59.3 93.1 59.2Q93.7 59.2 94.2 58.8Q94.6 58.4 95 58.1Q95.3 57.7 95.5 57.5Q95.8 57.2 96 56.8Q96.2 56.5 96.6 56.1Q96.1 56.1 95.7 56.1Q95.4 56.1 95.3 56Q95.1 55.9 95.1 55.6Q95.1 54.3 94.9 52.9Q94.8 51.5 94.5 50.3Q94.2 49 93.9 48Q93.6 46.9 93.2 46.2Q93.1 46 93 45.9Q92.9 45.8 92.7 45.8Q92.5 45.8 92.1 46.1Q91.8 46.4 91.7 46.6Q91.5 46.9 91.4 46.9Q91.2 46.9 91.1 46.7Q91 46.5 91 46.3Q91 46.2 91.1 46Q91.4 45.4 91.9 44.9Q92.4 44.5 92.9 44.3Q93.4 44.1 93.8 44.1Q94.4 44.1 94.8 44.4Q95.2 44.6 95.5 45.4Q95.9 46.2 96.1 47.3Q96.4 48.4 96.6 49.7Q96.8 51 96.9 52.3Q97 53.6 97.1 54.7Q97.1 54.9 97.1 55Q97.1 55.2 97.1 55.4Q97.6 54.7 98.1 53.9Q98.6 53.1 99.1 52.2Q99.5 51.4 99.9 50.5Q100.2 49.6 100.5 48.8Q100.7 47.9 100.7 47.2Q100.7 46.8 100.6 46.6Q100.6 46.3 100.6 46Q100.5 45.7 100.5 45.4Q100.5 44.7 100.9 44.4Q101.2 44.1 101.6 44.1Q102.2 44.1 102.5 44.4Q102.8 44.6 102.9 45Q103 45.4 103 45.9Q103 46.9 102.6 48.2Q102.1 49.4 101.3 50.9Q100.5 52.3 99.4 53.9Q98.3 55.5 97 57.2Q96.6 57.9 96 58.6Q95.4 59.3 94.7 59.9Q93.9 60.5 93.1 60.9Q92.3 61.3 91.3 61.3Z'/><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-grateful":"<path fill='#4a4038' stroke='none' d='M12.7 56.4Q11.1 56.4 9.7 55.9Q8.2 55.4 7.1 54.3Q5.9 53.3 5.3 51.6Q4.6 50 4.6 47.7Q4.6 45.2 5.6 43.3Q6.6 41.4 8.1 40.2Q9.6 38.9 11.5 38.2Q13.3 37.6 15 37.6Q16.6 37.6 17.7 37.8Q18.8 38 19.6 38.3Q20.3 38.5 20.7 38.7L20.2 42.7Q20.2 42.9 20 43.1Q19.7 43.2 19.5 43.2Q19.4 43.2 19.2 43.1Q19.1 43 19.1 42.9Q19 41.9 18.7 41.1Q18.4 40.3 17.8 39.8Q17.3 39.3 16.5 39.1Q15.8 38.8 14.8 38.8Q13.3 38.8 12.1 39.4Q11 39.9 10.1 40.8Q9.3 41.7 8.7 42.8Q8.2 44 7.9 45.3Q7.7 46.5 7.7 47.8Q7.7 50.2 8.4 51.9Q9.1 53.5 10.3 54.3Q11.4 55.2 12.7 55.2Q14 55.2 14.8 55Q15.6 54.7 16 54.4Q16.3 54.1 16.5 53.8L17 50Q17 49.5 16.6 49.3Q16.2 49.1 15.7 49.1Q15.2 49 14.8 49Q14.3 49 14.3 48.7Q14.3 48.5 14.4 48.2Q14.5 47.9 14.9 47.9H21.4Q21.6 47.9 21.6 48Q21.7 48.2 21.7 48.3Q21.8 48.9 21.2 49Q20.7 49 20.2 49.2Q19.7 49.4 19.7 49.8L19.1 54.4Q18.9 54.7 18.1 55.2Q17.2 55.6 15.8 56Q14.5 56.4 12.7 56.4ZM27.6 46.3Q27.8 46 28.2 45.5Q28.5 45 29 44.4Q29.6 43.9 30.2 43.5Q30.9 43.1 31.7 43.1Q32.8 43.1 33.3 43.7Q33.8 44.3 33.8 45.1Q33.8 45.6 33.6 46.2Q33.4 46.7 33 47.1Q32.5 47.5 31.8 47.5L30.8 45Q30.3 45 29.7 45.4Q29 45.9 28.4 46.5Q27.8 47.1 27.5 47.6L26.1 56H23.7L25.2 46.1Q25.3 45.9 25.3 45.8Q25.3 45.2 24.8 44.9Q24.4 44.7 23.9 44.7Q23.4 44.6 23.1 44.5Q22.9 44.4 22.9 44.2Q22.9 43.9 23 43.7Q23.1 43.5 23.3 43.5Q24.7 43.4 25.9 43.4Q27.1 43.3 27.6 43.3Q27.7 43.3 27.9 43.4Q28 43.5 28 43.7Q28 43.7 27.8 44.3Q27.7 44.9 27.6 46.3ZM38.4 56.4Q37.1 56.4 36.3 55.8Q35.5 55.3 35.1 54.3Q34.8 53.3 34.8 52.1Q34.8 50.5 35.4 49Q36 47.4 37.1 46Q38.2 44.7 39.6 43.9Q41 43.1 42.6 43.1Q43.7 43.1 44.2 43.4Q44.8 43.6 45.4 44.1Q45.7 43.9 46.1 43.6Q46.5 43.3 46.8 43.3Q46.9 43.3 47 43.4Q47.1 43.5 47.1 43.7L45.3 53.9Q45.3 54 45.3 54.1Q45.3 54.4 45.4 54.6Q45.6 54.8 46 54.8Q46.3 54.8 46.7 54.7Q47.1 54.6 47.3 54.6Q47.4 54.6 47.5 54.6Q47.6 54.7 47.6 54.9Q47.6 55.1 47.5 55.3Q47.5 55.4 47.3 55.5Q46.7 55.8 45.8 56Q45 56.2 44.3 56.2Q43.6 56.2 43.2 55.8Q42.8 55.4 42.8 54.6Q42.8 54.5 42.8 54.2Q42.9 53.8 43 53.3Q43.1 52.8 43.1 52.3Q43.2 51.8 43.3 51.5Q43.1 52.1 42.6 52.9Q42.1 53.8 41.5 54.6Q40.8 55.4 40 55.9Q39.2 56.4 38.4 56.4ZM39.1 54.6Q39.6 54.6 40.2 54.2Q40.7 53.8 41.3 53.1Q41.8 52.4 42.3 51.6Q42.8 50.8 43.2 49.9Q43.6 49.1 43.8 48.4L44.3 45.6Q44.1 45.1 43.8 44.7Q43.4 44.3 42.6 44.3Q41.4 44.3 40.4 45.1Q39.5 45.8 38.8 46.9Q38.1 48 37.8 49.3Q37.4 50.6 37.4 51.8Q37.4 53.3 37.9 54Q38.4 54.6 39.1 54.6ZM52.5 56.3Q52 56.3 51.5 56.1Q50.9 55.9 50.6 55.4Q50.2 54.9 50.2 54Q50.2 53.8 50.3 53.6Q50.3 53.4 50.3 53.2L51.8 44.7H50.4Q50.3 44.7 50.2 44.5Q50.2 44.3 50.2 44.2Q50.2 43.9 50.3 43.7Q50.4 43.6 50.5 43.5Q51.3 43.4 51.8 43.1Q52.4 42.8 52.9 42Q53.4 41.2 53.9 39.9Q54 39.7 54.1 39.7Q54.3 39.6 54.4 39.6H54.9Q55 39.6 55 39.7Q55.1 39.7 55.1 39.8L54.5 43.4H57.5Q57.7 43.4 57.7 43.5Q57.8 43.6 57.8 43.7Q57.8 43.9 57.6 44.3Q57.5 44.6 57.4 44.7H54.3L52.9 52.3Q52.9 52.6 52.9 52.8Q52.9 53.1 52.9 53.3Q52.9 54.2 53.2 54.5Q53.5 54.7 53.9 54.7Q54.4 54.7 54.9 54.5Q55.3 54.3 55.6 54.2Q55.9 54 56 54Q56.1 54 56.3 54.2Q56.4 54.4 56.4 54.6Q56.4 54.7 56.3 54.8Q55.9 55.3 55.2 55.6Q54.6 55.9 53.8 56.1Q53.1 56.3 52.5 56.3ZM69.2 45.8Q69.2 46.8 68.5 47.7Q67.9 48.5 66.8 49.1Q65.8 49.7 64.4 50.1Q63 50.6 61.5 50.8Q61.5 51 61.5 51.1Q61.5 51.3 61.5 51.4Q61.5 52.8 61.9 53.5Q62.2 54.3 62.7 54.7Q63.3 55 63.9 55Q65 55 65.9 54.6Q66.8 54.1 67.7 53.3Q67.7 53.2 67.8 53.1Q67.9 53.1 67.9 53.1Q68.1 53.2 68.2 53.3Q68.3 53.4 68.4 53.6Q68.4 53.6 68.5 53.6Q68.5 53.7 68.5 53.7Q68.5 53.7 68.4 53.8Q68.4 53.9 68.3 53.9Q67.5 55 66.3 55.7Q65.2 56.4 63.5 56.4Q61.2 56.4 60 54.9Q58.8 53.4 58.8 51Q58.8 49.3 59.4 47.9Q59.9 46.5 60.9 45.4Q61.9 44.3 63.1 43.7Q64.3 43.1 65.6 43.1Q67 43.1 67.8 43.6Q68.5 44 68.9 44.6Q69.2 45.2 69.2 45.8ZM65.5 44.2Q64.1 44.2 63 45.7Q61.8 47.2 61.6 49.9Q64.1 49.3 65.5 48.3Q66.8 47.2 66.8 45.4Q66.8 44.8 66.4 44.5Q66 44.2 65.5 44.2ZM69 61.6Q68.2 61.6 67.7 61.4Q67.3 61.2 67.1 60.8Q66.9 60.5 66.9 60.1Q66.9 59.3 67.4 59Q67.9 58.6 68.2 58.6Q68.3 58.6 68.3 58.6Q68.4 58.6 68.4 58.6L69.4 60.4Q69.9 60.3 70.4 60Q70.8 59.6 71.2 58.6Q71.6 57.6 71.8 55.7L73.2 44.7H71.4Q71.2 44.7 71.2 44.4Q71.1 44.2 71.1 44.1Q71.1 43.8 71.3 43.7Q71.4 43.6 71.5 43.5L73.4 43.4L73.5 42.4Q73.7 41.2 74.1 40Q74.4 38.9 75 38Q75.7 37.1 76.6 36.6Q77.4 36 78.7 36Q79.3 36 79.7 36.2Q80.1 36.5 80.3 36.8Q80.5 37.2 80.5 37.7Q80.5 38.2 80.3 38.5Q80 38.8 79.7 38.9Q79.3 39 79.1 39Q79 39 79 39L77.9 37.3Q77.5 37.3 77.2 37.6Q76.9 38 76.6 39Q76.2 40 76 41.9L75.8 43.4H78.7Q79 43.4 79 43.7Q79 43.9 78.9 44.3Q78.8 44.6 78.7 44.7H75.6L74.2 55.3Q74 56.9 73.4 58.3Q72.7 59.8 71.6 60.7Q70.5 61.6 69 61.6ZM83.8 56.4Q82.9 56.4 82.2 56.2Q81.5 55.9 81 55.4Q80.6 54.8 80.6 53.6Q80.6 53.2 80.6 52.7L81.7 45.6Q81.7 45.5 81.7 45.3Q81.7 44.9 81.5 44.8Q81.3 44.7 81 44.7Q80.7 44.7 80.4 44.7Q80.1 44.8 79.9 44.8Q79.6 44.8 79.6 44.4Q79.5 44.3 79.6 44.1Q79.7 43.9 79.9 43.9Q81.6 43.2 82.5 43.2Q83.3 43.2 83.6 43.5Q84 43.7 84.1 44.1Q84.2 44.4 84.2 44.7Q84.2 44.9 84.2 45.1Q84.2 45.2 84.2 45.2L83.1 52.9Q83.1 53.1 83 53.2Q83 53.3 83 53.5Q83 54 83.3 54.4Q83.6 54.8 84.5 54.8Q85.6 54.8 86.4 54.4Q87.2 53.9 87.8 53.4L89.2 43.4L91.3 43.4Q91.7 43.4 91.7 43.7L90.2 54.1Q90.2 54.4 90.3 54.6Q90.5 54.8 91 54.8Q91.2 54.8 91.6 54.7Q92 54.6 92.2 54.6Q92.3 54.6 92.4 54.6Q92.5 54.7 92.5 54.9Q92.5 55.1 92.5 55.3Q92.4 55.4 92.2 55.5Q91.3 55.8 90.5 56Q89.7 56.2 89.2 56.2Q88.5 56.2 88.2 55.9Q87.9 55.7 87.8 55.3Q87.7 55 87.7 54.7Q87.7 54.7 87.7 54.6Q87.7 54.6 87.7 54.5Q87.3 54.9 86.7 55.4Q86 55.8 85.3 56.1Q84.5 56.4 83.8 56.4ZM95 54.2Q95 53.9 95.2 53Q95.3 52 95.6 50.6Q95.8 49.2 96 47.6Q96.2 46 96.5 44.5Q96.7 42.9 96.9 41.6Q97.1 40.3 97.2 39.5Q97.4 38.7 97.4 38.6Q97.4 38.2 97 38Q96.7 37.9 96.3 37.8Q95.9 37.7 95.6 37.6Q95.3 37.5 95.3 37.1Q95.3 37 95.4 36.8Q95.5 36.5 95.7 36.5Q97 36.4 98.1 36.4Q99.2 36.3 99.8 36.3Q99.9 36.3 100 36.4Q100.1 36.5 100.1 36.7Q100.1 36.7 100 37.5Q99.9 38.2 99.7 39.4Q99.5 40.7 99.3 42.2Q99 43.7 98.8 45.4Q98.5 47 98.3 48.6Q98.1 50.1 97.9 51.4Q97.7 52.6 97.6 53.3Q97.5 54.1 97.5 54.1Q97.5 54.4 97.7 54.6Q97.8 54.8 98.2 54.8Q98.5 54.8 98.9 54.7Q99.3 54.6 99.5 54.6Q99.6 54.6 99.7 54.6Q99.8 54.7 99.8 54.9Q99.8 55.1 99.8 55.3Q99.7 55.4 99.5 55.5Q98.6 55.8 97.8 56Q97 56.2 96.5 56.2Q95.8 56.2 95.5 55.9Q95.1 55.7 95.1 55.3Q95 55 95 54.7Q95 54.5 95 54.3Q95 54.2 95 54.2Z'/><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-hope":"<path fill='#4a4038' stroke='none' d='M12.3 56Q12.1 56 11.9 55.7Q11.8 55.4 11.8 55.2Q11.8 54.9 11.9 54.7Q12.1 54.6 12.4 54.5Q13.2 54.5 14 54.3Q14.7 54 14.8 53.5L17.5 35.3Q17.5 34.7 17.2 34.4Q16.8 34.1 16.3 34Q15.8 33.9 15.3 33.9Q15 33.9 14.9 33.8Q14.8 33.7 14.8 33.5Q14.8 33.1 15 32.8Q15.2 32.4 15.5 32.4H23.7Q24 32.4 24.1 32.8Q24.2 33.1 24.2 33.3Q24.1 33.8 23.5 33.9Q22.7 34 21.9 34.2Q21.1 34.4 21 35L19.8 43.2H31.7L32.9 35.3Q32.9 34.7 32.5 34.4Q32.1 34.1 31.5 34Q31 33.9 30.5 33.9Q30.2 33.9 30.1 33.8Q30 33.7 30 33.5Q30 33.1 30.2 32.8Q30.4 32.4 30.7 32.4H39Q39.3 32.4 39.4 32.8Q39.5 33.1 39.5 33.3Q39.4 33.8 38.9 33.9Q38.1 34 37.2 34.2Q36.4 34.4 36.3 35L33.6 53.2Q33.6 53.8 34 54Q34.4 54.3 35 54.4Q35.5 54.5 36 54.5Q36.3 54.6 36.4 54.7Q36.6 54.8 36.5 55.2Q36.5 55.3 36.4 55.7Q36.2 56 35.9 56H27.5Q27.3 56 27.1 55.7Q27 55.4 27 55.2Q27 54.9 27.1 54.7Q27.3 54.6 27.6 54.5Q28.4 54.5 29.3 54.3Q30.1 54 30.2 53.5L31.5 44.6H19.6L18.3 53.2Q18.3 53.8 18.7 54Q19.1 54.3 19.6 54.4Q20.2 54.5 20.6 54.5Q21 54.6 21.1 54.7Q21.2 54.8 21.2 55.2Q21.1 55.3 21 55.7Q20.8 56 20.6 56ZM40.4 49Q40.4 47.2 41 45.4Q41.6 43.7 42.8 42.3Q43.9 40.8 45.5 40Q47.1 39.2 49.1 39.2Q51.4 39.2 52.8 40.1Q54.2 41.1 54.9 42.8Q55.6 44.5 55.6 46.6Q55.6 49.2 54.5 51.5Q53.5 53.8 51.6 55.1Q49.7 56.5 47 56.5Q44.8 56.5 43.3 55.5Q41.8 54.5 41.1 52.8Q40.4 51.1 40.4 49ZM46.9 55Q48.3 55 49.3 54.2Q50.3 53.4 50.9 52.1Q51.5 50.7 51.7 49.1Q52 47.4 52 45.8Q52 43.5 51.4 42.1Q50.9 40.6 49 40.6Q47.6 40.6 46.7 41.4Q45.7 42.2 45.1 43.5Q44.5 44.9 44.2 46.5Q44 48.1 44 49.8Q44 52.1 44.5 53.5Q45.1 55 46.9 55ZM56.2 63.1Q55.9 63.1 55.9 62.8Q55.8 62.6 55.8 62.4Q55.8 62.1 55.9 61.9Q56.1 61.8 56.4 61.8Q56.8 61.7 57.3 61.6Q57.8 61.5 58.2 61.3Q58.6 61 58.7 60.5L61.2 43.1Q61.2 43 61.2 42.9Q61.2 42.8 61.2 42.7Q61.2 41.9 60.8 41.6Q60.4 41.3 59.9 41.2Q59.4 41.1 59 41Q58.8 40.9 58.8 40.8Q58.7 40.7 58.7 40.3Q58.7 40.1 58.9 39.9Q59 39.6 59.2 39.6Q60.8 39.5 62.2 39.5Q63.5 39.4 64.2 39.4Q64.4 39.4 64.5 39.5Q64.6 39.6 64.6 39.9L64.3 42.6Q65 41.3 66 40.6Q66.9 39.9 67.9 39.5Q68.9 39.2 69.7 39.2Q71.7 39.2 72.9 40.1Q74 41 74.5 42.5Q74.9 43.9 74.9 45.7Q74.9 47.8 74.3 49.8Q73.7 51.7 72.6 53.2Q71.4 54.7 69.9 55.6Q68.3 56.5 66.4 56.5Q65.1 56.5 64.2 56.3Q63.2 56.1 62.5 55.8L62.3 57.8L61.7 60.7Q61.6 61.1 62.1 61.3Q62.5 61.5 63.2 61.6Q63.9 61.7 64.5 61.8Q65 61.8 65 62.2Q65 62.7 64.8 62.9Q64.6 63.1 64.3 63.1ZM66.4 54.9Q67.9 54.9 68.9 54Q69.9 53 70.5 51.5Q71.1 50.1 71.3 48.5Q71.5 46.8 71.5 45.5Q71.5 44.4 71.3 43.4Q71.1 42.4 70.5 41.8Q69.9 41.1 68.8 41.1Q68.1 41.1 67.2 41.6Q66.3 42.1 65.5 42.8Q64.7 43.5 64.2 44.3L62.9 53.4Q63.4 54.1 64.4 54.5Q65.3 54.9 66.4 54.9ZM91.7 42.7Q91.7 44 90.8 45.1Q90 46.1 88.6 46.9Q87.2 47.7 85.4 48.3Q83.6 48.9 81.7 49.2Q81.7 49.4 81.7 49.6Q81.7 49.8 81.7 50Q81.7 51.8 82.1 52.8Q82.6 53.8 83.3 54.3Q84 54.8 84.8 54.8Q86.3 54.8 87.4 54.2Q88.5 53.6 89.7 52.4Q89.8 52.3 89.9 52.3Q89.9 52.2 90.1 52.3Q90.2 52.4 90.4 52.5Q90.6 52.6 90.7 52.8Q90.7 52.9 90.7 52.9Q90.8 52.9 90.8 53Q90.8 53 90.7 53.1Q90.6 53.2 90.6 53.3Q89.5 54.7 88 55.6Q86.4 56.5 84.3 56.5Q81.3 56.5 79.7 54.6Q78.1 52.6 78.1 49.5Q78.1 47.3 78.8 45.4Q79.6 43.5 80.9 42.1Q82.1 40.7 83.7 39.9Q85.3 39.2 87 39.2Q88.8 39.2 89.8 39.7Q90.8 40.3 91.3 41.1Q91.7 41.9 91.7 42.7ZM86.9 40.5Q85.1 40.5 83.6 42.5Q82.1 44.4 81.8 48Q85.1 47.3 86.8 45.9Q88.6 44.5 88.6 42.1Q88.5 41.3 88 40.9Q87.5 40.5 86.9 40.5Z'/><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-rest":"<path fill='#4a4038' stroke='none' d='M20.6 56Q20.3 56 20.2 55.8Q20.1 55.5 20.1 55.3Q20.1 54.6 20.7 54.5Q21.5 54.5 22.2 54.2Q23 54 23.1 53.5L25.3 35.2Q25.4 34.6 25 34.4Q24.5 34.1 23.9 34.1Q23.4 34 22.9 33.9Q22.4 33.8 22.4 33.6Q22.4 33.2 22.6 32.8Q22.7 32.4 23.1 32.4H31.8Q35.2 32.4 37.1 33.2Q39 33.9 39.7 35.2Q40.5 36.5 40.5 38.3Q40.5 39.6 39.9 40.8Q39.3 42 38.3 43Q37.3 44 36.1 44.7Q34.9 45.3 33.7 45.4Q34.6 45.7 35.2 46.5Q35.8 47.2 36.3 48.2Q36.7 49.2 37.1 50.4Q37.5 51.5 38 52.5Q38.5 53.6 39.3 54Q40.1 54.5 41.1 54.5Q41.4 54.5 41.5 54.6Q41.6 54.7 41.6 55Q41.6 55 41.6 55.2Q41.5 55.5 41.4 55.7Q41.3 56 41 56H36.4Q36 56 35.6 55.7Q35.2 55.3 35 54.9Q34.6 54 34.3 52.8Q33.9 51.6 33.6 50.3Q33.2 49.1 32.8 48Q32.3 46.9 31.6 46.3Q30.9 45.6 29.9 45.6H27.4L26.5 53.1Q26.5 53.8 26.9 54Q27.4 54.3 28 54.4Q28.6 54.5 29 54.5Q29.6 54.6 29.6 54.9Q29.6 55 29.5 55.2Q29.5 55.5 29.4 55.7Q29.3 56 28.9 56ZM27.6 44.2H30.7Q32.7 44.2 34.1 43.5Q35.5 42.7 36.2 41.4Q36.9 40.2 36.9 38.5Q36.9 36.7 36.4 35.7Q35.9 34.7 34.6 34.3Q33.4 33.9 31.2 33.9H28.9ZM57.6 42.7Q57.6 44 56.7 45.1Q55.9 46.1 54.5 46.9Q53.1 47.7 51.3 48.3Q49.5 48.9 47.6 49.2Q47.6 49.4 47.6 49.6Q47.6 49.8 47.6 50Q47.6 51.8 48 52.8Q48.4 53.8 49.2 54.3Q49.9 54.8 50.7 54.8Q52.2 54.8 53.3 54.2Q54.4 53.6 55.6 52.4Q55.7 52.3 55.7 52.3Q55.8 52.2 55.9 52.3Q56.1 52.4 56.3 52.5Q56.4 52.6 56.6 52.8Q56.6 52.9 56.6 52.9Q56.6 52.9 56.6 53Q56.6 53 56.6 53.1Q56.5 53.2 56.5 53.3Q55.4 54.7 53.8 55.6Q52.3 56.5 50.2 56.5Q47.2 56.5 45.6 54.6Q44 52.6 44 49.5Q44 47.3 44.7 45.4Q45.5 43.5 46.7 42.1Q48 40.7 49.6 39.9Q51.2 39.2 52.9 39.2Q54.7 39.2 55.7 39.7Q56.7 40.3 57.1 41.1Q57.6 41.9 57.6 42.7ZM52.8 40.5Q50.9 40.5 49.5 42.5Q48 44.4 47.6 48Q50.9 47.3 52.7 45.9Q54.5 44.5 54.4 42.1Q54.4 41.3 53.9 40.9Q53.4 40.5 52.8 40.5ZM65.3 56.3Q63.6 56.3 62.3 56Q61 55.6 60.3 54.9Q59.6 54.1 59.6 53Q59.6 52.3 60.1 51.8Q60.5 51.3 61.3 51.3L63.8 54.5Q64.1 54.8 64.5 54.9Q64.9 55 65.6 55Q66.1 55 66.7 54.7Q67.3 54.4 67.8 53.9Q68.2 53.3 68.1 52.3Q68.1 51.5 67.6 50.9Q67.2 50.3 66.4 49.8Q65.7 49.2 64.8 48.7Q64 48.1 63.2 47.4Q62.3 46.6 61.8 45.6Q61.3 44.7 61.3 43.5Q61.3 42.2 61.9 41.3Q62.5 40.5 63.4 40Q64.4 39.5 65.3 39.4Q66.3 39.2 67 39.2Q69.6 39.2 70.8 40Q72 40.8 72.1 42Q72.1 42.5 71.8 42.9Q71.5 43.3 71.1 43.5Q70.7 43.7 70.4 43.7L68.1 40.9Q67.9 40.7 67.6 40.6Q67.3 40.5 66.9 40.5Q66.2 40.5 65.6 40.7Q64.9 40.9 64.5 41.4Q64 42 64.1 42.8Q64.1 43.8 64.9 44.6Q65.7 45.4 67 46.2Q68.1 46.8 69 47.6Q70 48.3 70.6 49.3Q71.2 50.2 71.2 51.4Q71.2 53.1 70.3 54.2Q69.4 55.3 68.1 55.8Q66.7 56.3 65.3 56.3ZM78.3 56.3Q77.6 56.3 76.9 56.1Q76.2 55.9 75.7 55.3Q75.3 54.6 75.3 53.4Q75.3 53.2 75.3 52.9Q75.3 52.6 75.4 52.3L77.3 41.2H75.5Q75.3 41.2 75.3 41Q75.2 40.7 75.2 40.5Q75.2 40.1 75.3 39.9Q75.5 39.7 75.7 39.7Q76.6 39.6 77.4 39.1Q78.1 38.7 78.8 37.7Q79.4 36.7 80.1 34.9Q80.2 34.7 80.4 34.6Q80.5 34.6 80.8 34.6H81.3Q81.5 34.6 81.6 34.6Q81.7 34.7 81.7 34.8L80.8 39.5H84.8Q85 39.5 85.1 39.6Q85.2 39.8 85.2 39.9Q85.2 40.2 85 40.7Q84.8 41.1 84.6 41.2H80.6L78.8 51.2Q78.8 51.5 78.7 51.8Q78.7 52.1 78.7 52.4Q78.7 53.7 79.2 54Q79.6 54.3 80.1 54.3Q80.8 54.3 81.4 54.1Q81.9 53.8 82.3 53.6Q82.8 53.4 82.9 53.4Q83 53.4 83.2 53.6Q83.3 53.9 83.3 54.1Q83.3 54.3 83.2 54.5Q82.6 55 81.8 55.4Q80.9 55.9 80 56.1Q79.1 56.3 78.3 56.3Z'/><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
};
// The width and height let a canvas draw the art too.
function journalStickerUrl(id){
 if(!Object.hasOwn(journalStickerArt,id))return journalArtUrl(id);
 return 'data:image/svg+xml,'+encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='104' height='104' viewBox='0 0 104 104' stroke='#59483f' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'>"+journalStickerArt[id]+"</svg>");
}
{
 const style=document.createElement('style');
 style.id='journalStickerArt';
 style.textContent=[...Object.keys(journalStickerArt),...journalPaintedStickers].map(id=>'[data-journal-sticker="'+id+'"]{--journal-sticker-image:url("'+journalStickerUrl(id)+'")}').join('\n');
 (document.getElementById('studioStyles')?.parentNode||document.head).append(style);
}
const journalStickerLabels=new Map(Object.values(journalStickerPacks).flat());
// A sticker pulled past 120px is marked as big. Others stay small on a wide page.
const journalStickerMin=44,journalStickerSmall=120,journalStickerMax=320;
// A new sticker starts large beside the writing, which wraps around it. An empty
// data-journal-wrap is that starting size; a number is a per-mille width the writer chose.
const journalStickerStart=ed=>Math.max(88,Math.min(journalStickerSmall,journalPaperWidth(ed)*.26));
const journalWraps=mark=>mark.hasAttribute('data-journal-wrap')&&!mark.dataset.journalPlacement;
function journalWrap(mark,value){
 const size=/^\d{2,3}$/.test(value||'')&&value>=50&&value<=900?String(Number(value)):'';
 mark.dataset.journalWrap=size;
 if(size)mark.style.setProperty('--journal-wrap','clamp('+journalStickerMin+'px, '+size/10+'cqw, '+journalStickerMax+'px)');
 else mark.style.removeProperty('--journal-wrap');
}
// An automatic-space sticker is an atomic element anchored to the writing, not extra text.
function journalFlowGeometry(value){
 const m=/^(left|center|right),(\d{2,3}),(\d{1,3}),(\d{1,4})$/.exec(value||'');
 if(!m)return null;
 const [side,size,angle,x]=[m[1],Number(m[2]),Number(m[3]),Number(m[4])];
 return size>=50&&size<=900&&angle<360&&x<=1000?{side,size,angle,x}:null;
}
function clearJournalFlow(mark){
 delete mark.dataset.journalFlow;
 for(const key of ['--journal-flow-size','--journal-flow-angle','--journal-flow-x','--journal-flow-bound'])mark.style.removeProperty(key);
}
function journalFlowSticker(mark,value){
 const g=journalFlowGeometry(value);if(!g)return false;
 clearJournalPlacement(mark);delete mark.dataset.journalMode;delete mark.dataset.journalWrap;
 mark.style.removeProperty('--journal-wrap');mark.dataset.journalFlow=value;
 const rad=g.angle*Math.PI/180,extent=Math.abs(Math.cos(rad))+Math.abs(Math.sin(rad));
 const size='clamp(44px,'+g.size/10+'cqw,320px)';
 mark.style.setProperty('--journal-flow-size',size);
 mark.style.setProperty('--journal-flow-bound','min(96cqw,calc('+size+' * '+extent.toFixed(5)+'))');
 mark.style.setProperty('--journal-flow-angle',g.angle+'deg');
 mark.style.setProperty('--journal-flow-x',g.x/1000);
 return true;
}
function journalHeaderRoom(ed){
 const paper=ed.closest('[data-journal-layout]');
 if(!paper)return 0;
 const head=Math.min(120,parseFloat(getComputedStyle(paper).borderTopWidth)||0);
 return ed.getBoundingClientRect().top-paper.getBoundingClientRect().top<=head+65?head:0;
}
function journalDragMode(mark){
 // Old absolute placements and decoration sets retain their previous behavior until
 // the writer explicitly chooses automatic spacing. New wrapped stickers default to auto.
 return mark.dataset.journalMode==='overlay'||(mark.dataset.journalPlacement&&!mark.dataset.journalHeader&&!mark.dataset.journalMode)?'overlay':'auto';
}
function journalDropSticker(mark,ed,x,y,g,mode){
 const height=ed.clientHeight,width=ed.clientWidth,head=journalHeaderRoom(ed);
 if(head>=40&&y<0){
  clearJournalFlow(mark);mark.removeAttribute('data-journal-wrap');mark.style.removeProperty('--journal-wrap');
  mark.dataset.journalHeader='';mark.dataset.journalMode=mode;
  return journalPlacement(mark,[Math.max(0,Math.min(1000,Math.round(x/width*1000))),Math.max(0,Math.min(1000,Math.round((y+head)/head*1000))),g.size,(g.angle+360)%360,g.ratio,g.layer].join(','));
 }
 delete mark.dataset.journalHeader;
 if(journalIsTape(mark)||mode==='overlay'&&y<height){clearJournalFlow(mark);mark.removeAttribute('data-journal-wrap');mark.style.removeProperty('--journal-wrap');mark.dataset.journalMode='overlay';return placeJournalDecoration(mark,ed,x,y,g)}
 // Find the closest real text line. This preserves the original formatting and
 // caret text, including a line broken by a narrow phone viewport.
 const area=ed.getBoundingClientRect(),pointY=area.top+y,pointX=area.left+x;
 const range=document.createRange(),walker=document.createTreeWalker(ed,NodeFilter.SHOW_TEXT);
 let best=null,bottom=-Infinity;
 for(let n;n=walker.nextNode();){
  if(!n.data.trim()||n.parentElement.closest(journalDecorSelector))continue;
  const words=/\S+/g;let match;
  while((match=words.exec(n.data))){
   range.setStart(n,match.index);range.setEnd(n,match.index+match[0].length);
   for(const rect of range.getClientRects()){
    bottom=Math.max(bottom,rect.bottom);
    const dy=pointY<rect.top?rect.top-pointY:pointY>rect.bottom?pointY-rect.bottom:0;
    const dx=Math.abs(pointX-rect.left),score=dy*10000+dx;
    if(!best||score<best.score)best={n,offset:match.index,score};
   }
  }
 }
 const relative=Math.max(0,Math.min(1000,Math.round(x/Math.max(1,width)*1000)));
 const atEnd=!best||pointY>bottom+8;
 let side=relative<360?'left':relative>640?'right':'center';
 // At the bottom, a block reserves a new line even when it is near either margin.
 if(atEnd)side='center';
 if(atEnd)ed.append(mark);
 else{range.setStart(best.n,best.offset);range.collapse(true);range.insertNode(mark)}
 return journalFlowSticker(mark,[side,g.size,(g.angle+360)%360,relative].join(','));
}
const journalTapeRatio=25000,journalTapeHeight=28;
const journalIsTape=mark=>/^tape-/.test(mark.dataset.journalSticker||'');
// The most text each memo holds without running over its edge.
const journalMemos={'memo-yellow':60,'memo-grid':60,'memo-check':60,tracing:60,torn:44,label:24,ticket:20,receipt:50,tag:36,dymo:10,date:12};
function journalMemoText(mark,text){
 const id=mark.dataset.journalSticker;
 if(!Object.hasOwn(journalMemos,id))return;
 const value=String(text||'').slice(0,journalMemos[id]);
 mark.dataset.journalNote=value.trim()?value:'';
 // A memo with writing keeps a readable size, so its size limits depend on the note.
 if(mark.dataset.journalPlacement)journalPlacement(mark,mark.dataset.journalPlacement);
 mark.setAttribute('aria-label',journalStickerLabels.get(id)+(value.trim()?': '+value:''));
}
function journalSticker(id,placement,source){
 if(!journalStickerLabels.has(id))return null;
 const mark=document.createElement('span');
 mark.dataset.journalSticker=id;
 mark.contentEditable='false';
 mark.setAttribute('role','img');
 mark.setAttribute('aria-label',journalStickerLabels.get(id));
 for(const marker of ['data-journal-big','data-journal-set','data-journal-header'])if(source?.hasAttribute(marker))mark.setAttribute(marker,'');
 if(source?.dataset.journalMode==='auto'||source?.dataset.journalMode==='overlay')mark.dataset.journalMode=source.dataset.journalMode;
 if(!journalPlacement(mark,placement)){
  delete mark.dataset.journalHeader;delete mark.dataset.journalMode;
  if(source?.dataset.journalFlow)journalFlowSticker(mark,source.dataset.journalFlow);
 }
 if(source&&journalWraps(source)&&!mark.dataset.journalFlow)journalWrap(mark,source.dataset.journalWrap);
 if(source?.hasAttribute('data-journal-note'))journalMemoText(mark,source.dataset.journalNote);
 return mark;
}
// cqw is relative to the paper's content box, excluding the editor padding.
function journalPaperWidth(ed){
 const css=getComputedStyle(ed);
 return Math.max(1,ed.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight));
}
function journalRelativeSize(pixels,ed){
 return Math.max(50,Math.min(900,Math.round(1000*pixels/journalPaperWidth(ed))));
}
// Inline stickers are one character tall, like an emoji, so only wrapped and floating ones resize.
function resizeJournalSticker(mark,ed,pixels){
 const flow=journalFlowGeometry(mark.dataset.journalFlow);
 if(flow){journalFlowSticker(mark,[flow.side,journalRelativeSize(Math.max(44,Math.min(320,pixels)),ed),flow.angle,flow.x].join(','));return}
 if(journalWraps(mark)){
  journalWrap(mark,String(journalRelativeSize(Math.max(journalStickerMin,Math.min(journalStickerMax,pixels)),ed)));
  return;
 }
 const g=journalGeometry(mark.dataset.journalPlacement);
 if(!g)return;
 if(journalIsTape(mark)&&g.ratio!==1000){
  // Pulling a tape makes it longer, not wider.
  const length=Math.max(60,Math.min(journalPaperWidth(ed)*.9,pixels)),ratio=Math.round(1000*length/(mark.offsetHeight||journalTapeHeight));
  journalPlacement(mark,[g.x,g.y,journalRelativeSize(length,ed),g.angle,Math.max(1001,Math.min(journalTapeRatio,ratio)),g.layer].join(','));
  return;
 }
 // A set piece the writer resizes becomes an ordinary sticker of their own.
 mark.removeAttribute('data-journal-set');
 const size=Math.max(journalStickerMin,Math.min(journalStickerMax,Math.round(pixels)));
 mark.toggleAttribute('data-journal-big',size>journalStickerSmall);
 journalPlacement(mark,[g.x,g.y,journalRelativeSize(size,ed),g.angle,1000,g.layer].join(','));
}
// Prefer the bottom right. A sticker against the paper edge needs an inward corner.
function positionStickerHandle(mark,ed,handle){
 const [cx,cy]=journalDecorationCenter(mark,ed);
 const placement=journalGeometry(mark.dataset.journalPlacement);
 const angle=placement?.angle||0;
 if(mark.hasAttribute('data-journal-stretch')){
  // A tape is pulled by whichever end has more room.
  const rad=angle*Math.PI/180,reach=mark.offsetWidth/2,room=side=>{
   const x=cx+side*reach*Math.cos(rad),y=cy+side*reach*Math.sin(rad);
   return Math.min(x,y,ed.clientWidth-x,ed.clientHeight-y);
  };
  const right=room(1)>=12||room(1)>=room(-1);
  Object.assign(handle.style,{left:right?'100%':'0',top:'50%',transform:'translate(-50%, -50%) rotate(-45deg)'});
  handle.dataset.turn=right?'0':'180';
  return;
 }
 const radius=mark.offsetWidth/Math.SQRT2;
 const clearance=22;
 let best=-Infinity;
 for(const turn of [0,90,270,180]){
  const rad=(angle+45+turn)*Math.PI/180;
  const x=cx+radius*Math.cos(rad),y=cy+radius*Math.sin(rad);
  const space=Math.min(x,y,ed.clientWidth-x,ed.clientHeight-y);
  if(space<=best)continue;
  best=space;
  handle.style.left=turn===0||turn===270?'100%':'0';
  handle.style.top=turn===0||turn===90?'100%':'0';
  handle.style.transform='translate(-50%, -50%) rotate('+turn+'deg)';
  handle.dataset.turn=String(turn);
  if(space>=clearance-.5)break;
 }
}
function journalGeometry(value){
 if(!/^\d{1,4},\d{1,4},\d{1,4},\d{1,3}(?:,\d{1,5},\d{1,2})?$/.test(value||''))return null;
 const [x,y,size,angle,ratio,layer]=value.split(',').map(Number);
 if(x>1000||y>1000||angle>=360)return null;
 if(ratio===undefined)return size>=journalStickerMin&&size<=journalStickerMax?{x,y,size,angle,ratio:1000,layer:1,legacy:true}:null;
 if(size<50||size>900||ratio<200||ratio>journalTapeRatio||layer<1||layer>33)return null;
 return {x,y,size,angle,ratio,layer,legacy:false};
}
// The smallest and largest length on screen, in pixels.
function journalLengthLimits(el){
 const note=el.hasAttribute('data-journal-note');
 return [note?144:0,el.hasAttribute('data-journal-photo')?220:el.hasAttribute('data-journal-stretch')?1200:el.hasAttribute('data-journal-set')?84:el.hasAttribute('data-journal-big')||note?journalStickerMax:journalStickerSmall];
}
function journalPlacement(el,value){
 const g=journalGeometry(value);const photo=el.hasAttribute('data-journal-photo'),tape=!photo&&journalIsTape(el);
 if(!g||(photo?g.legacy||g.ratio>5000:tape?g.ratio<1000:g.ratio!==1000))return false;
 clearJournalFlow(el);
 const stretch=tape&&g.ratio!==1000;el.toggleAttribute('data-journal-stretch',stretch);
 el.dataset.journalPlacement=value;
 const aspect=g.ratio/1000,w=Math.min(1,aspect),h=Math.min(1,1/aspect);
 const rad=g.angle*Math.PI/180,c=Math.abs(Math.cos(rad)),s=Math.abs(Math.sin(rad));
 const [least,limit]=journalLengthLimits(el);
 const header=el.hasAttribute('data-journal-header');
 const length=header?'min(72px, '+g.size/10+'cqw)':g.legacy?g.size+'px':'clamp('+least+'px, '+g.size/10+'cqw, '+limit+'px)';
 const product=n=>'calc('+length+' * '+Number(n.toFixed(6))+')';
 const axis=(n,edge)=>'clamp('+edge+', '+n/10+'%, calc(100% - '+edge+'))';
 Object.assign(el.style,{width:product(w),height:product(h),left:axis(g.x,product((w*c+h*s)/2)),
  top:header?'calc(-1 * var(--journal-header-room, 0px) + clamp('+product((w*s+h*c)/2)+', '+g.y/1000+' * var(--journal-header-room, 0px), var(--journal-header-room, 0px) - '+product((w*s+h*c)/2)+'))':axis(g.y,product((w*s+h*c)/2)),transform:'translate(-50%, -50%) rotate('+g.angle+'deg)',zIndex:String(g.layer)});
 if(stretch)el.style.height='clamp(18px, '+product(h)+', 44px)';
 el.style.setProperty('--journal-size',length);
 return true;
}
// Stickers keep the place they have in the editor. On a narrower page the writing can grow into the room they
// stand in: the page then gets longer below, and one placed on the writing itself goes behind the words.
function journalKeepClear(part){
 const marks=[...part.querySelectorAll('[data-journal-sticker][data-journal-placement]:not([data-journal-header]):not([data-journal-mode=overlay])')];
 if(!marks.length)return;
 part.style.removeProperty('min-height');for(const mark of marks)mark.classList.remove('journal-behind');
 const words=[],walk=document.createTreeWalker(part,NodeFilter.SHOW_TEXT),range=document.createRange();
 for(let text;text=walk.nextNode();)if(text.data.trim()&&!text.parentElement.closest('[data-journal-sticker]')){range.selectNodeContents(text);words.push(...range.getClientRects())}
 const over=mark=>{const box=mark.getBoundingClientRect();return words.filter(word=>word.left<box.right-2&&word.right>box.left+2&&word.top<box.bottom-2&&word.bottom>box.top+2)};
 const height=part.offsetHeight;let more=0;
 for(const mark of marks){
  const y=journalGeometry(mark.dataset.journalPlacement).y/1000;
  if(y<.5||!over(mark).length)continue;
  const box=mark.getBoundingClientRect(),foot=Math.max(...words.filter(word=>word.left<box.right&&word.right>box.left).map(word=>word.bottom));
  const room=(foot+4-box.top)/y;if(room<=Math.max(120,height*.3))more=Math.max(more,room);
 }
 if(more){
  part.style.minHeight=Math.ceil(height+more)+'px';
 }
 for(const mark of marks)mark.classList.toggle('journal-behind',over(mark).length>0);
}
function clearJournalPlacement(el){
 delete el.dataset.journalPlacement;delete el.dataset.journalHeader;
 el.removeAttribute('data-journal-stretch');el.removeAttribute('data-journal-set');el.removeAttribute('data-journal-big');
 for(const key of ['--journal-size','width','height','left','top','transform','z-index'])el.style.removeProperty(key);
 if(!el.getAttribute('style'))el.removeAttribute('style');
}
function journalDecorationGeometry(mark,ed){
 const existing=journalGeometry(mark.dataset.journalPlacement),flow=journalFlowGeometry(mark.dataset.journalFlow);
 if(flow)return {size:flow.size,angle:flow.angle,ratio:1000,layer:1};
 if(existing&&!existing.legacy)return existing;
 const photo=mark.hasAttribute('data-journal-photo');
 const ratio=photo?Math.round(1000*(mark.naturalWidth||1)/(mark.naturalHeight||1)):1000;
 // A sticker lifted out of the text starts at a size that is easy to see and hold.
 const size=photo?400:journalRelativeSize(existing||journalWraps(mark)?mark.offsetWidth:Math.max(mark.offsetWidth,journalStickerStart(ed)),ed);
 return {size,angle:existing?.angle||0,ratio:Math.max(200,Math.min(5000,ratio)),layer:existing?.layer||1};
}
function journalDecorationCenter(mark,ed){
 const box=mark.getBoundingClientRect(),area=ed.getBoundingClientRect();
 return [box.left+box.width/2-area.left-ed.clientLeft,box.top+box.height/2-area.top-ed.clientTop];
}
function placeJournalDecoration(mark,ed,x,y,g){
 const unit=n=>Math.max(0,Math.min(1000,Math.round(1000*n))),height=ed.clientHeight;
 const place=()=>journalPlacement(mark,[unit(x/Math.max(1,ed.clientWidth)),unit(y/Math.max(1,ed.clientHeight)),
  g.size,(g.angle+360)%360,g.ratio,g.layer].join(','));
 const placed=place();
 // The first free decoration gives the page more room, and its place is a share of that height.
 return ed.clientHeight===height?placed:place();
}
// Pictures in the writing move past whole lines, never into one. Blank lines are passed over.
const journalBlocks=/^(?:DIV|P|UL|OL|LI|BLOCKQUOTE|H[1-6]|PRE|TABLE)$/;
function journalLineSays(node){
 return !!node.textContent.trim()||node.nodeType===1&&(node.matches(journalDecorSelector)||!!node.querySelector(journalDecorSelector));
}
// Where the picture would go: the node it would stand before, null for the end, undefined when it is there already.
function journalPhotoTarget(mark,ed,up,all){
 let top=mark;while(top.parentNode!==ed)top=top.parentNode;
 const next=up?'previousSibling':'nextSibling';
 // Writing in the same line as the picture counts as the first line to pass.
 let passed=false,node=top;
 if(top!==mark){
  const range=document.createRange();range.selectNodeContents(top);
  if(up)range.setEndBefore(mark);else range.setStartAfter(mark);
  const part=range.cloneContents();passed=[...part.childNodes].some(journalLineSays);
 }
 while(node[next]&&(all||!passed)){
  node=node[next];
  let says=journalLineSays(node);
  // A line without its own block runs to the next break or block.
  if(!journalBlocks.test(node.nodeName))while(node[next]&&!journalBlocks.test(node[next].nodeName)){
   if(up?node[next].nodeName==='BR'&&says:node.nodeName==='BR')break;
   node=node[next];says||=journalLineSays(node);
  }
  passed||=says;
 }
 return passed?(up?node:node.nextSibling):undefined;
}
function moveJournalPhoto(mark,ed,up,all){
 const target=journalPhotoTarget(mark,ed,up,all);if(target===undefined)return;
 let home=mark.parentNode;ed.insertBefore(mark,target);
 // A line made only for the picture leaves with it.
 while(home!==ed&&!journalLineSays(home)){const parent=home.parentNode;home.remove();home=parent}
}
// Take blank lines off the end of an entry. Says whether there were any.
function trimJournalEnd(part){
 let cut=false;
 for(let last;last=part.lastChild;cut=true){
  if(journalLineSays(last)||last.nodeName==='IMG'||last.querySelector?.('img'))return journalBlocks.test(last.nodeName)&&trimJournalEnd(last)||cut;
  last.remove();
 }
 return cut;
}
// The same in the editor. Free decorations stay where they are on the paper, and one below the words keeps the page as it is.
function fitJournalPage(ed){
 if(!ed.textContent.trim())return false;
 const marks=[...ed.querySelectorAll('[data-journal-placement]')];
 if(marks.length){
  const range=document.createRange(),walk=document.createTreeWalker(ed,NodeFilter.SHOW_TEXT);let foot=0;
  for(let text;text=walk.nextNode();)if(text.data.trim()){range.selectNodeContents(text);foot=Math.max(foot,range.getBoundingClientRect().bottom)}
  if(marks.some(mark=>mark.getBoundingClientRect().bottom>foot))return false;
 }
 const places=marks.map(mark=>[mark,journalDecorationCenter(mark,ed),journalDecorationGeometry(mark,ed)]);
 if(!trimJournalEnd(ed))return false;
 for(const [mark,[x,y],g] of places)placeJournalDecoration(mark,ed,x,y,g);
 return true;
}
// Preserve relative stacking for all other objects. No dependency on the editor UI.
function reorderJournalDecoration(mark,ed,toFront){
 const others=[...ed.querySelectorAll('[data-journal-placement]')].filter(el=>el!==mark)
   .sort((a,b)=>journalDecorationGeometry(a,ed).layer-journalDecorationGeometry(b,ed).layer);
 const ordered=toFront?[...others,mark]:[mark,...others];
 for(const [i,item] of ordered.entries()){
  const g=journalDecorationGeometry(item,ed),prev=journalGeometry(item.dataset.journalPlacement);
  const layer=Math.min(33,i+1);
  if(prev)journalPlacement(item,[prev.x,prev.y,g.size,g.angle,g.ratio,layer].join(','));
  else placeJournalDecoration(item,ed,...journalDecorationCenter(item,ed),{...g,layer});
 }
}
// Pointer capture lets touch/mouse drag outside a mark without stealing text selections.
// The host chooses when to persist (only after a committed gesture).
// A mouse drags at once, and so does a finger on a sticker or the selected photo (owner request, December 31, 2026).
// On any other photo, which can fill the page, a finger must rest first, so an ordinary swipe still scrolls.
const journalLongPress=280;
function bindJournalDecorationDrag(ed,{enabled,select,change,before=()=>{},move=()=>{}}){
 let drag=null;
 function lift(){
  if(!drag)return;
  drag.ready=true;drag.mark.setAttribute('data-journal-dragging','');
  select(drag.mark);navigator.vibrate?.(12);
 }
 ed.addEventListener('pointerdown',e=>{
  const mark=e.target.closest(journalDecorSelector);
  // A set keeps its place in the writing, so a finger on it turns its photos.
  if(!mark||mark.hasAttribute('data-journal-photos')||!enabled()||!e.isPrimary||e.button!==0||drag)return;
  const corner=e.target.closest('.journal-sticker-resize')?.dataset.turn,touch=e.pointerType==='touch',wait=touch&&corner===undefined&&!mark.hasAttribute('data-journal-selected')&&!mark.hasAttribute('data-journal-sticker');
  if(!wait)e.preventDefault();
  const rect=mark.getBoundingClientRect();
  drag={id:e.pointerId,mark,x:e.clientX,y:e.clientY,dx:rect.left+rect.width/2-e.clientX,
   dy:rect.top+rect.height/2-e.clientY,original:mark.dataset.journalPlacement,wrap:mark.dataset.journalWrap,g:journalDecorationGeometry(mark,ed),
   minHeight:ed.style.minHeight,startWidth:journalFlowGeometry(mark.dataset.journalFlow)?Math.min(320,Math.max(44,journalFlowGeometry(mark.dataset.journalFlow).size/1000*journalPaperWidth(ed))):mark.offsetWidth,flow:mark.dataset.journalFlow,header:mark.hasAttribute('data-journal-header'),mode:journalDragMode(mark),corner,slack:touch?8:4,ready:!wait};
  if(wait)drag.timer=setTimeout(lift,journalLongPress);
  mark.setPointerCapture(e.pointerId);
 });
 ed.addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId||!enabled())return;
  const travel=Math.hypot(e.clientX-drag.x,e.clientY-drag.y);
  if(!drag.ready){if(travel>8){clearTimeout(drag.timer);drag=null}return}
  if(!drag.moved&&travel<drag.slack)return;
  if(!drag.moved){before();if(drag.corner===undefined)drag.mark.setAttribute('data-journal-dragging','')}
  drag.moved=true;
  if(drag.corner!==undefined){
   // Project movement onto the selected corner, including after rotation.
   const rad=(drag.g.angle+Number(drag.corner))*Math.PI/180,dx=e.clientX-drag.x,dy=e.clientY-drag.y;
   const delta=drag.mark.hasAttribute('data-journal-stretch')?2*(dx*Math.cos(rad)+dy*Math.sin(rad)):(dx+dy)*Math.cos(rad)+(dy-dx)*Math.sin(rad);
   resizeJournalSticker(drag.mark,ed,drag.startWidth+delta);move();
   return;
  }
  const area=ed.getBoundingClientRect();
  drag.target=[e.clientX+drag.dx-area.left-ed.clientLeft,e.clientY+drag.dy-area.top-ed.clientTop];
  if(drag.mark.dataset.journalSticker&&(!journalIsTape(drag.mark)||drag.header||drag.target[1]<0)&&(drag.mode==='auto'||drag.header||drag.mark.dataset.journalMode==='overlay'||drag.target[1]<0||drag.target[1]>ed.clientHeight)){
   // Keep the real text and its existing line breaks untouched until the drop.
   const [x,y]=drag.target;
   const [cx,cy]=journalDecorationCenter(drag.mark,ed);
   drag.mark.style.translate=((Number(drag.mark.dataset.journalDragX)||0)+x-cx)+'px '+((Number(drag.mark.dataset.journalDragY)||0)+y-cy)+'px';
   const [tx,ty]=drag.mark.style.translate.split(' ').map(parseFloat);
   drag.mark.dataset.journalDragX=tx;drag.mark.dataset.journalDragY=ty;
  }else placeJournalDecoration(drag.mark,ed,...drag.target,drag.g);
  if(drag.mark.dataset.journalSticker&&drag.target[1]+drag.mark.offsetHeight/2>ed.clientHeight){
   ed.style.minHeight=Math.ceil(drag.target[1]+drag.mark.offsetHeight/2+12)+'px';
  }
  move();
 });
 ed.addEventListener('touchmove',e=>{if(drag?.ready)e.preventDefault()},{passive:false});
 ed.addEventListener('contextmenu',e=>{if(drag&&e.target.closest(journalDecorSelector))e.preventDefault()});
 function finish(e){
  if(drag?.id!==e.pointerId)return;
  const {mark,moved,original,wrap,flow,header,mode,corner,target,g,minHeight}=drag;clearTimeout(drag.timer);mark.removeAttribute('data-journal-dragging');drag=null;
  mark.style.removeProperty('translate');ed.style.minHeight=minHeight;delete mark.dataset.journalDragX;delete mark.dataset.journalDragY;
  if(e.type==='pointerup'&&enabled()){
   if(moved&&corner===undefined&&target&&mark.dataset.journalSticker&&(!journalIsTape(mark)||header||target[1]<0)&&(mode==='auto'||header||mark.dataset.journalMode==='overlay'||target[1]<0||target[1]>ed.clientHeight))
    journalDropSticker(mark,ed,...target,g,mode);
   select(mark);
   if(moved&&(target||mark.dataset.journalPlacement!==original||mark.dataset.journalWrap!==wrap||mark.dataset.journalFlow!==flow))change();
  }else if(moved){
   if(flow)journalFlowSticker(mark,flow);
   else if(original){if(header)mark.dataset.journalHeader='';journalPlacement(mark,original);}
   else{clearJournalPlacement(mark);if(wrap!==undefined)journalWrap(mark,wrap)}
  }
 }
 for(const event of ['pointerup','pointercancel','lostpointercapture'])ed.addEventListener(event,finish);
 ed.addEventListener('keydown',e=>{
  const mark=e.target.closest(journalDecorSelector),delta={ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,-10],ArrowDown:[0,10]}[e.key];
  if(!mark||mark.hasAttribute('data-journal-photos')||!delta||!enabled())return;
  e.preventDefault();
  const [x,y]=journalDecorationCenter(mark,ed);before();
  const g=journalDecorationGeometry(mark,ed);
  if(mark.dataset.journalSticker&&!journalIsTape(mark)&&(journalDragMode(mark)==='auto'||mark.hasAttribute('data-journal-header')))journalDropSticker(mark,ed,x+delta[0],y+delta[1],g,journalDragMode(mark));
  else placeJournalDecoration(mark,ed,x+delta[0],y+delta[1],g);
  select(mark);change();
 });
}
