// Journal decoration geometry. No Studio identity, booking, API or storage dependencies.
// Legacy v1 (x,y,pixels,angle) remains readable. V2 uses per-mille paper coordinates,
// long-edge per-mille width, angle, aspect ratio (width/height * 1000), layer.
const journalDecorSelector='[data-journal-photo],[data-journal-sticker]';
const journalStickerPacks={
 static:[['bear','포근한 곰'],['rabbit','토끼'],['cat','고양이'],['flower','꽃'],['tea','티타임'],['heart','하트']],
 motion:[['bounce','폴짝 토끼'],['wave','손 흔드는 곰'],['love','두근두근'],['sparkle','반짝 꽃'],['dance','춤추는 고양이'],['sleep','따뜻한 차']],
 nature:[['leaf','잎사귀'],['tulip','튤립'],['daisy','데이지'],['clover','네잎클로버'],['mushroom','버섯'],['tree','작은 나무']],
 weather:[['sun','햇살'],['cloud','구름'],['umbrella','우산'],['snowman','눈사람'],['rainbow','무지개'],['moon','달밤']],
 food:[['coffee','아이스커피'],['cake','딸기 케이크'],['toast','식빵'],['strawberry','딸기'],['icecream','아이스크림'],['cookie','쿠키']],
 daily:[['book','책'],['pencil','연필'],['camera','카메라'],['headphones','음악 시간'],['gift','선물'],['letter','편지']],
 tape:[['tape-lavender','라벤더 테이프'],['tape-sage','세이지 테이프'],['tape-peach','체크 테이프'],['ribbon','리본'],['clip','클립'],['star','별']],
 words:[['word-thanks','Thank you'],['word-goodday','Good day'],['word-grateful','Grateful'],['word-yay','Yay!'],['word-hope','Hope'],['word-rest','Rest']],
 memo:[['memo-yellow','노란 메모지'],['memo-pink','하트 메모지'],['memo-grid','모눈 메모지'],['label','라벨'],['torn','찢은 종이'],['bubble','말풍선']],
 stamp:[['postage','우표'],['postmark','소인'],['wax','실링 왁스'],['check','체크'],['bookmark','책갈피'],['doodle','낙서 별']]
};
const journalStickerCategories=[['static','일반'],['motion','움직임'],['nature','자연'],['weather','날씨'],['food','간식'],['daily','일상'],['tape','테이프'],['words','글자'],['memo','메모지'],['stamp','스탬프']];
// Original line art, 104 units square. Ids stay in step with JOURNAL_STICKERS on the server.
const journalStickerArt={
 "bear":"<g fill='#d9b48a'><circle cx='26' cy='27' r='12'/><circle cx='78' cy='27' r='12'/></g><g fill='#f1d4b4' stroke='none'><circle cx='26' cy='27' r='5.5'/><circle cx='78' cy='27' r='5.5'/></g><path fill='#d9b48a' d='M52 18C78 18 91 34 91 53C91 74 75 86 52 86S13 74 13 53C13 34 26 18 52 18Z'/><ellipse cx='52' cy='64' rx='15' ry='11' fill='#fbeedd' stroke='none'/><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#59483f' stroke='none' d='M47 58h10q-1 6-5 6t-5-6Z'/><path fill='none' d='M52 64v3M45 68q3.500 4 7 0q3.500 4 7 0'/>",
 "rabbit":"<path fill='#fbf1f2' d='M36 40C24 22 24 5 33 5S46 20 46 38ZM68 40C80 22 80 5 71 5S58 20 58 38Z'/><path fill='#f4bcc6' stroke='none' d='M37 33C31 21 31 12 34 12S41 21 42 32ZM67 33C73 21 73 12 70 12S63 21 62 32Z'/><path fill='#fbf1f2' d='M52 33C76 33 89 45 89 62C89 80 74 91 52 91S15 80 15 62C15 45 28 33 52 33Z'/><g transform='translate(0 7)'><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#e58f9d' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M52 63v3M46 67q3 4 6 0q3 4 6 0'/></g>",
 "cat":"<path fill='#f4c99c' d='M20 46L19 13Q32 16 41 26Q52 23 63 26Q72 16 85 13L84 46C94 68 80 87 52 87S10 68 20 46Z'/><path fill='#f4b6b0' stroke='none' d='M25 32L25 21Q31 23 35 28ZM79 32L79 21Q73 23 69 28Z'/><path fill='none' stroke='#d99a62' stroke-width='3.500' d='M52 27v10M43 29v6M61 29v6'/><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#59483f' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M45 65q3.500 5 7 0q3.500 5 7 0M8 56l12 2M8 67l12-2M96 56l-12 2M96 67l-12-2'/>",
 "flower":"<g fill='#f0b4c6'><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(0 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(60 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(120 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(180 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(240 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(300 52 52)'/></g><circle cx='52' cy='52' r='20' fill='#f9d98a'/><g transform='translate(15.600 14) scale(.7 .7)'><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g></g><path d='M46 58q6 6 12 0' fill='none'/>",
 "tea":"<path fill='none' stroke='#b69ad8' stroke-width='3.500' d='M36 28q-6-7 0-13t0-11M54 28q-6-7 0-13t0-11'/><path fill='none' stroke-width='5' d='M76 46h6a12 12 0 0 1 0 24h-9'/><path fill='#e8dff5' d='M12 38H78V62Q78 88 54 88H36Q12 88 12 62Z'/><ellipse cx='45' cy='38' rx='33' ry='7' fill='#b98663'/><g transform='translate(-7 10)'><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path d='M47 59q5 5 10 0' fill='none'/></g><path fill='none' d='M18 95H74'/>",
 "heart":"<path fill='#f2a0b0' d='M52 91C18 70 8 52 11 35C14 16 38 11 52 31C66 11 90 16 93 35C96 52 86 70 52 91Z'/><path fill='none' stroke='#fbdbe1' stroke-width='5' d='M22 36q2-10 11-11'/><g transform='translate(0 -3)'><g fill='#59483f' stroke='none'><circle cx='41' cy='51' r='3.2'/><circle cx='63' cy='51' r='3.2'/></g><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path d='M46 59q6 7 12 0' fill='none'/></g>",
 "bounce":"<path fill='#fbf1f2' d='M36 40C24 22 24 5 33 5S46 20 46 38ZM68 40C80 22 80 5 71 5S58 20 58 38Z'/><path fill='#f4bcc6' stroke='none' d='M37 33C31 21 31 12 34 12S41 21 42 32ZM67 33C73 21 73 12 70 12S63 21 62 32Z'/><path fill='#fbf1f2' d='M52 33C76 33 89 45 89 62C89 80 74 91 52 91S15 80 15 62C15 45 28 33 52 33Z'/><g transform='translate(0 7)'><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#e58f9d' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M52 63v3M46 67q3 4 6 0q3 4 6 0'/></g><path fill='none' stroke='#b69ad8' d='M32 99h40M8 84q-4 5 0 10M96 84q4 5 0 10'/>",
 "wave":"<g fill='#d9b48a'><circle cx='26' cy='27' r='12'/><circle cx='78' cy='27' r='12'/></g><g fill='#f1d4b4' stroke='none'><circle cx='26' cy='27' r='5.5'/><circle cx='78' cy='27' r='5.5'/></g><path fill='#d9b48a' d='M52 18C78 18 91 34 91 53C91 74 75 86 52 86S13 74 13 53C13 34 26 18 52 18Z'/><ellipse cx='52' cy='64' rx='15' ry='11' fill='#fbeedd' stroke='none'/><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#59483f' stroke='none' d='M47 58h10q-1 6-5 6t-5-6Z'/><path fill='none' d='M52 64v3M45 68q3.500 4 7 0q3.500 4 7 0'/><ellipse cx='88' cy='78' rx='9' ry='12' fill='#d9b48a' transform='rotate(24 88 78)'/>",
 "love":"<path fill='#f2a0b0' d='M52 91C18 70 8 52 11 35C14 16 38 11 52 31C66 11 90 16 93 35C96 52 86 70 52 91Z'/><path fill='none' stroke='#fbdbe1' stroke-width='5' d='M22 36q2-10 11-11'/><g transform='translate(0 -3)'><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path d='M46 59q6 7 12 0' fill='none'/></g><path fill='#f7c6cf' d='M86 18c-9-6-8-14-3-14q3 0 3 3q0-3 3-3c5 0 6 8-3 14Z'/>",
 "sparkle":"<g fill='#f0b4c6'><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(0 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(60 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(120 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(180 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(240 52 52)'/><ellipse cx='52' cy='23' rx='14' ry='18' transform='rotate(300 52 52)'/></g><circle cx='52' cy='52' r='20' fill='#f9d98a'/><g transform='translate(15.600 14) scale(.7 .7)'><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g></g><path d='M46 58q6 6 12 0' fill='none'/><path fill='#f9d67c' stroke='none' d='M88 4l3 9l9 3l-9 3l-3 9l-3-9l-9-3l9-3ZM14 74l2 7l7 2l-7 2l-2 7l-2-7l-7-2l7-2Z'/>",
 "dance":"<path fill='#f4c99c' d='M20 46L19 13Q32 16 41 26Q52 23 63 26Q72 16 85 13L84 46C94 68 80 87 52 87S10 68 20 46Z'/><path fill='#f4b6b0' stroke='none' d='M25 32L25 21Q31 23 35 28ZM79 32L79 21Q73 23 69 28Z'/><path fill='none' stroke='#d99a62' stroke-width='3.500' d='M52 27v10M43 29v6M61 29v6'/><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path fill='#59483f' stroke='none' d='M48 58h8q-1 5-4 5t-4-5Z'/><path fill='none' d='M45 65q3.500 5 7 0q3.500 5 7 0M8 56l12 2M8 67l12-2M96 56l-12 2M96 67l-12-2'/><path fill='none' stroke='#8d78b4' d='M88 9v-7l9-1v7M85 10a2 2 0 1 0 3-1M94 9a2 2 0 1 0 3-1'/>",
 "sleep":"<path fill='none' stroke='#b69ad8' stroke-width='3.500' d='M36 28q-6-7 0-13t0-11M54 28q-6-7 0-13t0-11'/><path fill='none' stroke-width='5' d='M76 46h6a12 12 0 0 1 0 24h-9'/><path fill='#e8dff5' d='M12 38H78V62Q78 88 54 88H36Q12 88 12 62Z'/><ellipse cx='45' cy='38' rx='33' ry='7' fill='#b98663'/><g transform='translate(-7 10)'><path fill='none' d='M36 52q5-6 10 0M58 52q5-6 10 0'/><g fill='#eda7a0' stroke='none' opacity='.85'><ellipse cx='32' cy='60' rx='5.5' ry='3.8'/><ellipse cx='72' cy='60' rx='5.5' ry='3.8'/></g><path d='M47 59q5 5 10 0' fill='none'/></g><path fill='none' d='M18 95H74'/><path fill='none' stroke='#8d78b4' d='M72 12h9l-9 10h9M86 4h6l-6 7h6'/>",
 "memo-yellow":"<path fill='#fbe9a6' stroke='none' d='M10 12H94V74L74 94H10Z'/><path fill='#efd57c' stroke='none' d='M94 74H74V94Z'/><path fill='none' stroke='#dcbf62' d='M22 34H82M22 50H82M22 66H70'/>",
 "memo-pink":"<path fill='#fbdbe2' stroke='none' d='M10 12H94V94H10Z'/><path fill='#ee9fb0' stroke='none' d='M52 40C40 30 44 18 52 26C60 18 64 30 52 40Z'/><path fill='none' stroke='#eab3c0' d='M22 54H82M22 68H82M22 82H60'/>",
 "memo-grid":"<path fill='#fff' stroke='#cbd6e4' d='M10 12H94V94H10Z'/><path fill='none' stroke='#d5e0ed' stroke-width='1.5' d='M24 12V94M38 12V94M52 12V94M66 12V94M80 12V94M10 26H94M10 40H94M10 54H94M10 68H94M10 82H94'/><path fill='#cdbce8' stroke='none' opacity='.8' d='M34 4H70V20H34Z'/>",
 "label":"<path fill='#fffaf0' d='M8 32H96V74H8Z'/><path fill='none' stroke='#b69ad8' stroke-width='1.5' d='M14 38H90V68H14Z'/><path fill='none' stroke='#cdbce8' d='M26 53H78'/>",
 "torn":"<path fill='#efe1ca' stroke='#d8c4a4' d='M6 30L20 26L34 31L50 25L68 30L84 26L98 31L95 48L98 70L86 76L70 72L54 78L38 73L22 78L8 72L10 52Z'/><path fill='none' stroke='#cbb48f' d='M22 44H82M22 58H70'/>",
 "bubble":"<path fill='#fff' d='M52 14C80 14 94 28 94 46S78 78 52 78Q46 78 40 77L22 92L26 71C14 65 10 56 10 46C10 28 26 14 52 14Z'/>",
 "postage":"<path fill='#fff' stroke='#8d78b4' stroke-dasharray='1 6' stroke-width='5' d='M16 10H88V94H16Z'/><path fill='#e2ecdc' stroke='none' d='M24 18H80V86H24Z'/><path fill='#f2a7b5' stroke='none' d='M52 58C36 46 40 32 52 40C64 32 68 46 52 58Z'/><path fill='none' stroke='#7f9d72' d='M52 58V78M52 70Q42 70 40 62M52 72Q62 72 64 64'/>",
 "postmark":"<g fill='none' stroke='#5f6f8c'><circle cx='42' cy='52' r='30'/><circle cx='42' cy='52' r='20'/><path d='M66 38Q76 32 84 38T100 38M71 48Q79 42 86 48T100 48M71 58Q79 52 86 58T100 58M66 68Q76 62 84 68T100 68M42 42V62M32 52H52'/></g>",
 "wax":"<path fill='#b7566a' stroke='#8f3f52' d='M52 10Q66 6 74 18Q92 20 90 38Q100 52 90 66Q92 84 74 86Q64 98 52 92Q38 98 30 86Q12 84 14 66Q4 52 14 38Q12 20 30 18Q38 6 52 10Z'/><circle cx='52' cy='51' r='25' fill='#c66b7e' stroke='#8f3f52'/><path fill='none' stroke='#f3cdd5' d='M52 66C34 54 38 38 52 47C66 38 70 54 52 66Z'/>",
 "check":"<rect x='16' y='16' width='72' height='72' rx='14' fill='#fff'/><path fill='none' stroke='#6f9562' stroke-width='9' d='M30 54L46 70L78 32'/>",
 "bookmark":"<path fill='#cdbce8' d='M32 8H72V94L52 78L32 94Z'/><path fill='#f9d67c' d='M52 26L57 37L69 38L60 46L63 58L52 52L41 58L44 46L35 38L47 37Z'/>",
 "doodle":"<g fill='none' stroke='#8d78b4'><path d='M50 12L62 44L94 44L68 62L78 92L51 73L24 92L34 62L10 44L40 43Z'/><path d='M84 12V26M77 19H91M14 14V24M9 19H19'/></g>",
 "leaf":"<path fill='#a9c39a' d='M22 84C18 40 44 16 86 18C90 62 66 88 22 84Z'/><path fill='none' d='M22 84L66 38M42 64V46M54 52V34M42 64H60'/>",
 "tulip":"<path fill='none' d='M52 52V94'/><path fill='#9dbb8d' d='M52 90C34 88 26 76 26 64C42 66 50 76 52 90C54 76 64 68 78 68C76 80 68 90 52 90Z'/><path fill='#f2a7b5' d='M30 18L42 28L52 14L62 28L74 18C80 44 70 56 52 56S24 44 30 18Z'/>",
 "daisy":"<g fill='#fffdf6'><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(0 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(45 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(90 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(135 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(180 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(225 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(270 52 52)'/><ellipse cx='52' cy='25' rx='10' ry='17' transform='rotate(315 52 52)'/></g><circle cx='52' cy='52' r='15' fill='#f6cf72'/><g fill='#59483f'><circle cx='47' cy='50' r='2.5'/><circle cx='57' cy='50' r='2.5'/></g><path d='M47 54q5 5 10 0' fill='none'/>",
 "clover":"<path fill='none' d='M54 56Q58 80 72 92'/><g fill='#9cc48c'><path d='M52 52C30 48 28 24 42 22Q50 22 52 30Q54 22 62 22C76 24 74 48 52 52Z' transform='rotate(45 52 52)'/><path d='M52 52C30 48 28 24 42 22Q50 22 52 30Q54 22 62 22C76 24 74 48 52 52Z' transform='rotate(135 52 52)'/><path d='M52 52C30 48 28 24 42 22Q50 22 52 30Q54 22 62 22C76 24 74 48 52 52Z' transform='rotate(225 52 52)'/><path d='M52 52C30 48 28 24 42 22Q50 22 52 30Q54 22 62 22C76 24 74 48 52 52Z' transform='rotate(315 52 52)'/></g>",
 "mushroom":"<path fill='#fff4e4' d='M40 54H64L68 86Q52 96 36 86Z'/><path fill='#e58b86' d='M14 56C14 10 90 10 90 56Q52 68 14 56Z'/><g fill='#fff4e4'><circle cx='36' cy='38' r='7'/><circle cx='62' cy='30' r='6'/><circle cx='74' cy='48' r='5'/></g><g fill='#59483f'><circle cx='45' cy='74' r='2.5'/><circle cx='59' cy='74' r='2.5'/></g><path d='M47 78q5 5 10 0' fill='none'/>",
 "tree":"<path fill='#b98f68' d='M46 66H58V94H46Z'/><path fill='#a8c69a' d='M52 8L80 44H68L88 72H16L36 44H24Z'/>",
 "sun":"<g fill='none'><path d='M52 8V18' transform='rotate(0 52 52)'/><path d='M52 8V18' transform='rotate(45 52 52)'/><path d='M52 8V18' transform='rotate(90 52 52)'/><path d='M52 8V18' transform='rotate(135 52 52)'/><path d='M52 8V18' transform='rotate(180 52 52)'/><path d='M52 8V18' transform='rotate(225 52 52)'/><path d='M52 8V18' transform='rotate(270 52 52)'/><path d='M52 8V18' transform='rotate(315 52 52)'/></g><circle cx='52' cy='52' r='25' fill='#f9d67c'/><g fill='#59483f'><circle cx='42' cy='49' r='2.5'/><circle cx='62' cy='49' r='2.5'/></g><path d='M47 53q5 5 10 0' fill='none'/>",
 "cloud":"<path fill='#e4eefa' d='M28 80C8 80 8 54 26 52C26 28 58 22 66 42C88 38 100 76 74 80Z'/><g fill='#59483f'><circle cx='42' cy='60' r='2.5'/><circle cx='62' cy='60' r='2.5'/></g><path d='M47 64q5 5 10 0' fill='none'/>",
 "umbrella":"<path fill='none' d='M52 50V84Q52 94 62 94T72 86'/><path fill='#c9b6e4' d='M12 54C14 10 90 10 92 54Q82 44 72 54Q62 44 52 54Q42 44 32 54Q22 44 12 54Z'/><path fill='none' d='M52 21V12'/>",
 "snowman":"<circle cx='52' cy='72' r='24' fill='#fbfdff'/><circle cx='52' cy='36' r='18' fill='#fbfdff'/><path fill='#d98f94' d='M34 48Q52 58 70 48L72 56Q52 66 32 56Z'/><path fill='#e8a05e' d='M52 38L64 42L52 43Z'/><g fill='#59483f'><circle cx='45' cy='33' r='2'/><circle cx='59' cy='33' r='2'/><circle cx='52' cy='70' r='2'/><circle cx='52' cy='80' r='2'/></g>",
 "rainbow":"<g fill='none' stroke-width='9'><path stroke='#efa3a3' d='M14 74A38 38 0 0 1 90 74'/><path stroke='#f5d489' d='M23 74A29 29 0 0 1 81 74'/><path stroke='#a9cfa4' d='M32 74A20 20 0 0 1 72 74'/></g><g fill='#fff'><path d='M8 84Q6 70 20 72Q30 64 36 76Q42 86 30 86H14Z'/><path d='M68 84Q66 72 78 72Q90 64 96 76Q100 86 90 86H74Z'/></g>",
 "moon":"<path fill='#f8dc94' d='M66 12A42 42 0 1 0 92 68A34 34 0 0 1 66 12Z'/><path fill='#fbeec4' d='M82 24L85 32L93 35L85 38L82 46L79 38L71 35L79 32Z'/><g fill='#59483f'><circle cx='31' cy='58' r='2.5'/><circle cx='45' cy='58' r='2.5'/></g><path d='M33 62q5 5 10 0' fill='none'/>",
 "coffee":"<path fill='#f8efe4' d='M28 30H76L70 94H34Z'/><path fill='#b98663' d='M31 50H73L70 92H34Z'/><path fill='#d9c3ec' d='M24 22H80V32H24Z'/><path fill='none' d='M56 22L62 6'/><g fill='#59483f'><circle cx='44' cy='68' r='2.5'/><circle cx='60' cy='68' r='2.5'/></g><path d='M47 72q5 5 10 0' fill='none'/>",
 "cake":"<path fill='#fff3e3' d='M14 50L82 34Q92 40 92 50V84H14Z'/><path fill='#f3b2bd' d='M14 62H92V70H14Z'/><path fill='none' d='M14 50H92'/><path fill='#e4717c' d='M52 14Q68 14 66 28Q60 42 54 40Q42 34 44 22Q46 14 52 14Z'/><path fill='#9dbb8d' d='M46 16L54 6L62 14Z'/>",
 "toast":"<path fill='#e2b27c' d='M22 48C6 34 20 14 52 14S98 34 82 48V88H22Z'/><path fill='#fdebcb' d='M31 46C18 34 32 23 52 23S86 34 73 46V79H31Z'/><g fill='#59483f'><circle cx='42' cy='52' r='2.5'/><circle cx='62' cy='52' r='2.5'/></g><path d='M47 56q5 5 10 0' fill='none'/>",
 "strawberry":"<path fill='#ec8088' d='M52 94C26 78 14 50 24 34Q52 24 80 34C90 50 78 78 52 94Z'/><path fill='#9dbb8d' d='M52 36L30 38L38 26L28 16L46 20L52 8L58 20L76 16L66 26L74 38Z'/><g fill='#fff0c9' stroke='none'><circle cx='36' cy='50' r='2.5'/><circle cx='68' cy='50' r='2.5'/><circle cx='42' cy='72' r='2.5'/><circle cx='62' cy='72' r='2.5'/></g><g fill='#59483f'><circle cx='42' cy='57' r='2.5'/><circle cx='62' cy='57' r='2.5'/></g><path d='M47 61q5 5 10 0' fill='none'/>",
 "icecream":"<path fill='#e7b77f' d='M32 52H72L52 98Z'/><path fill='none' d='M40 54L60 80M64 54L46 78'/><path fill='#f7c6d2' d='M24 50C20 8 84 8 80 50Q72 60 64 50Q58 62 52 50Q44 62 40 50Q32 60 24 50Z'/><g fill='#59483f'><circle cx='42' cy='34' r='2.5'/><circle cx='62' cy='34' r='2.5'/></g><path d='M47 38q5 5 10 0' fill='none'/>",
 "cookie":"<circle cx='52' cy='52' r='38' fill='#ddab74'/><g fill='#8a5a3c' stroke='none'><circle cx='34' cy='34' r='5'/><circle cx='64' cy='26' r='4'/><circle cx='76' cy='48' r='5'/><circle cx='30' cy='66' r='4'/><circle cx='64' cy='76' r='5'/></g><g fill='#59483f'><circle cx='42' cy='50' r='2.5'/><circle cx='62' cy='50' r='2.5'/></g><path d='M47 54q5 5 10 0' fill='none'/>",
 "book":"<path fill='#fffaf0' d='M52 28Q34 16 12 22V80Q34 74 52 86Q70 74 92 80V22Q70 16 52 28Z'/><path fill='none' d='M52 28V86M22 36Q34 34 42 40M22 50Q34 48 42 54M82 36Q70 34 62 40M82 50Q70 48 62 54'/>",
 "pencil":"<path fill='#f6d27c' d='M24 66L70 20L86 36L40 82Z'/><path fill='#fdebcb' d='M24 66L16 90L40 82Z'/><path fill='#eda3ad' d='M70 20L78 12Q86 8 92 14T94 28L86 36Z'/><path fill='none' d='M32 74L78 28'/>",
 "camera":"<path fill='#d6c8ea' d='M12 36Q12 30 18 30H34L40 20H64L70 30H86Q92 30 92 36V80Q92 86 86 86H18Q12 86 12 80Z'/><circle cx='52' cy='57' r='19' fill='#fff'/><circle cx='52' cy='57' r='10' fill='#a9c6de'/><circle cx='80' cy='41' r='3' fill='#f6cf72'/>",
 "headphones":"<path fill='none' stroke-width='5' d='M18 64V52A34 34 0 0 1 86 52V64'/><rect x='10' y='56' width='20' height='32' rx='9' fill='#b9cfae'/><rect x='74' y='56' width='20' height='32' rx='9' fill='#b9cfae'/><path fill='#59483f' d='M48 78V56L64 52V74'/><circle cx='43' cy='78' r='5' fill='#59483f'/><circle cx='59' cy='74' r='5' fill='#59483f'/>",
 "gift":"<path fill='#f6c9d2' d='M18 48H86V92H18Z'/><path fill='#fbe3e7' d='M12 34H92V50H12Z'/><path fill='#b69ad8' d='M45 34H59V92H45ZM52 34C30 34 26 12 40 12Q50 14 52 34C54 14 64 12 68 14C80 16 74 34 52 34Z'/>",
 "letter":"<path fill='#fff6e8' d='M10 26H94V82H10Z'/><path fill='none' d='M10 82L42 54M94 82L62 54'/><path fill='#fdeedd' d='M10 26L52 62L94 26Z'/><path fill='#e4717c' d='M52 68C38 58 42 46 52 54C62 46 66 58 52 68Z'/>",
 "tape-lavender":"<path fill='#cdbce8' stroke='none' d='M4 40L8 36L4 32H100L96 36L100 40L96 46L100 52L96 58L100 64L96 68L100 72H4L8 68L4 64L8 58L4 52L8 46Z'/><g fill='#fff' stroke='none'><circle cx='20' cy='44' r='4'/><circle cx='36' cy='60' r='4'/><circle cx='52' cy='44' r='4'/><circle cx='68' cy='60' r='4'/><circle cx='84' cy='44' r='4'/></g>",
 "tape-sage":"<path fill='#bdd0b2' stroke='none' d='M4 32H100L96 40L100 48L96 56L100 64L96 72H4L8 64L4 56L8 48L4 40Z'/><path fill='none' stroke='#fff' d='M16 34V70M28 34V70M40 34V70M52 34V70M64 34V70M76 34V70M88 34V70'/>",
 "tape-peach":"<path fill='#f8d4bf' stroke='none' d='M4 32H100L96 40L100 48L96 56L100 64L96 72H4L8 64L4 56L8 48L4 40Z'/><path fill='none' stroke='#eeb092' stroke-width='5' d='M8 44H96M8 60H96M20 32V72M40 32V72M60 32V72M80 32V72' opacity='.6'/>",
 "ribbon":"<path fill='#eeb0bd' d='M46 46C20 20 8 30 12 50S24 74 46 54ZM58 46C84 20 96 30 92 50S80 74 58 54Z'/><path fill='#f6c9d2' d='M46 56L30 92L42 86L50 60ZM58 56L74 92L62 86L54 60Z'/><rect x='43' y='42' width='18' height='18' rx='6' fill='#e28fa0'/>",
 "clip":"<path fill='none' stroke='#8d78b4' stroke-width='5' d='M66 34V74Q66 90 52 90T38 74V28Q38 14 50 14T62 28V70Q62 78 53 78T46 70V36'/>",
 "star":"<path fill='#f9d67c' d='M52 10L64 38L94 41L71 61L78 91L52 75L26 91L33 61L10 41L40 38Z'/><g fill='#59483f'><circle cx='44' cy='50' r='2.5'/><circle cx='60' cy='50' r='2.5'/></g><path d='M47 54q5 5 10 0' fill='none'/>",
 "word-thanks":"<rect x='3' y='28' width='98' height='48' rx='24' fill='#fbe3e7'/><text x='52' y='58' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='19' fill='#4a3c56' stroke='none'>Thank you</text>",
 "word-goodday":"<rect x='3' y='28' width='98' height='48' rx='8' fill='#fdf0c8'/><text x='52' y='58' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='20' fill='#4a3c56' stroke='none'>Good day</text>",
 "word-grateful":"<rect x='3' y='28' width='98' height='48' rx='24' fill='#e2ecdc'/><text x='52' y='59' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='22' fill='#4a3c56' stroke='none'>Grateful</text>",
 "word-yay":"<rect x='3' y='28' width='98' height='48' rx='8' fill='#e6dcf7'/><text x='52' y='61' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='28' fill='#4a3c56' stroke='none'>Yay!</text>",
 "word-hope":"<rect x='3' y='28' width='98' height='48' rx='24' fill='#dbe9f6'/><text x='52' y='61' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='28' fill='#4a3c56' stroke='none'>Hope</text>",
 "word-rest":"<rect x='3' y='28' width='98' height='48' rx='8' fill='#f8e2d3'/><text x='52' y='61' text-anchor='middle' font-family='Georgia,serif' font-style='italic' font-size='28' fill='#4a3c56' stroke='none'>Rest</text>",
};
{
 const style=document.createElement('style');
 style.id='journalStickerArt';
 style.textContent=Object.entries(journalStickerArt).map(([id,art])=>{
  const svg="<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 104 104' stroke='#59483f' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'>"+art+"</svg>";
  const rule=(selector,image)=>selector+'{--journal-sticker-image:url("data:image/svg+xml,'+encodeURIComponent(image)+'")}';
  const mark='[data-journal-sticker="'+id+'"]';
  // The printed lines of a blank memo make way for the student's own words.
  const written=/^(memo-yellow|memo-pink|label|torn)$/.test(id)?rule(mark+'[data-journal-note]:not([data-journal-note=""])',svg.replace(/<path [^>]*><\/svg>$|<path [^>]*\/><\/svg>$/,'</svg>')):'';
  return rule(mark,svg)+written;
 }).join('\n');
 document.head.append(style);
}
const journalStickerLabels=new Map(Object.values(journalStickerPacks).flat());
// A sticker pulled past 120px is marked as big. Others stay small on a wide page.
const journalStickerMin=44,journalStickerSmall=120,journalStickerMax=320;
const journalTapeRatio=25000,journalTapeHeight=28;
const journalIsTape=mark=>/^tape-/.test(mark.dataset.journalSticker||'');
// The most text each memo holds without running over its edge.
const journalMemos={'memo-yellow':60,'memo-pink':36,'memo-grid':60,label:24,torn:44,bubble:36};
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
