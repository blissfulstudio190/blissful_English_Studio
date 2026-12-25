// Journal decoration geometry. No Studio identity, booking, API or storage dependencies.
// Legacy v1 (x,y,pixels,angle) remains readable. V2 uses per-mille paper coordinates,
// long-edge per-mille width, angle, aspect ratio (width/height * 1000), layer.
const journalDecorSelector='[data-journal-photo],[data-journal-sticker]';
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
 static:[['bear','곰'],['rabbit','토끼'],['cat','고양이'],['flower','꽃'],['tea','티타임'],['heart','하트']],
 motion:[['bounce','폴짝 토끼'],['wave','손 흔드는 곰'],['love','두근두근'],['sparkle','반짝 꽃'],['dance','춤추는 고양이'],['sleep','따뜻한 차']]
};
const journalStickerCategories=[['watercolor','수채화'],['vintage','빈티지'],['tape','테이프'],['memo','메모지'],['words','글자'],['stamp','스탬프'],['goods','소품'],['daily','일상'],['nature','자연'],['food','카페'],['static','캐릭터'],['motion','움직임']];
// Painted and paper artwork made by scripts/paint-journal-*.py. Fetched only when shown.
const journalArtUrl=name=>'/static/journal/art/'+name+'.webp?v=1';
const journalPaintedStickers=['wc-poppy','wc-lavender','wc-eucalyptus','wc-fern','wc-moon','wc-wash','ticket','receipt','newsprint','doily','tag','postage',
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
 "word-thanks":"<text x='52' y='56' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='23' fill='#4a4038' stroke='none'>Thank you</text><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-goodday":"<text x='52' y='56' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='24' fill='#4a4038' stroke='none'>Good day</text><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-grateful":"<text x='52' y='56' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='26' fill='#4a4038' stroke='none'>Grateful</text><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-hope":"<text x='52' y='56' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='34' fill='#4a4038' stroke='none'>Hope</text><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
 "word-rest":"<text x='52' y='56' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='34' fill='#4a4038' stroke='none'>Rest</text><path d='M22 68q30-5 60 0' fill='none' stroke='#b9a58a' stroke-width='1.500'/>",
};
{
 const style=document.createElement('style');
 style.id='journalStickerArt';
 style.textContent=Object.entries(journalStickerArt).map(([id,art])=>{
  const svg="<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 104 104' stroke='#59483f' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'>"+art+"</svg>";
  return '[data-journal-sticker="'+id+'"]{--journal-sticker-image:url("data:image/svg+xml,'+encodeURIComponent(svg)+'")}';
 }).concat(journalPaintedStickers.map(id=>'[data-journal-sticker="'+id+'"]{--journal-sticker-image:url("'+journalArtUrl(id)+'")}')).join('\n');
 document.head.append(style);
}
const journalStickerLabels=new Map(Object.values(journalStickerPacks).flat());
// A sticker pulled past 120px is marked as big. Others stay small on a wide page.
const journalStickerMin=44,journalStickerSmall=120,journalStickerMax=320;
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
 for(const marker of ['data-journal-big','data-journal-set'])if(source?.hasAttribute(marker))mark.setAttribute(marker,'');
 journalPlacement(mark,placement);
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
// Inline stickers are one character tall, like an emoji, so only floating ones resize.
function resizeJournalSticker(mark,ed,pixels){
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
 const clearance=placement?22:12;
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
function journalPlacement(el,value){
 const g=journalGeometry(value);const photo=el.hasAttribute('data-journal-photo'),tape=!photo&&journalIsTape(el);
 if(!g||(photo?g.legacy||g.ratio>5000:tape?g.ratio<1000:g.ratio!==1000))return false;
 const stretch=tape&&g.ratio!==1000;el.toggleAttribute('data-journal-stretch',stretch);
 el.dataset.journalPlacement=value;
 const aspect=g.ratio/1000,w=Math.min(1,aspect),h=Math.min(1,1/aspect);
 const rad=g.angle*Math.PI/180,c=Math.abs(Math.cos(rad)),s=Math.abs(Math.sin(rad));
 const limit=photo?220:stretch?1200:el.hasAttribute('data-journal-set')?84:el.hasAttribute('data-journal-big')||el.hasAttribute('data-journal-note')?journalStickerMax:journalStickerSmall;
 const least=el.hasAttribute('data-journal-note')?144:0;
 const length=g.legacy?g.size+'px':'clamp('+least+'px, '+g.size/10+'cqw, '+limit+'px)';
 const product=n=>'calc('+length+' * '+Number(n.toFixed(6))+')';
 const axis=(n,edge)=>'clamp('+edge+', '+n/10+'%, calc(100% - '+edge+'))';
 Object.assign(el.style,{width:product(w),height:product(h),left:axis(g.x,product((w*c+h*s)/2)),
  top:axis(g.y,product((w*s+h*c)/2)),transform:'translate(-50%, -50%) rotate('+g.angle+'deg)',zIndex:String(g.layer)});
 if(stretch)el.style.height='clamp(18px, '+product(h)+', 44px)';
 el.style.setProperty('--journal-size',length);
 return true;
}
function clearJournalPlacement(el){
 delete el.dataset.journalPlacement;
 el.removeAttribute('data-journal-stretch');el.removeAttribute('data-journal-set');el.removeAttribute('data-journal-big');
 for(const key of ['--journal-size','width','height','left','top','transform','z-index'])el.style.removeProperty(key);
 if(!el.getAttribute('style'))el.removeAttribute('style');
}
function journalDecorationGeometry(mark,ed){
 const existing=journalGeometry(mark.dataset.journalPlacement);
 if(existing&&!existing.legacy)return existing;
 const photo=mark.hasAttribute('data-journal-photo');
 const ratio=photo?Math.round(1000*(mark.naturalWidth||1)/(mark.naturalHeight||1)):1000;
 // A sticker lifted out of the text starts at a size that is easy to see and hold.
 const size=photo?400:journalRelativeSize(Math.max(mark.offsetWidth,journalStickerMin),ed);
 return {size,angle:existing?.angle||0,ratio:Math.max(200,Math.min(5000,ratio)),layer:existing?.layer||1};
}
function journalDecorationCenter(mark,ed){
 const box=mark.getBoundingClientRect(),area=ed.getBoundingClientRect();
 return [box.left+box.width/2-area.left-ed.clientLeft,box.top+box.height/2-area.top-ed.clientTop];
}
function placeJournalDecoration(mark,ed,x,y,g){
 const unit=n=>Math.max(0,Math.min(1000,Math.round(1000*n)));
 return journalPlacement(mark,[unit(x/Math.max(1,ed.clientWidth)),unit(y/Math.max(1,ed.clientHeight)),
  g.size,(g.angle+360)%360,g.ratio,g.layer].join(','));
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
// A mouse drags at once. A finger must rest on the mark first, so an ordinary swipe
// that happens to start on a sticker still scrolls the page.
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
  if(!mark||!enabled()||!e.isPrimary||e.button!==0||drag)return;
  const corner=e.target.closest('.journal-sticker-resize')?.dataset.turn,wait=e.pointerType==='touch'&&corner===undefined;
  if(!wait)e.preventDefault();
  const rect=mark.getBoundingClientRect();
  drag={id:e.pointerId,mark,x:e.clientX,y:e.clientY,dx:rect.left+rect.width/2-e.clientX,
   dy:rect.top+rect.height/2-e.clientY,original:mark.dataset.journalPlacement,g:journalDecorationGeometry(mark,ed),
   startWidth:mark.offsetWidth,corner,ready:!wait};
  if(wait)drag.timer=setTimeout(lift,journalLongPress);
  mark.setPointerCapture(e.pointerId);
 });
 ed.addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId||!enabled())return;
  const travel=Math.hypot(e.clientX-drag.x,e.clientY-drag.y);
  if(!drag.ready){if(travel>8){clearTimeout(drag.timer);drag=null}return}
  if(!drag.moved&&travel<4)return;
  if(!drag.moved)before();
  drag.moved=true;
  if(drag.corner!==undefined){
   // Project movement onto the selected corner, including after rotation.
   const rad=(drag.g.angle+Number(drag.corner))*Math.PI/180,dx=e.clientX-drag.x,dy=e.clientY-drag.y;
   const delta=drag.mark.hasAttribute('data-journal-stretch')?2*(dx*Math.cos(rad)+dy*Math.sin(rad)):(dx+dy)*Math.cos(rad)+(dy-dx)*Math.sin(rad);
   resizeJournalSticker(drag.mark,ed,drag.startWidth+delta);move();
   return;
  }
  const area=ed.getBoundingClientRect();
  placeJournalDecoration(drag.mark,ed,e.clientX+drag.dx-area.left-ed.clientLeft,
   e.clientY+drag.dy-area.top-ed.clientTop,drag.g);move();
 });
 ed.addEventListener('touchmove',e=>{if(drag?.ready)e.preventDefault()},{passive:false});
 ed.addEventListener('contextmenu',e=>{if(drag&&e.target.closest(journalDecorSelector))e.preventDefault()});
 function finish(e){
  if(drag?.id!==e.pointerId)return;
  const {mark,moved,original}=drag;clearTimeout(drag.timer);mark.removeAttribute('data-journal-dragging');drag=null;
  if(e.type==='pointerup'&&enabled()){
   select(mark);
   if(moved&&mark.dataset.journalPlacement!==original)change();
  }else if(moved){
   if(original)journalPlacement(mark,original);
   else clearJournalPlacement(mark);
  }
 }
 for(const event of ['pointerup','pointercancel','lostpointercapture'])ed.addEventListener(event,finish);
 ed.addEventListener('keydown',e=>{
  const mark=e.target.closest(journalDecorSelector),delta={ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,-10],ArrowDown:[0,10]}[e.key];
  if(!mark||!delta||!enabled())return;
  e.preventDefault();
  const [x,y]=journalDecorationCenter(mark,ed);before();
  placeJournalDecoration(mark,ed,x+delta[0],y+delta[1],journalDecorationGeometry(mark,ed));select(mark);change();
 });
}
