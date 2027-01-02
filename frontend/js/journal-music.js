// The waveform is the normalized RMS of 76 equal windows from each recording.
// streams: Spotify snapshot in static/journal/credits.csv. commons: the
// Wikimedia directory for a verified title + ISRC match, never a user URL.
const journalTracks={
  spring:{genre:'classical',title:'Spring · Allegro',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 봄',replacement:'springfull',seconds:45,wave:'5cdb8dba8ba962335467658654bdfcbcdbcc7a78234676777778967566654457665754356531'},
  winter:{genre:'classical',title:'Winter · Largo',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 겨울',replacement:'winterfull',seconds:45,wave:'13ce9cccaca9886abbaaadb9bc8897ccbdfcdface98bba7eeacfb8aaa889a68a987ce9aa9773'},
  variation1:{genre:'classical',title:'Goldberg Variation 1',artist:'Bach · Shelley Katz',mood:'바흐 피아노',replacement:'variation1full',seconds:45,wave:'169d88b8b6ba77b8ca6cdc8bc898887ab68a9adfac988acaaad8bb7a8ca788ab97bbc8786631'},
  variation25:{genre:'classical',title:'Goldberg Variation 25',artist:'Bach · Shelley Katz',mood:'바흐 피아노',replacement:'variation25full',seconds:45,wave:'49895c87883535678c8c47554545def6c43223579a959583656aaa84426465757a5b9e7e8541'},
  rain:{genre:'rainy',title:'Window Rain',mood:'빗소리',seconds:21,wave:'ea966a4629c88474330fa96562529c88474451ea966a5529c89474330fa96573629c88474551'},
  acoustic:{genre:'acoustic',title:'Cedar Strings',mood:'어쿠스틱',seconds:17,wave:'fba758353ae99676440eb97573539d99675340fca758353aea9676440eb97573539d99675340'},
  grace:{genre:'worship',title:'Quiet Grace',mood:'묵상',seconds:25,wave:'e9957a362ad88474440fa9556162ac88373440f9957a462ad88474440fa9556262ac88374440'},
  morning:{genre:'happy',title:'Morning Light',mood:'산뜻한 아침',seconds:15,wave:'fb97583629d9a585461fba7583529e9a585440fba7584629d9a586561fba8583529e9a585440'},
  breeze:{genre:'calm',title:'Soft Breeze',mood:'편안한 오후',seconds:18,wave:'fb97572629d99574340fa97572529d89474340fb97573629d99574340fa97573529d99474340'},
  moonlight:{genre:'calm',title:'Moonlight',mood:'잔잔한 밤',seconds:24,wave:'e98546252ac88373440fa9646252ac88373440e98546252ac88374440fa9646252ac88374440'},
  lasttram:{genre:'jazz',title:'Last Tram',seconds:20,wave:'fa65bcaa9aa996da667fa88ac787aa897db767e977ac89aba996c9699e985ab799bb996db767'},
  blueink:{genre:'jazz',title:'Blue Ink',seconds:24,wave:'f887bc7a8a8859b9867e875bc7a8aa994d96a9f886bd7b9ba895d96a8e875bb6b9aa959c8448'},
  palmlane:{genre:'bossaNova',title:'Palm Lane',seconds:18,wave:'e89bcbbb9aba9dc9ac9f99bcbb9abbaacc8887f99adcc9aba99cc9ab8f99acbbbabb97ec8a99'},
  tangerine:{genre:'bossaNova',title:'Tangerine Bay',seconds:21,wave:'e98cdcc9bccb8ec89b9e88bcbbaaab94dc99bae98bcba9abba9db8ab9f99bcbbaaab97eb8a99'},
  nightbus:{genre:'lofi',title:'Night Bus',seconds:26,wave:'e748a5e84dc77999a42e74795d83cb636ca932f785b9ca5db67aa9b52f885b8aa5db68aa9c64'},
  postcards:{genre:'lofi',title:'Faded Postcards',seconds:24,wave:'e756d9bb9b9636daca4d7b7a8ab6ca746dab84f75a96c76bb888b8ba5e897c9cb8dba97daa40'},
  smallhours:{genre:'piano',title:'Small Hours',seconds:25,wave:'eb9b87ba8bc9a999b87dab9898a8ba776c9765f9c8898b9ba9c8b8ba6e8c9aa8a8bb9ba97766'},
  glassriver:{genre:'piano',title:'Glass River',seconds:22,wave:'fab99a9a9cbab9b8765d9a8988b9aa89988a96eab99a9b9da8a987a76e998aa9a8ca9a889b88'},
  lilac:{genre:'classical',title:'Lilac Waltz',seconds:19,wave:'eac999cd9cc9ac88e86f9bbbacf9ba8bd99e84facccabdacbaccc8ea7e9bddacc8cb8bc78d74'},
  starlit:{genre:'classical',title:'Starlit Courtyard',seconds:23,wave:'d9a9898979a9a7978a6daba77797ab98777975d9aa8a7a9ab88976976fb9879897ab98866864'},
  footpath:{genre:'acoustic',title:'Hilltop Footpath',seconds:20,wave:'fab9ac7b8ca8b8ca765d9b98a6b8b98c8b9655d9b9ba9a9cb9c7b9aa6d9a8897b8ba8c9a7664'},
  paperboat:{genre:'acoustic',title:'Paper Boat',seconds:21,wave:'fb8c96a97cdab8c9ba6e96b87a86bb78977b74e9aa9a7b8cdaab88c85faca9a7b8bb89a68fa6'},
  cornerseat:{genre:'cafe',title:'Corner Seat',seconds:22,wave:'e797bc9a7cbac6ea645f998bc9a8bb9b7eb9a7f898bc9a8cb869caa77f9a9bd7a8ba7c6ea745'},
  oatmilk:{genre:'cafe',title:'Oat Milk',seconds:24,wave:'e8479988599785c9588f977ab698a9742ca645e988bc797a9786c9677e866ad8a8a9775da535'},
  springfull:{genre:'classical',title:'Spring · Allegro',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 봄',seconds:214,wave:'cda34afd6344333444463544cec233333346ddcbcafcbcc96355533358feee824789ed934321'},
  winterfull:{genre:'classical',title:'Winter · Largo',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 겨울',seconds:163,wave:'47756775788779865676a8999b8b986544775676479a769ccc9da989735657fa755544323321'},
  variation1full:{genre:'classical',title:'Goldberg Variation 1',artist:'Bach · Shelley Katz',mood:'바흐 피아노',seconds:114,wave:'377787889977978ca8ab99a799a9777889b9aa5698d887a866abef9c567a8e868b878bcfd792'},
  variation25full:{genre:'classical',title:'Goldberg Variation 25',artist:'Bach · Shelley Katz',mood:'바흐 피아노',seconds:410,wave:'222322132223667672373311136323675122213645365444662221232222211258abbfa31110'},
  usuan1100772:{genre:'happy',title:"Sneaky Snitch",artist:'Kevin MacLeod',source:"Sneaky Snitch.mp3",streams:19611989,commons:'1f',seconds:136,wave:'a87b79a97baaa88b87b88b9a89bbfec767cba789987a88b9ab68b68a88b8b8b9dfdc778cb600'},
  usuan1400011:{genre:'happy',title:"Monkeys Spinning Monkeys",artist:'Kevin MacLeod',source:"Monkeys Spinning Monkeys.mp3",streams:16774876,commons:'e9',seconds:125,wave:'999caa997899786789acca998899797587766786567babbcabccbceddceeedcddfacdbfddbee'},
  usuan1100768:{genre:'happy',title:"Fluffing a Duck",artist:'Kevin MacLeod',source:"Fluffing a Duck.mp3",streams:15897998,commons:'27',seconds:67,wave:'aaabccaa99a9cbbb7aa8899b998a98dafb27a98abac989a9aabb88993bbaa98a99bce6100000'},
  usuan1300012:{genre:'jazz',title:"Local Forecast - Elevator",artist:'Kevin MacLeod',source:"Local Forecast - Elevator.mp3",streams:15646639,commons:'9f',seconds:189,wave:'a99983354878879697fc9ab7667666769cccec75848597895b68dbceb5372756659585786853'},
  usuan1100833:{genre:'happy',title:"Pixel Peeker Polka - faster",artist:'Kevin MacLeod',source:"Pixel Peeker Polka - faster.mp3",streams:8447496,commons:'9b',seconds:202,wave:'dcbdabbbbcfecbdcddccddcbccbabdddcdaa7889fecbbdccbedfddceecabcccbdbdbbccbccb6'},
  usuan1300018:{genre:'happy',title:"Move Forward",artist:'Kevin MacLeod',source:"Move Forward.mp3",streams:5850514,commons:'4d',seconds:69,wave:'dcebacbede9ddacbcdbfdefcfddddefeeedeeab6787878689999a9aaafdcdbddcddefeeedeec'},
  usuan1100721:{genre:'happy',title:"Spazzmatica Polka",artist:'Kevin MacLeod',source:"Spazzmatica Polka.mp3",streams:4726274,commons:'ea',seconds:96,wave:'fefffefeefeeefeeeedeeeeeefffeeeefdeefdeeeeeeedeeeeeedeeddeeeeeefefeefeeeeeee'},
  usuan1300017:{genre:'happy',title:"Jaunty Gumption",artist:'Kevin MacLeod',source:"Jaunty Gumption.mp3",streams:4116303,commons:'b0',seconds:118,wave:'69546984569657a676777877c779666a66587656876666886c866bf668f979fb79dc44445454'},
  usuan1400037:{genre:'acoustic',title:"Carefree",artist:'Kevin MacLeod',source:"Carefree.mp3",streams:4060709,commons:'f5',seconds:205,wave:'bacabbbcbbbac9ccbbbbabbbcccdcecbccdaedccacabcabbacafbbbccadd7a9999aa8a7a8984'},
  usuan1100844:{genre:'happy',title:"Cipher",artist:'Kevin MacLeod',source:"Cipher2.mp3",streams:3694397,commons:'f4',seconds:231,wave:'2333878bbacfd9cee9ceeabfbaccbbeba8a333333388fcaaedbdeebddcb33232323da58c9200'},
  usuan1400039:{genre:'soundtrack',title:"Volatile Reaction",artist:'Kevin MacLeod',source:"Volatile Reaction.mp3",streams:3571633,commons:'8c',seconds:165,wave:'888878899ab99bedcedecddeddbacabbacc9bbbcdcb86b9998ab987889aaafecdddedddddd10'},
  usuan1100737:{genre:'piano',title:"Amazing Plan",artist:'Kevin MacLeod',source:"Amazing Plan.mp3",streams:3038016,commons:'67',seconds:87,wave:'7a99899797898986879a98689866a666866bb7bb9ac799d859faa7b69757787889aa8989f200'},
  usuan1200075:{genre:'happy',title:"Who Likes to Party",artist:'Kevin MacLeod',source:"Who Likes to Party.mp3",streams:2632026,commons:'dd',seconds:257,wave:'feedcdddcdedddc89defdddddcecddcedddcc9beeedddddcddddccabdfeddcdccdccdbecccb7'},
  usuan1100646:{genre:'happy',title:"Investigations",artist:'Kevin MacLeod',source:"Investigations.mp3",streams:2600477,commons:'83',seconds:93,wave:'d8f9b7a9c9cbbb9c6384c3c47476b5973a4a5a5978779999a68779aabb9997b73b9807500dc0'},
  usuan1100892:{genre:'acoustic',title:"No Frills Cumbia",artist:'Kevin MacLeod',source:"CumbiaNoFrillsFaster.mp3",streams:2584120,seconds:206,wave:'49aabdbcecccfeddeedecabaabbbdccddcd9999a9a9a9a99adbaabbba98aba98dccdcddccc00'},
  usuan1100783:{genre:'soundtrack',title:"Darkest Child",artist:'Kevin MacLeod',source:"Darkest Child.mp3",streams:2428953,commons:'fe',seconds:238,wave:'a9abcaaa999aa9acaddddceeecefdbccfcf96799898998878989899bccdcbcccedddccccb630'},
  usuan1100731:{genre:'piano',title:"Merry Go",artist:'Kevin MacLeod',source:"Merry Go.mp3",streams:2135156,commons:'fb',seconds:120,wave:'999889988ddbbf979b9867d878bb877a7889aaa998ab868c8548a556a999e879b9877b99e500'},
  usuan1400006:{genre:'happy',title:"Aurea Carmina",artist:'Kevin MacLeod',source:"Aurea Carmina.mp3",streams:1826626,commons:'71',seconds:211,wave:'dddddeeeeeee999cbdddeddeeeeedea9acdedddfeeededededeeeeeeea99cccdeeedeeeeeee2'},
  usuan1300013:{genre:'soundtrack',title:"Hitman",artist:'Kevin MacLeod',source:"Hitman.mp3",streams:1451268,commons:'ea',seconds:200,wave:'a1867cbddc512333433aededfdededaaa7caaa999b9db9cecccdcbacdcccdc76bbdce587c810'},
  usuan1500076:{genre:'happy',title:"Pixelland",artist:'Kevin MacLeod',source:"Pixelland.mp3",streams:1328206,commons:'90',seconds:233,wave:'eeeedefeefeffeffeddeecbcbccdefefedecdeeededefeeeefffffeedeeccbbcceeeefeedeec'},
  usuan1300039:{genre:'rainy',title:"Lost Frontier",artist:'Kevin MacLeod',source:"Lost Frontier.mp3",streams:1295791,commons:'df',seconds:264,wave:'258534864454568a5457b799a975b9658db98789668674344455653567979f966776779aa643'},
  usuan1500029:{genre:'soundtrack',title:"Exit the Premises",artist:'Kevin MacLeod',source:"Exit the Premises.mp3",streams:1291600,commons:'3e',seconds:210,wave:'689ccccdddddddddccddddddcdccddeeeeeeeeeeeddddddddddacdededededefffffffefff41'},
  usuan1100843:{genre:'happy',title:"Wallpaper",artist:'Kevin MacLeod',source:"Wallpaper.mp3",streams:1211552,commons:'1e',seconds:220,wave:'dccececdddddeddddededecedeeedacaddcbbdccddcdececeddddeceddddecfcddddefed8000'},
  usuan1500014:{genre:'acoustic',title:"Meatball Parade",artist:'Kevin MacLeod',source:"Meatball Parade.mp3",streams:1066818,commons:'b9',seconds:204,wave:'cdddbddddcdcecbdddcfefdefeeddccecbddddfeedeededdccecbdddcfeedeedeeddcecbdddc'},
  usuan1100885:{genre:'rainy',title:"Oppressive Gloom",artist:'Kevin MacLeod',source:"Oppressive Gloom.mp3",streams:1041691,commons:'30',seconds:199,wave:'9a89b88b99aa9a98aaaad8bfb9b89b9aa98b9ab9bcaaccade999a9ab8ab9baaa88b99dbadc80'},
  usuan1600054:{genre:'jazz',title:"Lobby Time",artist:'Kevin MacLeod',source:"Lobby Time.mp3",streams:947294,commons:'e9',seconds:193,wave:'6dcbdeceaadba9bb79bbadfbbabbcbbb9ccadcfccccdaaaa979ab8b7bdb88babaaccbcdfa200'},
  usuan1200112:{genre:'happy',title:"New Friendly",artist:'Kevin MacLeod',source:"New Friendly.mp3",streams:825420,seconds:169,wave:'55565557afccbceaafcadccccbabbbbbdcddcbcadabbbdfac67a76a988aa8aa98aa87c843100'},
  usuan1100470:{genre:'piano',title:"Classic Horror 2",artist:'Kevin MacLeod',source:"Classic Horror 2.mp3",streams:801023,commons:'7d',seconds:75,wave:'5545655456354664445444555554555798864204610056876c85864443444fb9a95217310000'},
  usuan1100302:{genre:'piano',title:"Breaktime",artist:'Kevin MacLeod',source:"Breaktime.mp3",streams:755443,commons:'88',seconds:126,wave:'7dc6af8bcb6ac8ac95998cc939a99b98aa899aaba99b96db9bb87bb7db68a99c978a889bd800'},
  usuan1200055:{genre:'calm',title:"Satiate",artist:'Kevin MacLeod',source:"Satiate.mp3",streams:751485,commons:'e5',seconds:192,wave:'7ced8aa8ddbfca7eadacbcbba9a8999ceb98ee99888edcea89d9ebebdbca999a89ef888b9100'},
  usuan1400038:{genre:'piano',title:"Hyperfun",artist:'Kevin MacLeod',source:"Hyperfun.mp3",streams:722112,commons:'04',seconds:233,wave:'acccededcadcccebeccddcbcccbacebcddbbdbbddddeeddeeceddafccbdecedcbbcdbcdcccd0'},
  usuan1400016:{genre:'happy',title:"The Builder",artist:'Kevin MacLeod',source:"The Builder.mp3",streams:712464,commons:'aa',seconds:117,wave:'12224aabaabbebdbbab8ab835abcadfccdabcbabbb8359bcabbccbdeaabbc78629bbaaaec900'},
  usuan1100763:{genre:'happy',title:"Aces High",artist:'Kevin MacLeod',source:"Aces High.mp3",streams:665622,commons:'d2',seconds:193,wave:'feeedddddccddcdedffefdedeccededddedddcdcddeceeededdfabbecdecdddddddeddb999a0'},
  usuan1100887:{genre:'soundtrack',title:"Prelude and Action",artist:'Kevin MacLeod',source:"Prelude and Action.mp3",streams:605514,commons:'1c',seconds:98,wave:'76576665677aa9c9abacb9ccadc8988a87a8797779b86a687889adbccdffb849b56947734510'},
  usuan1200079:{genre:'happy',title:"Electrodoodle",artist:'Kevin MacLeod',source:"Electrodoodle.mp3",streams:602499,commons:'5c',seconds:166,wave:'dccdcdcdddcdcddcdcccccccdcddc988899aa9a7cdcdccdccdcddcdaaaaeefeedfeeeeeffeed'},
  usuan1300035:{genre:'jazz',title:"George Street Shuffle",artist:'Kevin MacLeod',source:"George Street Shuffle.mp3",streams:564050,commons:'df',seconds:268,wave:'ccdcddcdcededddddeddcdbddeedecdeeeddcddeededddedccdccceddcceddeeddefffeedc10'},
  usuan1100428:{genre:'soundtrack',title:"Serpentine Trek",artist:'Kevin MacLeod',source:"Serpentine Trek.mp3",streams:558709,commons:'ed',seconds:106,wave:'536455465a66556465666666667665557579879854688a88b558c8867b6b8e9a98b7b8fb9900'},
  usuan1100764:{genre:'happy',title:"Itty Bitty 8 Bit",artist:'Kevin MacLeod',source:"Itty Bitty 8 Bit.mp3",streams:549214,commons:'54',seconds:193,wave:'feedeeefeeeeeeeedeefeeeeeffdbdbccbcbdebbbabbbbbbbbbbbbbbbbbbbbbbccbbbbcbdedd'},
  usuan1400042:{genre:'soundtrack',title:"Come Play with Me",artist:'Kevin MacLeod',source:"Come Play with Me.mp3",streams:525030,commons:'40',seconds:131,wave:'2336458434435466530a7dc6a887f9dabf9963a8bd48667f9e8cd88523364574354445655100'},
  usuan1300037:{genre:'soundtrack',title:"Black Vortex",artist:'Kevin MacLeod',source:"Black Vortex.mp3",streams:513655,commons:'8c',seconds:169,wave:'2344322455434675447aaa7667778787877776665641bbadcf63432034446877777776666540'},
  usuan1500042:{genre:'jazz',title:"In Your Arms",artist:'Kevin MacLeod',source:"In Your Arms.mp3",streams:506554,commons:'38',seconds:168,wave:'467c96a68569d87b67569b5898756bd5987576876878585a7886a768d97b7867bf87c6764452'},
  usuan1100806:{genre:'jazz',title:"Airport Lounge",artist:'Kevin MacLeod',source:"Airport Lounge.mp3",streams:468114,commons:'05',seconds:307,wave:'dcedccddddecbdccbddddcdbfddcdcdfddcdcddeeddfddeccddfbfcdeecdddcdeddeecedbd20'},
  usuan1100644:{genre:'happy',title:"Sneaky Adventure",artist:'Kevin MacLeod',source:"Sneaky Adventure.mp3",streams:466319,commons:'9e',seconds:73,wave:'c916bc927cc24ab9518c9b8b964dd54ebc23ce319bc918f936ac923ac9c9d648cd68ce925910'},
  usuan1200102:{genre:'happy',title:"Hidden Agenda",artist:'Kevin MacLeod',source:"Hidden Agenda.mp3",streams:460577,commons:'51',seconds:135,wave:'cbba8bbd9ac889daecac8bcaa89567875d9c8a9acab9dfa9feceaccecddcdcbcdc9b568a7511'},
  usuan1100163:{genre:'piano',title:"Meditation Impromptu 01",artist:'Kevin MacLeod',source:"Meditation Impromptu 01.mp3",streams:432900,commons:'44',seconds:212,wave:'a5552538b595574397f6aa398886cb3836348696b76c78876678694646d5b5776869c7766a61'},
  usuan1100326:{genre:'soundtrack',title:"Arcadia",artist:'Kevin MacLeod',source:"Arcadia.mp3",streams:411204,commons:'91',seconds:97,wave:'3aef75ed8568883587899eb868d957886756338eeb7bed758bc536423aea577a646778676410'},
  usuan1100601:{genre:'jazz',title:"Kool Kats",artist:'Kevin MacLeod',source:"Kool Kats.mp3",streams:378947,commons:'08',seconds:200,wave:'babbabcabaa9cbcbcbbacbdccceccbdcddfebaaaadbbacabbcbdaccfedeeeedfedeebcbbab30'},
  usuan1200089:{genre:'jazz',title:"Mining by Moonlight",artist:'Kevin MacLeod',source:"Mining by Moonlight.mp3",streams:370099,commons:'a9',seconds:203,wave:'cffeedbdbcdeeddfcaabcdcebcbacc888eeffcbebaccddcccdb8bbccccbabdba989899821000'},
  usuan1100161:{genre:'piano',title:"Meditation Impromptu 03",artist:'Kevin MacLeod',source:"Meditation Impromptu 03.mp3",streams:358740,commons:'97',seconds:255,wave:'564347536665ca65a7848657454676746445446757476a66634343645545254f574454633310'},
  usuan1100328:{genre:'soundtrack',title:"Anxiety",artist:'Kevin MacLeod',source:"Anxiety.mp3",streams:352185,commons:'2e',seconds:110,wave:'6bba97b968aa98bbac7986baaddeeeccaa87abbba78b879aa89bbab8979aabedfdcda9979710'},
  usuan1200002:{genre:'happy',title:"Overcast",artist:'Kevin MacLeod',source:"Overcast.mp3",streams:323742,commons:'e6',seconds:228,wave:'ceeeeeeeeeeddddddaabbbdedededeeecbbbcadedddedeeeeeeffddeddcdeeefeeefeea73100'},
  usuan1100059:{genre:'happy',title:"Stringed Disco",artist:'Kevin MacLeod',source:"Stringed Disco.mp3",streams:315624,commons:'85',seconds:174,wave:'99cbccccccbcccbccbddcbcdccbccccccbcbcccbccbfbcccdccbbcbcbccccccbcccbfcbccdbc'},
  usuan1500068:{genre:'happy',title:"The Show Must Be Go",artist:'Kevin MacLeod',source:"The Show Must Be Go.mp3",streams:288116,commons:'1a',seconds:216,wave:'cdbbccddcbcdcdcbdecccbbdb85666cdefeffcdbcddaa8abadcccddb9a7babddbceddebded62'},
  usuan1100258:{genre:'jazz',title:"Dispersion Relation",artist:'Kevin MacLeod',source:"Dispersion Relation.mp3",streams:287861,commons:'88',seconds:244,wave:'587899a899a8989bab8a8a98aa99886888997788a9878688779a89a9b99abbbfbc8aa9bba990'},
  usuan1100468:{genre:'piano',title:"Dark Walk",artist:'Kevin MacLeod',source:"Dark Walk.mp3",streams:287679,commons:'ce',seconds:85,wave:'0021111121322212233236664433434245434237c79abd9fcac98cb687843221322111000000'},
  usuan1100660:{genre:'piano',title:"A Singular Perversion",artist:'Kevin MacLeod',source:"A Singular Perversion.mp3",streams:279316,commons:'17',seconds:56,wave:'477ca85677db99ccbdbaacbadb9acecfeadfd9ccbabc98a88caaa7768a7643b8753322110000'},
  usuan1100337:{genre:'soundtrack',title:"Air Prelude",artist:'Kevin MacLeod',source:"Air Prelude.mp3",streams:275129,commons:'59',seconds:341,wave:'897dcabc8a8edbcdca889bdcbcbededd988b98a9cdcd9c99eedecea9998fbcdcdbccb9766650'},
  usuan1300022:{genre:'happy',title:"Call to Adventure",artist:'Kevin MacLeod',source:"Call to Adventure.mp3",streams:272748,commons:'82',seconds:247,wave:'444555755579869aa994446687998cbcc9a9cccccde4233323224445659bbabbceffefeff400'},
  usuan1200026:{genre:'piano',title:"Danse Morialta",artist:'Kevin MacLeod',source:"Danse Morialta.mp3",streams:265208,commons:'20',seconds:236,wave:'6747667668767678886532217b7b858d7dfdabcfbddff2027758767738866878797622210000'},
  usuan1100516:{genre:'calm',title:"Frost Waltz",artist:'Kevin MacLeod',source:"Frost Waltz.mp3",streams:264836,commons:'62',seconds:135,wave:'122332333333233323444354433323333479786958875556679cacbedf9a7889551112121100'},
  usuan1300019:{genre:'happy',title:"Ambler",artist:'Kevin MacLeod',source:"Ambler.mp3",streams:261771,commons:'e1',seconds:46,wave:'e8acbebd9bc989de8a7eca99fceacda9bee8a7da8ebe9fcbd9bedddd97878866697775676877'},
  usuan1100048:{genre:'soundtrack',title:"The Dread",artist:'Kevin MacLeod',source:"The Dread.mp3",streams:254821,commons:'dc',seconds:197,wave:'252238aaaa9973238aa9b9a6546abfdeec51369cbeceacddeaabcab959876999bb3389656510'},
  usuan1100884:{genre:'rainy',title:"Crusade",artist:'Kevin MacLeod',source:"Crusade.mp3",streams:253508,commons:'55',seconds:198,wave:'5867778797789a9886787789677978787879bdedeedfeedddedcbeceeddddea7779897744440'},
  usuan1100162:{genre:'piano',title:"Meditation Impromptu 02",artist:'Kevin MacLeod',source:"Meditation Impromptu 02.mp3",streams:248302,commons:'09',seconds:249,wave:'8798cab85697cad899cab8999d873cf8a7c8ca8978779645554c566647766864da5c88345641'},
  usuan1300040:{genre:'piano',title:"Day of Chaos",artist:'Kevin MacLeod',source:"Day of Chaos.mp3",streams:247142,commons:'3a',seconds:249,wave:'1333533855654443222212227e111112439d1dcc336769fe243115777ab36e87d31132211000'},
  usuan1100425:{genre:'happy',title:"Bumbly March",artist:'Kevin MacLeod',source:"Bumbly March.mp3",streams:239414,commons:'e2',seconds:58,wave:'3452543442582533563417cbb987cac88f8bb48c99a9abaa68b69a6aa8587999585754247d00'},
  usuan1100172:{genre:'piano',title:"Look Busy",artist:'Kevin MacLeod',source:"Look Busy.mp3",streams:236282,commons:'97',seconds:107,wave:'24533543543353dddbceaadbaccb98899989a78887cbbbdb9cbacfe8aaabc99aaaa97aae8000'},
  usuan1500015:{genre:'happy',title:"Marty Gots a Plan",artist:'Kevin MacLeod',source:"Marty Gots a Plan.mp3",streams:229585,commons:'0f',seconds:168,wave:'542624464665745745b775677687885a999aa977a78fba9b96896984476765eb8aac977b8890'},
  usuan1100859:{genre:'piano',title:"Calmant",artist:'Kevin MacLeod',source:"Calmant.mp3",streams:228156,commons:'fa',seconds:204,wave:'5799c75795a944589a7685a645ab8df7a8835776765359a9aa6542376b479856d72117631110'},
  usuan1100575:{genre:'piano',title:"Aftermath",artist:'Kevin MacLeod',source:"Aftermath.mp3",streams:202204,commons:'75',seconds:192,wave:'33444576766a64a446273262369884b7cb8b865677766f8c85654668b59b7874449341000000'},
  usuan1100762:{genre:'soundtrack',title:"Not As It Seems",artist:'Kevin MacLeod',source:"Not As It Seems.mp3",streams:195644,commons:'06',seconds:100,wave:'22224322554436445b988aa888a9b9bababa44344539aa8ba867d9d8d9ca85698a8bcfc20000'},
  usuan1200091:{genre:'happy',title:"Disco con Tutti",artist:'Kevin MacLeod',source:"Disco con Tutti.mp3",streams:192813,commons:'98',seconds:236,wave:'cbcabccddcdbcdddcceddecbbcbdeddebbfbbfbbbbcdbfcdcddecebcbcaddeeedeeeeededee8'},
  usuan1100578:{genre:'piano',title:"Quinn's Song: A New Man",artist:'Kevin MacLeod',source:"Quinns Song-A New Man.mp3",streams:192157,seconds:104,wave:'05795f43866a75888b946447631785a31755854245676654333345343433433432597ae40000'},
  usuan1300028:{genre:'soundtrack',title:"Exhilarate",artist:'Kevin MacLeod',source:"Exhilarate.mp3",streams:186602,commons:'55',seconds:145,wave:'ccddddedddddedddddf9cc9cabababddcededddddedb8dbddcdddeccddcecddddecddddc6200'},
  usuan1200040:{genre:'happy',title:"RetroFuture Clean",artist:'Kevin MacLeod',source:"RetroFuture Clean.mp3",streams:184720,commons:'00',seconds:206,wave:'dbcccbcbbccedcccccdcccccbcceeffdccbdbdcddcccbcdfefdcccdccbcbccccccdcdccbcc50'},
  usuan1100308:{genre:'happy',title:"Bathed in the Light",artist:'Kevin MacLeod',source:"Bathed in the Light.mp3",streams:177180,commons:'75',seconds:166,wave:'2445549c668a58667a7656687776887785667767895967babb9bafa98787698778ab88755530'},
  usuan1100409:{genre:'piano',title:"Lone Harvest",artist:'Kevin MacLeod',source:"Lone Harvest.mp3",streams:176073,commons:'a3',seconds:60,wave:'0033211356442233365664455f74753232456579a98a8ca76563333222211121121012111000'},
  usuan1100856:{genre:'soundtrack',title:"Our Story Begins",artist:'Kevin MacLeod',source:"Our Story Begins.mp3",streams:173660,commons:'63',seconds:84,wave:'4758a886549b7a689756548875554566665787977887967788457656655899ba99abcefe1000'},
  usuan1100349:{genre:'acoustic',title:"Martian Cowboy",artist:'Kevin MacLeod',source:"Martian Cowboy.mp3",streams:170120,commons:'f1',seconds:178,wave:'8be878abd877bcc989abb979bcba99acdaaaacc9999ba888cebedabfacd9dfbdd9bfacc89200'},
  usuan1300036:{genre:'happy',title:"Pamgaea",artist:'Kevin MacLeod',source:"Pamgaea.mp3",streams:169283,commons:'ce',seconds:168,wave:'deedeeeddeeeeeedddcaaaaaaaa9999999997ddeeeededefefeeedddeeeeeeeeedeeeefed510'},
  usuan1300033:{genre:'piano',title:"Clean Soul",artist:'Kevin MacLeod',source:"Clean Soul.mp3",streams:167860,commons:'f7',seconds:306,wave:'344444444946486883b4b5c9b96e5b5b6a8454f88a464276b94c6eaacb6baab4a7f7e97d4210'},
  usuan1100375:{genre:'calm',title:"Chill",artist:'Kevin MacLeod',source:"Chill.mp3",streams:167483,commons:'8a',seconds:230,wave:'55544a8baa787776688775545a7fda58889687976232223222297aa897777658886644321000'},
  usuan1100741:{genre:'happy',title:"Pinball Spring",artist:'Kevin MacLeod',source:"Pinball Spring.mp3",streams:167196,commons:'f6',seconds:235,wave:'9a9a9cdcdec8788a8aaa9ceddeddcdddefefeca99abecded788879a9aabeddeecdddcefeefc0'},
  usuan1100339:{genre:'jazz',title:"Acid Trumpet",artist:'Kevin MacLeod',source:"AcidJazz.mp3",streams:165027,commons:'5d',seconds:208,wave:'decdecedefeefcddcdcddcddbeddecdecefdfdddcddcddcdcdecddcecdeddfdecddcddcddcdc'},
  usuan1100849:{genre:'soundtrack',title:"Gathering Darkness",artist:'Kevin MacLeod',source:"Gathering Darkness.mp3",streams:154580,commons:'cf',seconds:264,wave:'8ebbacecaec9cbdfdea99a9b9ad888ae977979aa9897788672111168a877895544554a769f30'},
  usuan1700008:{genre:'happy',title:"March of the Spoons",artist:'Kevin MacLeod',source:"March of the Spoons.mp3",streams:153113,commons:'3f',seconds:186,wave:'9888ccc9fbccbebccdaaacd786666566aa9abaaacecdccccdbdbbbcaabce8a9a999ab9caba00'},
  usuan1100261:{genre:'calm',title:"Deliberate Thought",artist:'Kevin MacLeod',source:"Deliberate Thought.mp3",streams:150079,commons:'b4',seconds:177,wave:'445464565664679f78576566676787778775454545655656789c77556556776787777a665200'},
  usuan1100385:{genre:'soundtrack',title:"Blue Sizzle",artist:'Kevin MacLeod',source:"Blue Sizzle.mp3",streams:143574,commons:'22',seconds:146,wave:'887688788787777766689889a888a8888879a7a97aa89a89fecbcccbbbbbccc988878cbaa920'},
  usuan1100747:{genre:'rainy',title:"Dark Times",artist:'Kevin MacLeod',source:"Dark Times.mp3",streams:139513,commons:'93',seconds:183,wave:'0158687588f4844439b545887445435341543357345653333455726885cb7625766757375611'},
  usuan1300030:{genre:'soundtrack',title:"Echoes of Time v2",artist:'Kevin MacLeod',source:"Echoes of Time v2.mp3",streams:135433,commons:'a8',seconds:285,wave:'2234655444346644444579767865868698a8655323778767798889bdbca6125cefdc52111000'},
  usuan1100757:{genre:'calm',title:"Windswept",artist:'Kevin MacLeod',source:"Windswept.mp3",streams:127944,commons:'d2',seconds:208,wave:'dccedddcccddbf999994ecddbcf9a8aa8cccbcdfefcefbddded999b7ecbecdcea98aaabdb720'},
  usuan1300046:{genre:'piano',title:"Dream Culture",artist:'Kevin MacLeod',source:"Dream Culture.mp3",streams:125938,commons:'1f',seconds:214,wave:'ea86644aadaac9a9eca9bbeedcc4bdbcdaaa9db9ba654549dccd319dfececcfdcee756432310'},
  usuan1100475:{genre:'happy',title:"Feelin Good",artist:'Kevin MacLeod',source:"Feelin Good.mp3",streams:124123,commons:'34',seconds:225,wave:'cdccddbccbeccddbccddebdcaedcdcddbdddccbbfdcdddccbcedccbdcdddccdbcdcc95431100'},
  usuan1100811:{genre:'soundtrack',title:"Industrial Revolution",artist:'Kevin MacLeod',source:"Industrial Revolution.mp3",streams:114035,commons:'0a',seconds:145,wave:'1555545467676789899898acaabcfc34456898888955556464557e858aaaabbcb64332147100'},
  usuan1200084:{genre:'happy',title:"Moon Lounge Omicron Prime",artist:'Kevin MacLeod',source:"Moon Lounge Omicron Prime.mp3",streams:113787,commons:'0d',seconds:224,wave:'ccccbdcdbdcddeccdfdecdedcccecdfceedccdddceeddffddc9adcfddceedccdedddeeeedc00'},
  usuan1400024:{genre:'happy',title:"Run Amok",artist:'Kevin MacLeod',source:"Run Amok.mp3",streams:113405,commons:'b4',seconds:107,wave:'1baccacbaabbb88bca8c99aa787897677aca98dba9bdccbdccbd9999977888668babccfcd100'},
  usuan1600055:{genre:'bossaNova',title:"BossaBossa",artist:'Kevin MacLeod',source:"BossaBossa.mp3",streams:113274,commons:'49',seconds:167,wave:'9a98d99a9ab8bbbb89bebbaf9cbabbaac89ab9ccbcab9acbbb8abcbbbbbbc9dd9bc79899bb20'},
  usuan1200067:{genre:'happy',title:"8bit Dungeon Boss",artist:'Kevin MacLeod',source:"8bit Dungeon Boss.mp3",streams:108126,commons:'51',seconds:172,wave:'9689786899986aabaaf9689676986986bbbaaf9689686999986bbaaaf8689786986986bbbaaf'},
  usuan1100266:{genre:'calm',title:"Daybreak",artist:'Kevin MacLeod',source:"Daybreak.mp3",streams:106060,commons:'b1',seconds:200,wave:'644453456764767666545565456d8aaab9dfab897567b58685595333447cb9a5789567455310'},
  usuan1300029:{genre:'soundtrack',title:"Echoes of Time",artist:'Kevin MacLeod',source:"Echoes of Time.mp3",streams:105469,commons:'f9',seconds:285,wave:'223456544545665344567a86795497878899765423787778799889bdbca6225cefdb52223200'},
  usuan1100526:{genre:'soundtrack',title:"Spider Eyes",artist:'Kevin MacLeod',source:"Spider Eyes.mp3",streams:101725,commons:'87',seconds:215,wave:'4632173225432249647a544a8443221111221100001211102f3218f834f42111139521100000'},
  usuan2100027:{genre:'piano',title:"Grand Dark Waltz Trio Vivace",artist:'Kevin MacLeod',source:"Grand Dark Waltz Trio Vivace.mp3",seconds:172,wave:'9bdebfdddbbdccfdcebbccdedcebbcddddcebbcdcdeeebadddcedebbcdccfde9ccdcdfdec710'},
  usuan1200098:{genre:'classical',title:"Minstrel Guild",artist:'Kevin MacLeod',source:"Minstrel Guild.mp3",commons:'47',seconds:185,wave:'ddcdcdeffdfefeeed8889adeddcdeefeeecddddcfedddfffeeefeec8b8d9ba9a8a7b8b89bc90'},
  usuan1100211:{genre:'piano',title:"Hand Trolley",artist:'Kevin MacLeod',source:"Hand Trolley.mp3",commons:'b9',seconds:95,wave:'8aca88c78999a8999b899a889998998aa77b8cb9bbbdccfb8ac78989a8a8aa88a888999899c0'},
  usuan1600001:{genre:'happy',title:"Voice Over Under",artist:'Kevin MacLeod',source:"Voice Over Under.mp3",commons:'a3',seconds:197,wave:'bbcbcbccdcbbedcddccdddbccbcdcbbdccdcdbcdcefdbdcbacbbcedcdddccdccedeccdccbcda'},
  usuan2300012:{genre:'happy',title:"Sergio's Magic Dustbin",artist:'Kevin MacLeod',source:"Sergio's Magic Dustbin.mp3",seconds:151,wave:'566554555555556524766556577656666666421047776677667b8bdedeeddefeecdfefeeb100'},
  usuan1700057:{genre:'calm',title:"Spirit of the Girl",artist:'Kevin MacLeod',source:"Spirit of the Girl.mp3",commons:'cd',seconds:413,wave:'bc9dfabadac96dbbce99bcb9995464455555545aecdcd7ca9e878eaabbd8c6e8931000000000'},
  usuan1100890:{genre:'happy',title:"B-Roll",artist:'Kevin MacLeod',source:"B-Roll (ska).mp3",seconds:61,wave:'2edb85bd7dadefa9cbdbcbe85acac9ddde8cabf6786797889ccc85bc9c9eede8cacd73221000'},
  usuan1700025:{genre:'happy',title:"Cold Sober",artist:'Kevin MacLeod',source:"Cold Sober.mp3",commons:'40',seconds:201,wave:'cdcbdcbbdccccebbbfdcccccbbdbabab9aaccccbcbbcdeddcdddcfeeedcddcefdccccedde530'},
  usuan2100011:{genre:'calm',title:"Funky Boxstep",artist:'Kevin MacLeod',source:"Funky Boxstep .mp3",seconds:316,wave:'acddefedeeedddeedccdedcdfccccdcdcdeeddeddefdefecddefcdcdedcdecccdcedcceedb20'},
  usuan1500051:{genre:'piano',title:"Wagon Wheel",artist:'Kevin MacLeod',source:"Wagon Wheel.mp3",commons:'4b',seconds:303,wave:'989a9a979999aa85878abbbacaadd8899a99ab89a9998899a99a47889bbcacabcf6899a999b6'},
  usuan1100701:{genre:'piano',title:"Fig Leaf Rag",artist:'Kevin MacLeod',source:"Fig Leaf Rag.mp3",commons:'6b',seconds:208,wave:'66566668d9666869c9898988987787878565656ba65777966a78a9db7abbd9989edfddecab90'},
  usuan1200047:{genre:'happy',title:"Brittle Rille",artist:'Kevin MacLeod',source:"Brittle Rille.mp3",commons:'dc',seconds:229,wave:'ed9ddbbfdbfddacdc9eecfadbfdcbddacdccdccccdbedcdececdcabeedcedfcecec9ceccb410'},
  usuan1100589:{genre:'rainy',title:"Long Road Ahead B",artist:'Kevin MacLeod',source:"Long Road Ahead B.mp3",commons:'e4',seconds:103,wave:'0ac6b9ba7510458a675652005fc9cfeeabcd78aa846646766459645665547656977956445410'},
  usuan1700068:{genre:'jazz',title:"Backbay Lounge",artist:'Kevin MacLeod',source:"Backbay Lounge.mp3",commons:'e2',seconds:266,wave:'a8bb9bbcaa7b8a8cb9daca9cdbcb9d9cebd9fbdcabba9bcccabbabc8babaac89aba9cbedbb40'},
  usuan1600048:{genre:'calm',title:"Chill Wave",artist:'Kevin MacLeod',source:"Chill Wave.mp3",commons:'9b',seconds:240,wave:'dcedceecedceeeeeeeeddddceedfededcddca333335666667fdefdefdfeefeeeeeecddcce610'},
  usuan1600053:{genre:'happy',title:"Salty Ditty",artist:'Kevin MacLeod',source:"Salty Ditty.mp3",commons:'6a',seconds:128,wave:'ccbcbcbbccddddddddcbbaabbaabdedfcecefcccbcbcbcccddddddddcbaaabbaabdedfcfdefc'},
  usuan1200010:{genre:'happy',title:"Theme for Harold (var. 3)",artist:'Kevin MacLeod',source:"Theme for Harold var 3.mp3",commons:'4e',seconds:76,wave:'cacacbbbdbcacbcbcbbdbdcecebdddceeddeddcdecdceddcccccdfecdcdbbccdcdcecebcceda'},
  usuan1100256:{genre:'classical',title:"Divertissement - Pizzicato (from the ballet Sylvia)",artist:'Kevin MacLeod',source:"Divertissement.mp3",commons:'b4',seconds:95,wave:'111111111111111111111266111221111111111263222212222133332334332112112234bf00'},
  usuan1100285:{genre:'happy',title:"No Frills Comparsa",artist:'Kevin MacLeod',source:"Comparsa.mp3",commons:'46',seconds:159,wave:'7689eeedddddbbbbddddaabadddcfffffffeeeeadccddcdebbdbdcda9aa9999a9a8bbca86420'},
  usuan1200076:{genre:'happy',title:"Easy Lemon",artist:'Kevin MacLeod',source:"Easy Lemon.mp3",commons:'0c',seconds:126,wave:'9b8a5ba897b5e98aab6baa7aa5e897ca6b9a7bb6e7c6da6c7fb9bd98edbefb986aa6d7b31100'},
  usuan2000019:{genre:'jazz',title:"On Hold for You",artist:'Kevin MacLeod',source:"On Hold for You.mp3",seconds:218,wave:'8b99a88a99da8a8beaaed9a97bbabdab99a8aa7b99aacfbedbaa9ca9abdedb99a7a9ba9abaa4'},
  usuan1600017:{genre:'calm',title:"Thunderbird",artist:'Kevin MacLeod',source:"Thunderbird.mp3",commons:'ef',seconds:361,wave:'bbbdedaabbffedba76599abdbcbaefabeeb98cb98cdefecbaaec654abbcca9acda4477867320'},
  usuan1800007:{genre:'happy',title:"Loopster",artist:'Kevin MacLeod',source:"Loopster.mp3",seconds:182,wave:'bebddad9eafaedbcedbedbbfbfcfceecebefbbfbfbeddfbecfedaecceccaececfcdecebefb80'},
  usuan1100766:{genre:'happy',title:"The Forest and the Trees",artist:'Kevin MacLeod',source:"The Forest and the Trees.mp3",commons:'08',seconds:94,wave:'264475254565534466655955644636476574311354555667788889994524342445799cfda100'},
  usuan1100175:{genre:'happy',title:"Light Awash",artist:'Kevin MacLeod',source:"Light Awash.mp3",commons:'ad',seconds:1760,wave:'3757686aa7fd9bb77878a98977966677877688678aa9a998896de955698587965bee96899dbb'},
  usuan1200108:{genre:'calm',title:"Space 1990",artist:'Kevin MacLeod',source:"Space 1990.mp3",commons:'84',seconds:266,wave:'fcba89a77688f9998cdb878798b888b865554779a5dc8655548988868568788589a95a555420'},
  usuan1500075:{genre:'piano',title:"Relaxing Piano Music",artist:'Kevin MacLeod',source:"Relaxing Piano Music.mp3",commons:'21',seconds:1494,wave:'56677a6ae887877b989988d77779879998a888a789aa97d877788678be88bbddeeaffdc77689'},
  usuan1100301:{genre:'classical',title:"Canon in D Major",artist:'Kevin MacLeod',source:"Canon in D Major.mp3",commons:'c6',seconds:355,wave:'888aa888b9bccbcdddccedcedceddebeddcdbcccddddfccbcbcdcbccdffdccdcdcbdcbccb000'},
  usuan1100818:{genre:'calm',title:"Tabuk",artist:'Kevin MacLeod',source:"Tabuk.mp3",commons:'06',seconds:158,wave:'78997a9a7a9b9aa9a9c9c9abac9d9f887a89a9a9b89ccaab9d9c9ab9b7feedededdeefddd300'},
  usuan1100112:{genre:'piano',title:"Pilot Error",artist:'Kevin MacLeod',source:"Pilot Error.mp3",commons:'33',seconds:155,wave:'baabddecdcdddcecbdeccdbfddedcdcddbbbbdddddccddddeccdebdceedcfccddcdbbbc60000'},
  usuan1100566:{genre:'piano',title:"Blue Paint",artist:'Kevin MacLeod',source:"Blue Paint.mp3",commons:'7d',seconds:130,wave:'36777a886a64455859546667641498a8851656566522b648a665257757744bafceb462111000'},
  usuan2100017:{genre:'piano',title:"Devonshire Waltz Allegretto",artist:'Kevin MacLeod',source:"Devonshire Waltz Allegretto.mp3",seconds:313,wave:'78a88a8edabdb9899899bdcadca88a889787987aadc8dc9879779799998998a9899befedeea1'},
  usuan1100565:{genre:'jazz',title:"Corncob",artist:'Kevin MacLeod',source:"Corncob.mp3",commons:'53',seconds:53,wave:'eedeab9baac9baca9a8bcbaaca9ab9aaa88ab9b9a7c8aaabbaabaaaa88caab9abab9dfbcb800'},
  usuan1100758:{genre:'calm',title:"Organic Meditations Two",artist:'Kevin MacLeod',source:"Organic Meditations Two.mp3",seconds:955,wave:'99bbfeccdbbcdccdbaaccdcddddcbbaccbbabbbcbbbaabbdcdbbcbbcdccaaaabbbaaaaabaaa8'},
  usuan1100191:{genre:'piano',title:"It Came Upon a Midnight Clear",artist:'Kevin MacLeod',source:"It Came Upon a Midnight Clear.mp3",commons:'1d',seconds:265,wave:'34454544539953253445647654576665364465545444443755455553a89aa8a7afb698874110'},
  usuan1900005:{genre:'calm',title:"River Flute",artist:'Kevin MacLeod',source:"River Flute.mp3",seconds:1228,wave:'459867656a665446755753679ab68a989735655ac798c974444acbcb89a644cca78683a89f41'},
  usuan1100792:{genre:'calm',title:"Isolated",artist:'Kevin MacLeod',source:"Isolated.mp3",commons:'90',seconds:64,wave:'9ccd9aab99bacecaeeddceabb7785accdadcbdb9abfabefaa95479a78c977432775433211100'},
  usuan1100075:{genre:'piano',title:"Silent Night",artist:'Kevin MacLeod',source:"Silent Night.mp3",commons:'0f',seconds:131,wave:'1111110233222211322333123222022322133311874ca9aa77bfc556d944ce73247445321100'},
  usuan1100189:{genre:'piano',title:"Jesu, Joy of Man's Desiring",artist:'Kevin MacLeod',source:"Jesu.mp3",commons:'51',seconds:193,wave:'6645789acbcccaf999998ea675899aa9aa9aa889777765698a8aab9fcaccddccd9dddcdeb850'},
  usuan1300027:{genre:'calm',title:"Perspectives",artist:'Kevin MacLeod',source:"Perspectives.mp3",commons:'4e',seconds:718,wave:'ccebcdfccdeecccfbcaddebdcfccdebdddedfdcfbceeeccdfcbcfbbbdcfccdfbcdfcdcecefa0'},
  usuan1100520:{genre:'piano',title:"On the Passing of Time",artist:'Kevin MacLeod',source:"On the Passing of Time.mp3",commons:'b8',seconds:225,wave:'8531c966a64b426779276a410c999f653db8bc9641959486214a5286428567a4842200000000'},
  usuan1100001:{genre:'cafe',title:"C-Funk",artist:'Kevin MacLeod',source:"C-Funk.mp3",commons:'61',seconds:170,wave:'99dcbccbcdccbdfccdccdcccdcddedbeccbdcccccccfcbdbcb9a9aa9aaacccdcdedeccd82110'},
  usuan1100637:{genre:'piano',title:"Thinking of You",artist:'Kevin MacLeod',source:"Thinking of You.mp3",commons:'04',seconds:110,wave:'c778b7579a86685778743a744953ab74beb6ef9cb68aa65ac87ac95989876773546532110000'},
  usuan1100537:{genre:'piano',title:"Comfortable Mystery 2",artist:'Kevin MacLeod',source:"Comfortable Mystery 2.mp3",commons:'24',seconds:53,wave:'0a9776caaa9ffda7757754233221444321133232332a9768ba86686555644343253210000000'},
  usuan1900023:{genre:'calm',title:"Celebration",artist:'Kevin MacLeod',source:"Celebration.mp3",seconds:277,wave:'acbaeebbbfcacdebbbfbccbfcbcfccbafcbbedbbbfbacdebbbfbbcbfbcbecccbfcbbedbbbe80'},
  usuan1100224:{genre:'piano',title:"Friday Morning",artist:'Kevin MacLeod',source:"Friday Morning.mp3",commons:'92',seconds:210,wave:'666739ccac986978638aaa9a996acbabaa557999a8a8a87b6b799d687c85d4bbacbfb7697611'},
  usuan1100682:{genre:'calm',title:"Eastern Thought",artist:'Kevin MacLeod',source:"Eastern Thought.mp3",commons:'6d',seconds:261,wave:'22224534656776566869896978697a986567777775aeedeaa7586687df9745754356baaa5310'},
  usuan1100024:{genre:'piano',title:"Vision of Persistence",artist:'Kevin MacLeod',source:"Vision of Persistence.mp3",commons:'1a',seconds:224,wave:'95779af865468a757ab657ab647893236764588a478756665347a5778746755dba8766420000'},
  usuan1100610:{genre:'calm',title:"Nile's Blues",artist:'Kevin MacLeod',source:"Niles Blues.mp3",commons:'61',seconds:153,wave:'5cecbdfcddadddfdeedeededecedadeddeadcdeeedeeeeeeeddeccecfebccbdddfdf87bcda82'},
  usuan1100462:{genre:'jazz',title:"Bass Vibes",artist:'Kevin MacLeod',source:"Bass Vibes.mp3",commons:'e0',seconds:169,wave:'ddbaacabc7ddeeddec9dbcaacbbb7dcefcdcc9ebd9cbcd9bdedfcdcdafbcbcd9d8bcecfcdba0'},
  usuan1100891:{genre:'piano',title:"Angels We Have Heard on High",artist:'Kevin MacLeod',source:"Angels We Have Heard (piano).mp3",seconds:244,wave:'334332364342433432a5366699a677db8c56766ccbfd9f6c66956ba985a96543465744321000'},
  usuan1700074:{genre:'jazz',title:"Jazz Brunch",artist:'Kevin MacLeod',source:"Jazz Brunch.mp3",commons:'9b',seconds:323,wave:'89a9bbecccbcbcddcdcbbabcececddcedfcd98a89acabcbbbcceddbaaabcececdcdddfddc710'},
  usuan1600052:{genre:'rainy',title:"Gregorian Chant",artist:'Kevin MacLeod',source:"Gregorian Chant.mp3",commons:'8c',seconds:194,wave:'299ccb8a97877caca7aa98aba98dc875cba988bfdaaa98bb8c9869bbaaabbb989db9da888543'},
  usuan1700070:{genre:'jazz',title:"Apero Hour",artist:'Kevin MacLeod',source:"Apero Hour.mp3",commons:'94',seconds:283,wave:'a9a9aeacddcaaabac99abaeddccdcccbc8bbebccadcdceefabdfdbdcbdbabcdcaabccbbbbb60'},
  usuan1100227:{genre:'piano',title:"Five Card Shuffle",artist:'Kevin MacLeod',source:"Five Card Shuffle.mp3",commons:'f0',seconds:135,wave:'cbed9bcdccdcbcdcfbac89ab7bccabbbccccbcd99fc9aeca9b8bae9bdcbcddccbadf99a99d80'},
  usuan1100479:{genre:'jazz',title:"Backed Vibes (clean)",artist:'Kevin MacLeod',source:"Backed Vibes Clean.mp3",commons:'5e',seconds:228,wave:'fcbecbcebbbbebecbedbdc9debcdccbfcbbe9debcdccbfc7eebcebcebcc9eafcbedbcebcdc50'},
  usuan2100030:{genre:'jazz',title:"Space Jazz",artist:'Kevin MacLeod',source:"Space Jazz.mp3",seconds:369,wave:'cdccddeeeeeefedcdedeeeddedddcbccdddddedcdddeddefeccbdccdddddddddddddeeedddda'},
  usuan1100861:{genre:'rainy',title:"Taps v2",artist:'Kevin MacLeod',source:"Taps v2.mp3",commons:'78',seconds:54,wave:'347655442100669d988615685686689c88767400129fb8798565532110133635432222200000'},
  usuan1100006:{genre:'piano',title:"Work is Work",artist:'Kevin MacLeod',source:"Work is Work FX.mp3",commons:'64',seconds:49,wave:'099bedb86aaaafe68b88a895aa99af788bfbc879b9bce66999aaa879a9bea887faacaca50000'},
  usuan2000014:{genre:'classical',title:"Canon in D for Two Renaissance Harps",artist:'Kevin MacLeod',source:"Canon in D for Two Renaissance Harps.mp3",seconds:339,wave:'2122332433345478babce7fabeeb8b8bb6599ab9a9c8899c9baaa9a745555567885957577910'},
  usuan1100693:{genre:'calm',title:"Finding Movement",artist:'Kevin MacLeod',source:"Finding Movement.mp3",commons:'b2',seconds:116,wave:'12275769b4958798a8678dcabbc8998a97ad87babbbbcefcb985574864ad65b6c7a986482210'},
  usuan2300009:{genre:'calm',title:"Galactic Rap",artist:'Kevin MacLeod',source:"Galactic Rap.mp3",seconds:142,wave:'fbededdeecbcdeafbacddeddcdccdbeadcecddedcceebebfcedecccdbcccd9ccdcdca2100000'},
  usuan1100202:{genre:'jazz',title:"Hot Swing",artist:'Kevin MacLeod',source:"Hot Swing.mp3",commons:'f6',seconds:50,wave:'004324478a97678677887789862bcbadbeba9baabc9bcc9caabba98978aaaaa9baebafe84000'},
  usuan1100026:{genre:'jazz',title:"Vegas Glitz",artist:'Kevin MacLeod',source:"Vegas Glitz.mp3",commons:'13',seconds:51,wave:'388888875776799546badbedcbcecec9fc7b886978577748a6548cdafbd8ebfbda9b00000000'},
  usuan1900042:{genre:'calm',title:"Limit 70",artist:'Kevin MacLeod',source:"Limit 70.mp3",seconds:301,wave:'aaa8babcacddddddedbcccccefeeeefeeeeeeccddceffedefeffeefeca99ababa9ededceeed6'},
  usuan1900020:{genre:'piano',title:"Verano Sensual",artist:'Kevin MacLeod',source:"Verano Sensual.mp3",seconds:301,wave:'9abacdecddab9bdddcea9a9beecdbab9bceecdab98ecfde8abaceedcd9cabddedeb9a9ceecd8'},
  usuan1500005:{genre:'piano',title:"Mesmerize",artist:'Kevin MacLeod',source:"Mesmerize.mp3",commons:'98',seconds:424,wave:'4aaebc95679a8d86a5978957ab898a8cb9ecac4a9eb663eb9f73776ab6af9dd67ad878955210'},
  usuan1100025:{genre:'piano',title:"Village Dawn",artist:'Kevin MacLeod',source:"Village Dawn.mp3",commons:'29',seconds:86,wave:'10100222223212221146767565465577568676557478aac9aaaafcbeaac9cdaca86432111000'},
  usuan1100064:{genre:'calm',title:"Space X-plorers",artist:'Kevin MacLeod',source:"space explorers.mp3",commons:'b5',seconds:102,wave:'2322465334476786544578866653678a97544455a9875566688fe85321112222211111000000'},
  usuan1100427:{genre:'piano',title:"Water Droplets on the River",artist:'Kevin MacLeod',source:"Water Droplets on the River.mp3",commons:'a1',seconds:104,wave:'a68a7b999bacedb7babccb9bd9adaadb7bea89ba8a9efdb97d98badcb947acfe976732211100'},
  usuan1800011:{genre:'piano',title:"Arroz Con Pollo",artist:'Kevin MacLeod',source:"Arroz Con Pollo.mp3",seconds:162,wave:'eddeeeeeedeeddcdcfeeeeedfdffedecabbbdaccddeeddddefedeceddededfebabbbbacb2000'},
  usuan1100099:{genre:'piano',title:"Reaching Out",artist:'Kevin MacLeod',source:"Reaching Out.mp3",commons:'fc',seconds:61,wave:'b7849633e9f5cb63a986a45189974125eb699b8c8b7b64289dba635957663311321000000000'},
  usuan1100387:{genre:'calm',title:"Savannah (Sketch)",artist:'Kevin MacLeod',source:"Savannah Sketch.mp3",commons:'f7',seconds:204,wave:'677acddffbcdddfeaddcffbcdddeeacddeecccedeeacdcefccddcffaddceedbcecffacdceed1'},
  usuan1100474:{genre:'cafe',title:"Funkorama",artist:'Kevin MacLeod',source:"Funkorama.mp3",commons:'cf',seconds:201,wave:'125bccccdcbeeebfcfcdccccccfddfcebdcdccc6666645bcccbcccfdebfcfcdccccccfddfce0'},
  usuan2100026:{genre:'piano',title:"Grand Dark Waltz Trio Allegro",artist:'Kevin MacLeod',source:"Grand Dark Waltz Trio Allegro.mp3",seconds:194,wave:'acddbfddcbbddcfeddbbdccedcebccdddddebbcdddeeebbdddcfeeabddccfde9ccdcdfeec610'},
  usuan1100051:{genre:'classical',title:"Thaxted (Holst)",artist:'Kevin MacLeod',source:"Thaxted.mp3",commons:'7d',seconds:152,wave:'3444343443446cbadacdddbcba77898898ba744444444454abcdbdfebcc887899879a8400000'},
  usuan1700055:{genre:'calm',title:"River Fire",artist:'Kevin MacLeod',source:"River Fire.mp3",commons:'c5',seconds:400,wave:'223334263658768584234867979abd8959338996bf958668ba87644689ca6a63333322222110'},
  usuan1100533:{genre:'classical',title:"Divertimento K131",artist:'Kevin MacLeod',source:"Divertimento K131.mp3",commons:'26',seconds:122,wave:'76ab89898677b6875b556876bda874445569477bb98997599a6796766a779f889684557d8000'},
  usuan1100153:{genre:'acoustic',title:"Modern Jazz Samba",artist:'Kevin MacLeod',source:"Modern Jazz Samba.mp3",commons:'d4',seconds:248,wave:'665aca9bbaaaabbcacaacbccebbb785568abb9acbbcaccbaddcabbbeecccbbfcddfdea632000'},
  usuan1100492:{genre:'calm',title:"DD Groove",artist:'Kevin MacLeod',source:"DD Groove.mp3",commons:'59',seconds:221,wave:'7c689b48c68a958b57b85aa58c669cbdabbc668f57c569f47c579e47c579d48c68cb69c68830'},
  usuan1100187:{genre:'piano',title:"Jingle Bells",artist:'Kevin MacLeod',source:"Jingle Bells 3.mp3",commons:'4d',seconds:102,wave:'577aaddcbbabadf9cabcd9c9bad9bdddbabcacf9caabdad9bbdaccdcabbbccdababdcbc9bd80'},
  usuan1100010:{genre:'piano',title:"White",artist:'Kevin MacLeod',source:"White.mp3",commons:'41',seconds:184,wave:'0ecbcc89fddcdacb9bdaddcccdcacaccb7688fcaaba989bbbccbbcace99577ad89aaab883110'},
  usuan1600064:{genre:'calm',title:"Ascending the Vale",artist:'Kevin MacLeod',source:"Ascending the Vale.mp3",commons:'cd',seconds:247,wave:'79b77bb7968ba89b8cd8bdaaa7caa8aaebbcfcba9be98bb79d9a97c998d7ab78ba8978ba8a90'},
  usuan1100061:{genre:'piano',title:"Stoic Morning",artist:'Kevin MacLeod',source:"Stoic Morning.mp3",commons:'79',seconds:155,wave:'0766634895c66a96a62967a568443445444448bdaaccceab976f98f9aba87ad7dbdaec632100'},
  usuan1600018:{genre:'calm',title:"Floating Cities",artist:'Kevin MacLeod',source:"Floating Cities.mp3",commons:'3f',seconds:184,wave:'9a9ddbbbdbaaabb9aa8999aa9abcecbcdcacddddccbcceddcbcbcaacbcccceefeeeeeedddd40'},
  usuan1800023:{genre:'piano',title:"Onion Capers",artist:'Kevin MacLeod',source:"Onion Capers.mp3",seconds:134,wave:'79abaa9acabddaccbbbbfcacbdcabbcddddbdddcfcbccbdcbcbbdeac9bdbdfc9ddcb8bbac000'},
  usuan1900007:{genre:'jazz',title:"Past Sadness",artist:'Kevin MacLeod',source:"Past Sadness.mp3",seconds:213,wave:'edfbdddeeceebdcfecaedfbdddeeceebdcfecaedfbdddeeceeadcfecbedfbddddeceeadcfeca'},
  usuan1900056:{genre:'jazz',title:"Night in Venice",artist:'Kevin MacLeod',source:"Night in Venice.mp3",seconds:218,wave:'8daceba9dccb9ecedbdcbac99cebcdce8bebcbbdadc9dcccdcfede99bcaddecdda99c7e7db82'},
  usuan1100382:{genre:'calm',title:"Cherry Blossom",artist:'Kevin MacLeod',source:"Cherry Blossom.mp3",commons:'a8',seconds:129,wave:'58655697967988768b98a79b8a97db7ba9eb8abcd9aa8fd9bccdb9aa996886b88a6988867600'},
  usuan1100021:{genre:'classical',title:"Wagner Bridal Chorus",artist:'Kevin MacLeod',source:"Wagner Bridal Chorus.mp3",commons:'a3',seconds:139,wave:'55678998979999987989a9a9989aacc9aaa9babc9aaaccdb9b8a9acbd7b8a9acffbcba87cd20'},
  usuan1100581:{genre:'calm',title:"Tranquility",artist:'Kevin MacLeod',source:"Tranquility.mp3",commons:'47',seconds:987,wave:'147698a7658966a863466776abbae9549bd79855755446aa999999bf75756537667579556541'},
  usuan1400020:{genre:'calm',title:"Teller of the Tales",artist:'Kevin MacLeod',source:"Teller of the Tales.mp3",commons:'14',seconds:212,wave:'a7775777b668768569686589cdc8766746889578776697775777b567869758896578cfa81000'},
  usuan2400001:{genre:'calm',title:"That Zen Moment",artist:'Kevin MacLeod',source:"That Zen Moment.mp3",seconds:601,wave:'475b9ba8ab99ca9fc9979baa979abfebcc8adbbdbeda9a9889b8ccdda8979ffbedceaad88865'},
  usuan1900040:{genre:'calm',title:"Energizing",artist:'Kevin MacLeod',source:"Energizing.mp3",seconds:133,wave:'4456886565667787566659c8876ad87668a9999bdb8768999997aaaecaccaaaddab9bf710000'},
  usuan1100317:{genre:'jazz',title:"Awesome Call",artist:'Kevin MacLeod',source:"Awesome Call.mp3",commons:'ae',seconds:152,wave:'7798987ba9a89baaeeadda979ba9bcaccebbbadcdfbc9eab99cbc978899bf9cdb9988ba89100'},
  usuan1200037:{genre:'calm',title:"Music for Funeral Home - Part 11",artist:'Kevin MacLeod',source:"Music for Funeral Home - Part 11.mp3",commons:'9a',seconds:453,wave:'89baaade99b998da55888a8aaaa79a88899a98abd897d978888899aa897caa99989798afd990'},
  usuan1100625:{genre:'classical',title:"Dance of the Sugar Plum Fairy",artist:'Kevin MacLeod',source:"Dance of the Sugar Plum Fairy.mp3",commons:'d1',seconds:119,wave:'22322235555686998577677dc9cc98999c79a8e8dbafa999988777a8669bfda77aa859989890'},
  usuan2100012:{genre:'classical',title:"Valse Gymnopedie",artist:'Kevin MacLeod',source:"Valse Gymnopedie.mp3",seconds:191,wave:'78887c9aabbbf8898887788a7bc75896887a65767a77bbba656796467c986da86898a867a310'},
  usuan1400010:{genre:'calm',title:"Broken Reality",artist:'Kevin MacLeod',source:"Broken Reality.mp3",commons:'f7',seconds:218,wave:'868bbcccbbbcdcbccdccdcdeedeedddfd9a99aaaaaa9a8aabaaabdeddedecdedfceddededc64'},
  usuan1600015:{genre:'calm',title:"Slow Jam",artist:'Kevin MacLeod',source:"Slow Jam.mp3",commons:'53',seconds:265,wave:'bba9978caaa978bfeeefeeeeeefeecaaa978caa798a9aa998ba2422333aaa7a8994222222000'},
  usuan1500017:{genre:'jazz',title:"Ultralounge",artist:'Kevin MacLeod',source:"Ultralounge.mp3",commons:'8d',seconds:316,wave:'7987cbdac9cbbcacabbab9ccbbacacacbcbbc9daca8a4acbcbcacac98a8d9dabbbcbc9bcbf71'},
  usuan1500067:{genre:'calm',title:"What Is Love",artist:'Kevin MacLeod',source:"What Is Love.mp3",commons:'13',seconds:207,wave:'accbea9ccdc9eeddeeecdcdfdbaab98aaaa9bbabbbabababa9999a8dbdcacfecfdddebcef610'},
  usuan1700077:{genre:'jazz',title:"Smooth Lovin",artist:'Kevin MacLeod',source:"Smooth Lovin.mp3",commons:'99',seconds:259,wave:'dcdccecbcbbbbbcbcccbcbcbedcdddceeaeebccabbecdbcbafccddbdadddfdecdefecdcbd910'},
  usuan1900019:{genre:'calm',title:"Lotus",artist:'Kevin MacLeod',source:"Lotus.mp3",seconds:328,wave:'eeeedededededeedeedeeeedecdeedeeddeeeeeeeedecfdededddeefeeeceefeededeedeedd0'},
  usuan1600012:{genre:'bossaNova',title:"Casa Bossa Nova",artist:'Kevin MacLeod',source:"Casa Bossa Nova.mp3",commons:'70',seconds:242,wave:'68acda9bcca9bbcaabacba9dabbbbcababdebabcebaaacaa9acc99abaaaab8babcecabbfca60'},
  usuan1100820:{genre:'classical',title:"Amazing Grace 2011",artist:'Kevin MacLeod',source:"Amazing Grace 2011.mp3",commons:'36',seconds:189,wave:'69979ba9ba97aa9cdcbebbdeb9cdcceebbfccbda9ccbcbd9ea9c8998995cad8c9bd9a7c89520'},
  usuan1600019:{genre:'calm',title:"Thief in the Night",artist:'Kevin MacLeod',source:"Thief in the Night.mp3",commons:'e0',seconds:184,wave:'eddddedcedbeebecbeebebbefbeebdecdecefcdccdfcdbddeedceddecdeceecaeceddbccfc40'},
  usuan1900026:{genre:'classical',title:"Aquarium",artist:'Kevin MacLeod',source:"Aquarium.mp3",seconds:144,wave:'9cb8cccbcab9be877667bcbcbaacb9bcabacd777666ac9ba8a9983c4ede4c7df8aacdee73000'},
  usuan1900046:{genre:'calm',title:"Screen Saver",artist:'Kevin MacLeod',source:"Screen Saver.mp3",seconds:182,wave:'28ceedddeeddfdcdeddecbcdcbcdccceccdcbbbccb4653537bbecccdbbeecdeccceccc931000'},
  usuan2300005:{genre:'jazz',title:"Vibing Over Venus",artist:'Kevin MacLeod',source:"Vibing Over Venus.mp3",seconds:411,wave:'ccbcccbddcddcccccceeddcccbdcddcccdeccccbbdbbbccccefddefedcdcedcccccdcbbbaa96'},
  usuan1500077:{genre:'calm',title:"Leopard Print Elevator",artist:'Kevin MacLeod',source:"Leopard Print Elevator.mp3",commons:'c9',seconds:327,wave:'ddcdceefdeeeecddfceeeedeefceeddddddcededeedeeeffededecddfcddddcddecefeec9410'},
  usuan1100222:{genre:'cafe',title:"Funky One",artist:'Kevin MacLeod',source:"Funky One.mp3",commons:'42',seconds:180,wave:'fbaabbbaabbbaabbbbaacbbaabbcbaabbbaabbbaabbbbaabbbaabbbbaabbbaabbbaaab986420'},
  usuan1100614:{genre:'calm',title:"Tranquility Base",artist:'Kevin MacLeod',source:"Tranquility Base.mp3",commons:'c3',seconds:1108,wave:'6bbbca9bbb88bbbabbbbaccaabcbabdcbbddbbcdaaddabcaaccacccbddedefdbefdddb8a9740'},
  usuan1600046:{genre:'calm',title:"Airship Serenity",artist:'Kevin MacLeod',source:"Airship Serenity.mp3",commons:'5c',seconds:240,wave:'cedecdcecedfcfdfcbab9ab96b9a8a9aadeeedfefddeddeee855445548bbcaabcbdeeceeed10'},
  usuan1500010:{genre:'cafe',title:"Your Call",artist:'Kevin MacLeod',source:"Your Call.mp3",commons:'93',seconds:224,wave:'eddedefceedededdeecedefdeedeededeeddedfdeedefdeeefdeedefcedeecdedeededfedded'},
  usuan1100174:{genre:'jazz',title:"Long Stroll",artist:'Kevin MacLeod',source:"Long Stroll.mp3",commons:'9f',seconds:254,wave:'444799a889acbba979bb8988a99a8abb9ba6adb99ad898ad998a9b8bfbcdbbaaaa9acdcfa640'},
  usuan1100192:{genre:'calm',title:"Ishikari Lore",artist:'Kevin MacLeod',source:"Ishikari Lore.mp3",commons:'09',seconds:164,wave:'a99a988a9a7a9a9988a9adcffdbbdceab99b8979aa9999b997aaa9efeedadbddca99aa79a9a6'},
  usuan1100779:{genre:'rainy',title:"Grim League",artist:'Kevin MacLeod',source:"Grim League.mp3",commons:'0f',seconds:159,wave:'444443443433564564664876865743854853765886996b96b969b7bc9cbe93332234889af200'},
  usuan2100004:{genre:'calm',title:"Pleasant Porridge",artist:'Kevin MacLeod',source:"Pleasant Porridge.mp3",seconds:171,wave:'cebcbeabfadceadedddebcbddeeabcebdfbb9b8baaabc8baabdfcddfbbdbdcdaaccccd994110'},
  usuan1100787:{genre:'classical',title:"Gymnopedie No. 1",artist:'Kevin MacLeod',source:"Gymnopedie No 1.mp3",commons:'2a',seconds:187,wave:'6565dac9abadab5b7465aba8aeb84b86aa8b53555b89acca7584e8455cfa6bfaa4c7ab977a20'},
  usuan1100707:{genre:'rainy',title:"Grammophone Taps",artist:'Kevin MacLeod',source:"Grammophone Taps.mp3",commons:'2c',seconds:57,wave:'2c6cccba719bcbbbba63da9599769878777507f7dbb9857c8db644207a9edfecefd950000000'},
  usuan1700069:{genre:'bossaNova',title:"Bossa Antigua",artist:'Kevin MacLeod',source:"Bossa Antigua.mp3",commons:'60',seconds:283,wave:'9b998ba8a989fa99aa8ac899899c8a9987c9b8a98ac898b98b999ca8ab998c89d999c8ae7b63'},
  usuan1400054:{genre:'acoustic',title:"Life of Riley",artist:'Kevin MacLeod',source:"Life of Riley.mp3",commons:'2e',seconds:235,wave:'bbcbddecbdddbbbcdcc887a9698ac8b8789abcceecfbdcbecbaccce9888aaccecdfbdcbfd500'},
  usuan1100590:{genre:'jazz',title:"Fast Talkin",artist:'Kevin MacLeod',source:"Fast Talkin.mp3",commons:'89',seconds:59,wave:'e8766838977c76a67967958567668766469f8776837987c86987965968638768756557a31000'},
  usuan1200104:{genre:'jazz',title:"Sidewalk Shade - slower",artist:'Kevin MacLeod',source:"Sidewalk Shade - slower.mp3",commons:'e8',seconds:182,wave:'bbb8dde87a9a8a88bdc8b7a89c69acfcccdbcdbabced99da8a6abdcaabbecacdbcdbaacdc210'},
  usuan2000017:{genre:'classical',title:"Canon In D For 8 Bit Synths",artist:'Kevin MacLeod',source:"Canon In D For 8 Bit Synths.mp3",seconds:194,wave:'eeeedeedeeeeeeeffeffeefeeeeddddeedeeeeeeefeeeeeeeeeedeeeefeeeeefffffeeeeeee7'},
  usuan1100079:{genre:'classical',title:"Sheep May Safely Graze - BWV 208",artist:'Kevin MacLeod',source:"Sheep May Safely Graze - BWV 208.mp3",commons:'fa',seconds:237,wave:'3334444434445977466866a886644343455566645465679c858544443466bbd456756458cf80'},
  usuan2100028:{genre:'classical',title:"Fox Tale Waltz Part 1",artist:'Kevin MacLeod',source:"Fox Tale Waltz Part 1.mp3",seconds:429,wave:'586655b65687776a6ca76bac9984c8a8ca77d68a68c8b5b97785c9afecedcbd9ca7977759861'},
  usuan2000016:{genre:'classical',title:"Canon in D for Autoharp",artist:'Kevin MacLeod',source:"Canon in D for Autoharp.mp3",seconds:339,wave:'734544644755646768779676766f9b8596777778869689689887775865766769667676677720'},
  usuan1400030:{genre:'jazz',title:"On the Ground",artist:'Kevin MacLeod',source:"On the Ground.mp3",commons:'82',seconds:159,wave:'9cddbbdddbeeeceeedceed9dddadddaaaaaabbacbaacbcdb9dedbeeecbdddbefebeeebbddb41'},
  usuan1100588:{genre:'rainy',title:"Long Road Ahead",artist:'Kevin MacLeod',source:"Long Road Ahead.mp3",commons:'02',seconds:146,wave:'27366530134433310385787565455332433253333333253533235ddfbeccacdeccadcefcbc00'},
  usuan1700071:{genre:'jazz',title:"Samba Isobel",artist:'Kevin MacLeod',source:"Samba Isobel.mp3",commons:'13',seconds:250,wave:'bcaabbdedcbddbbcbbbcdacbeeedbdcbcabcbdfddbfccc9cbbccabadeecbddcbbbcbbdabbd70'},
  usuan1100226:{genre:'cafe',title:"Fork and Spoon",artist:'Kevin MacLeod',source:"Fork and Spoon.mp3",commons:'b1',seconds:196,wave:'767778787877867789999b9866687787976889776798bb9a987578889a9977666878fa878810'},
  usuan1200054:{genre:'jazz',title:"Groove Grove",artist:'Kevin MacLeod',source:"Groove Grove.mp3",commons:'73',seconds:205,wave:'998a8aa8a49a7999c8978a79a9c7988a59aab5997a39abb69a32112122217878b9a98b6ff600'},
  usuan1100801:{genre:'classical',title:"Virtutes Instrumenti",artist:'Kevin MacLeod',source:"Virtutes Instrumenti.mp3",commons:'8a',seconds:262,wave:'146232463363455432237442a333435228834542d73275335543974334f57323488332442210'},
  usuan1100681:{genre:'classical',title:"Consort for Brass",artist:'Kevin MacLeod',source:"Consort for Brass.mp3",commons:'4a',seconds:50,wave:'8887b88abeddca9ac8cbbddcdcbcb99aa9a65cdcbcdeedccbceeacceeeaabccabcf931000000'},
  usuan1700076:{genre:'jazz',title:"Hard Boiled",artist:'Kevin MacLeod',source:"Hard Boiled.mp3",commons:'96',seconds:181,wave:'caa99788a878988797aadddcdcdcbcdccceaed9ca8a788a8789897cbebeddceadc9deface700'},
  usuan1500074:{genre:'acoustic',title:"Fretless",artist:'Kevin MacLeod',source:"Fretless.mp3",commons:'38',seconds:336,wave:'cacbbbbaccccdaaaacbdccababccdbecfedcdcddbbba899baaaaedeedccccddddeeeeccdde30'},
  usuan1100607:{genre:'rainy',title:"Lamentation",artist:'Kevin MacLeod',source:"Lamentation.mp3",commons:'f1',seconds:197,wave:'74466472777666566854525634b6865299bb7799b87968588596bfac9c89897d8c7888161000'},
  usuan1500025:{genre:'acoustic',title:"Daily Beetle",artist:'Kevin MacLeod',source:"Daily Beetle.mp3",commons:'c0',seconds:316,wave:'8888aaaaabaaccbbbbbcccd9898bbcbcdcccdccdfcbabcbccddaaaccbccccddeddddfddefe00'},
  usuan1600023:{genre:'acoustic',title:"Carpe Diem",artist:'Kevin MacLeod',source:"Carpe Diem.mp3",commons:'6f',seconds:295,wave:'569cccdcffeebfebcccdcdceebfdbcccccdbcdbcbbcbdcedcfebcccdcfeedced764555656540'},
  usuan1100786:{genre:'classical',title:"Gymnopedie No. 2",artist:'Kevin MacLeod',source:"Gymnopedie No 2.mp3",commons:'20',seconds:159,wave:'4355554644545445998b7f7996445598aa7d56953454486447753259cadab835434443444100'},
  usuan1100785:{genre:'classical',title:"Gymnopedie No. 3",artist:'Kevin MacLeod',source:"Gymnopedie No 3.mp3",commons:'18',seconds:145,wave:'465787efa965745589a9a45456483479643376beda9a8975564679a564778765774323342100'},
  usuan1100528:{genre:'cafe',title:"Smooth Move",artist:'Kevin MacLeod',source:"Smooth Move.mp3",commons:'79',seconds:64,wave:'effffeffffeededddeedeeeedddddcddcddddeeffffefeeededddeeeedeeeecddcdcddddddde'},
  usuan1100123:{genre:'jazz',title:"Opportunity Walks",artist:'Kevin MacLeod',source:"Opportunity Walks.mp3",commons:'b7',seconds:161,wave:'1248867867787789bb988879869ba899b998b7bba9ac9c8fa6897868667a7a9bbaba66988a81'},
  usuan1500039:{genre:'cafe',title:"Pyro Flow",artist:'Kevin MacLeod',source:"Pyro Flow.mp3",commons:'24',seconds:234,wave:'cccdccbbbedddc9cccdbdaccdfcdccaccdacacedecdbcbaaabbb8a9a8b6bdeedecccdcfceb80'},
  usuan2000004:{genre:'acoustic',title:"Island Meet and Greet",artist:'Kevin MacLeod',source:"Island Meet and Greet.mp3",seconds:216,wave:'bdbbcbaccbbbc8acbaba9babbbaabbbcc8aaaa99accaccabaaaab8bcbcbcadeddfbcfededf10'},
  usuan1400048:{genre:'acoustic',title:"Electro Cabello",artist:'Kevin MacLeod',source:"Electro Cabello.mp3",commons:'a0',seconds:190,wave:'9a9aa9a99a8aa9a9aa8699a9a9a99aa9a9af89a9a9a99a99a9a9ab9b99a9a69a9a99a9aa9a90'},
  usuan1700073:{genre:'jazz',title:"Crinoline Dreams",artist:'Kevin MacLeod',source:"Crinoline Dreams.mp3",commons:'ae',seconds:246,wave:'ccbebedcebdddefeccdffeeceecedccdcdbcdeccdecedddcdfeddfeedcddccdbbdcfbcdcddc0'},
  usuan1500022:{genre:'jazz',title:"Hep Cats",artist:'Kevin MacLeod',source:"Hep Cats.mp3",commons:'7b',seconds:250,wave:'cabbbafcbdcbdbaadbbebbecbdbbceccecbdbadbbbebbcbacbadbbbbaacbaebadbadcccecca0'},
  usuan1100659:{genre:'rainy',title:"Dopplerette",artist:'Kevin MacLeod',source:"Dopplerette.mp3",commons:'c4',seconds:44,wave:'000047775666876647989668778bfc99a8789aa65578766de857bb86bcb64579779973400000'},
  usuan1100303:{genre:'classical',title:"Brandenburg Concerto No. 4 in G, Movement I (Allegro), BWV 1049",artist:'Kevin MacLeod',source:"Brandenburg No4-1 BWV1049.mp3",commons:'ff',seconds:437,wave:'778aa8a9ab8abdc77587489788cca998abcbbaaec588778adcdccbdbaaac889ba8bcbc9bcef4'},
  usuan1500058:{genre:'jazz',title:"Spy Glass",artist:'Kevin MacLeod',source:"Spy Glass.mp3",commons:'7c',seconds:226,wave:'9c39a9bd87bb18b898ca9997d9c87ac3db2da1998a8daa988fabbabd9accdc2bb7ca99aae710'},
  usuan2000018:{genre:'classical',title:"Canon In D Interstellar Mix",artist:'Kevin MacLeod',source:"Canon In D Interstellar Mix.mp3",seconds:287,wave:'b9aa9cbcdcccbdcddccddcbcaacccdbca9dcbdbeeeeeeccddcdccccdccdbddcdedfeffeefeb0'},
  usuan1500028:{genre:'cafe',title:"Carnivale Intrigue",artist:'Kevin MacLeod',source:"Carnivale Intrigue.mp3",commons:'54',seconds:199,wave:'edeeeeeffeeeeeeeeeeeededdeeeeeeeeeeeeeeeeeefffeffeeeee594cfeeffeefeffffff940'},
  usuan1100481:{genre:'rainy',title:"Dissappointment",artist:'Kevin MacLeod',source:"Dissappointment.mp3",commons:'d4',seconds:118,wave:'0aba88c898cb96cb9a7ece9cfda8eba8cab88b9aa8a899caa87cac8acb8b89987499dcaa6430'},
  usuan1100309:{genre:'jazz',title:"Bass Soli",artist:'Kevin MacLeod',source:"Bass Soli.mp3",commons:'22',seconds:65,wave:'99afc768b7598984896b8586648b64c4a57864f8876b89b6776e74a7cb7a7da6321111111000'},
  usuan1100131:{genre:'jazz',title:"No Good Layabout",artist:'Kevin MacLeod',source:"NoGoodLayabout.mp3",commons:'56',seconds:186,wave:'98698a989886989beb9cc8887a89adcbdee8b8c98bdbfcc98a899b997989fcbcc9a8b88aaa20'},
  usuan1100128:{genre:'jazz',title:"Off to Osaka",artist:'Kevin MacLeod',source:"Off to Osaka.mp3",commons:'02',seconds:109,wave:'766777677787779c798a98788667787b98aa7ba887898999787877886887c8989bc7df974100'},
  usuan1100465:{genre:'classical',title:"The Rule",artist:'Kevin MacLeod',source:"The Rule.mp3",commons:'06',seconds:56,wave:'4334434445425544654578566655569b999a9aa78799a978aaaaaaaccbab89b98987abf72100'},
  usuan1900053:{genre:'rainy',title:"The Ice Giants",artist:'Kevin MacLeod',source:"The Ice Giants.mp3",seconds:44,wave:'553676899834556a79cd8576556656656554776579766768899aa975768ba9cfcef300000000'},
  usuan2100025:{genre:'classical',title:"Fox Tale Waltz Part 1 Instrumental",artist:'Kevin MacLeod',source:"Fox Tale Waltz Part 1 Instrumental.mp3",seconds:429,wave:'afa6555555576577777777865556777778776555555555555555688aebaf9ceaea7555558760'},
  usuan1100795:{genre:'jazz',title:"Covert Affair",artist:'Kevin MacLeod',source:"Covert Affair.mp3",commons:'32',seconds:194,wave:'9bbbcaccacccedab9babcbbcbbdcddca99bbccbeda88fec8966bc8acacabcbcbaadbcaaaa320'},
  usuan1100767:{genre:'cafe',title:"Private Eye",artist:'Kevin MacLeod',source:"Private Eye.mp3",commons:'c3',seconds:75,wave:'06aabe9ecb9dcccccadccc999acbbdcfabdbf8a7ab89bcbbebbbdbdadfce9decab6535000000'},
  usuan1100542:{genre:'cafe',title:"Dirt Rhodes",artist:'Kevin MacLeod',source:"Dirt Rhodes.mp3",commons:'a3',seconds:120,wave:'9999889cca99aaacdaba998777877898a9886cfbab99cdb9ba8ca999899b99a9999766611100'},
  usuan1900030:{genre:'jazz',title:"Study And Relax",artist:'Kevin MacLeod',source:"Study And Relax.mp3",seconds:223,wave:'eecbdccaddfccecdcdbbcabdb8bceccdccccddcbcccc9bacbcb99abedc9fedbbbbbacb9ae600'},
  usuan1100863:{genre:'jazz',title:"Cool Vibes",artist:'Kevin MacLeod',source:"Cool Vibes.mp3",commons:'68',seconds:218,wave:'dadbd8ccc998b76ac8c8a9a9b997cc8dcc8bd9cae989b9b77958e9b9b78797a9a989a89af100'},
  usuan1700075:{genre:'jazz',title:"Deuces",artist:'Kevin MacLeod',source:"Deuces.mp3",commons:'77',seconds:190,wave:'9ab9bbfdaabcdbcaaacdcadbbcbedbdda9a9bbedcaccdabaabcdcbcabacceaddb8a9bbfce400'},
  usuan1100298:{genre:'classical',title:"Cello Suite #1 in G - Prelude",artist:'Kevin MacLeod',source:"Cello Suite 1 in G - Prelude.mp3",seconds:128,wave:'9888acabaadcad8b79989989bc878bc8dfdbaf9766aaac9aa8cbcb9bcba9aebb97adb8821000'},
  usuan1100689:{genre:'classical',title:"Prelude in C (BWV 846)",artist:'Kevin MacLeod',source:"Prelude in C - BWV 846.mp3",commons:'ac',seconds:178,wave:'abb9dbaa9888ababbafc9ccba9cbbab879c9bac989a8ed897888bbddad9acbda9ccb8c997110'},
  usuan1900047:{genre:'rainy',title:"Night Vigil",artist:'Kevin MacLeod',source:"Night Vigil.mp3",seconds:288,wave:'28754795424587568853ec9dbfdb5adaeaeda846a8b9b7efe9abb8d123335666668765764310'},
  usuan1600063:{genre:'acoustic',title:"Rainbows",artist:'Kevin MacLeod',source:"Rainbows.mp3",commons:'b0',seconds:219,wave:'bcdccdddecdeedbdebedfdcec99989bcdbbdcdfdcececcdbecfdcfb9a98a9dfccedeeddee700'},
  usuan1100360:{genre:'jazz',title:"Vibe Ace",artist:'Kevin MacLeod',source:"Vibe Ace.mp3",commons:'3a',seconds:61,wave:'648798878b88999aaefcaff9cdbfdeeeade9d9ccdbecbe5ecabcceccbdbfaaddbeecc9ecab10'},
  usuan1100281:{genre:'jazz',title:"Cool Blast",artist:'Kevin MacLeod',source:"Cool Blast.mp3",commons:'69',seconds:76,wave:'55399bab59aa988aaa9ebb9979a897bae8f9ad97aba778889cadaa699a889aacbe8ab97ca620'},
  usuan1700014:{genre:'jazz',title:"Poppers and Prosecco",artist:'Kevin MacLeod',source:"Poppers and Prosecco.mp3",commons:'60',seconds:193,wave:'ed89ad99dbaba99add8efba9bbacb98bfdbbaac9be6aacab8aab989b9b87cab9ab688aa9c920'},
  signstonowhere:{genre:'jazz',title:'Signs To Nowhere',artist:'Shane Ivers',credit:'https://www.silvermansound.com',seconds:210,wave:'9b8cbc9ebcbdacbdccebbbcadcdbbbdeddebbcdcdebbabab9cbdbdbdcdbdadbdcf764d789730'},
 };

// Only numeric provider IDs are stored. Render the official Apple player
// in its own origin. No provider audio enters the local clip or export path.
const isAppleSong=id=>typeof id==='string'&&/^apple:[1-9][0-9]{3,11}$/.test(id);
const journalPicks=[
 [1219218446,'밤편지','아이유'],[1712422865,'Cruel Summer','Taylor Swift'],
 [1709554997,'Standing Next to You','정국'],[1781140575,'Supernova','aespa']
];
const appleSongs=new Map(journalPicks.map(([id,title,artist])=>{
 const track='apple:'+id;
 return [track,{track,title,artist}];
}));

function studioOriginal(song){
 return 'https://incompetech.com/music/royalty-free/mp3-royaltyfree/'+encodeURIComponent(song.source);
}
// Songs that need a credit: source streams from Incompetech; credit names the site of a locally hosted artist.
const creditedSong=id=>!!(journalTracks[id]?.source||journalTracks[id]?.credit);
function musicCredit(id){
 const local=journalTracks[id];
 const credit=make('span','music-credit tiny');
 // This artist asks for one exact line. Slide posts keep it in ⋯ with the other credits.
 if(local.credit){
  credit.append('Music: '+local.title+' by '+local.artist+' - ',newTabLink(local.credit,local.credit,''));
 }else credit.append(newTabLink(studioOriginal(local),local.artist,''));
 credit.append(
  ' · ',newTabLink('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0',''),' · 일부만 사용');
 return credit;
}
function journalSong(id){
 if(isAppleSong(id))return appleSongs.get(id)||{title:'Apple Music',artist:'Apple Music'};
 return Object.hasOwn(journalTracks,id)?journalTracks[id]:null;
}
// Retirement is a discovery rule, not a deletion or change to a saved ID.
// Legacy entries and licenses stay valid; these songs cannot be selected anew.
const retiredJournalSong=id=>/kevin\s+ma?cleod/i.test(journalSong(id)?.artist||'');
function availableJournalTracks(ids){return ids.filter(id=>!retiredJournalSong(id))}
// Public song metadata, kept for as long as the server keeps its own copy. Equal requests
// share one read; failed, cancelled and empty ones are asked again.
const journalCatalogReads=new Map(),journalCatalogLife=15*60*1000;
const journalCatalogKey=params=>String(new URLSearchParams(params));
function journalCatalogKept(params){
 const kept=journalCatalogReads.get(journalCatalogKey(params));
 return kept&&Date.now()-kept.at<journalCatalogLife?kept:null;
}
function journalCatalog(params,signal){
 const kept=journalCatalogKept(params);if(kept)return kept.read;
 const key=journalCatalogKey(params),entry={at:Date.now()};
 const forget=()=>{if(journalCatalogReads.get(key)===entry)journalCatalogReads.delete(key)};
 signal?.addEventListener('abort',forget,{once:true});
 entry.read=readJournalCatalog(key,signal).then(result=>{
  if(result.songs.length<(params.chart==='trending'?4:1))forget();
  return result;
 },error=>{forget();throw error}).finally(()=>signal?.removeEventListener('abort',forget));
 journalCatalogReads.delete(key);journalCatalogReads.set(key,entry);
 if(journalCatalogReads.size>40)journalCatalogReads.delete(journalCatalogReads.keys().next().value);
 return entry.read;
}
async function readJournalCatalog(key,signal){
 const data=await studioJsonRequest('diary/music?'+key,undefined,undefined,{noStore:true,signal});
 const songs=(data.items||[]).filter(item=>isAppleSong(item.track)&&item.title);
 for(const song of songs)appleSongs.set(song.track,song);
 return {songs:songs.filter(song=>!retiredJournalSong(song.track)),dates:data.dates,ranked:data.ranked===true};
}
async function resolveJournalSongs(ids){
 const missing=[...new Set(ids)].filter(id=>isAppleSong(id)&&!appleSongs.has(id));
 for(let n=0;n<missing.length;n+=25){
  await journalCatalog({ids:missing.slice(n,n+25).map(id=>id.slice(6)).join(',')});
 }
}
function appleFrameTitle(id){
 const song=journalSong(id);
 return [...new Set(['Apple Music',song.title,song.artist].filter(Boolean))].join(' · ');
}
function warmAppleMusic(){
 // Initiate the connection only when a user opens music or has an Apple
 // attachment. Do not load a player for every search result.
 if(globalThis.studioSampleSession||document.head.querySelector('link[data-journal-apple-warm]'))return;
 const connection=document.createElement('link');
 connection.rel='preconnect';connection.href='https://embed.music.apple.com';
 connection.dataset.journalAppleWarm='';document.head.append(connection);
}
function appleFrame(id){
 if(!isAppleSong(id))throw Error('음악 번호를 확인해 주세요.');
 if(globalThis.studioSampleSession){
  const player=document.createElement('audio');
  player.controls=true;player.preload='metadata';player.title='샘플 음악';player.style.maxWidth='100%';
  player.src=studioSampleSong();return player;
 }
 warmAppleMusic();
 const frame=document.createElement('iframe');
 frame.loading='eager';frame.title=appleFrameTitle(id);
 frame.src='https://embed.music.apple.com/us/song/'+id.slice(6);
 frame.allow='encrypted-media';frame.referrerPolicy='no-referrer';frame.height='175';
 return frame;
}
function applePlayer(){
 const box=document.createElement('div');
 box.className='journal-apple-player';
 return box;
}
// Refresh metadata without reloading an open player. Removing the frame stops Apple's audio.
function showApple(box,id){
 if(globalThis.studioSampleSession&&box.dataset.track!==id)box.querySelector('audio')?.pause();
 if(!id){
  // Restore parent focus before detaching a focused player so the next
  // embedded Play action can interrupt other audio after scrolling back.
  if(box.firstElementChild===document.activeElement)box.firstElementChild?.blur();
  box.replaceChildren();box.removeAttribute('aria-busy');delete box.dataset.track;return;
 }
 if(box.dataset.track!==id){
  const player=appleFrame(id);
  if(player.tagName==='IFRAME'){
   box.setAttribute('aria-busy','true');
   player.addEventListener('load',()=>{if(box.firstElementChild===player)box.removeAttribute('aria-busy')},{once:true});
  }
  box.replaceChildren(player);box.dataset.track=id;
 }else box.firstElementChild.title=appleFrameTitle(id);
}

// The editor and feed share a closed-by-default attachment; the catalog preview remains separate.
function mountJournalMusic(controls,credits,id,b,onPlay,onChoose,onAppleToggle){
 if(isAppleSong(id)){
  const slot=applePlayer();
  const player=document.createElement('div');
  player.className='journal-apple-attachment journal-music-player';
  const title=b('',()=>onAppleToggle?onAppleToggle(!isExpanded()):setExpanded(!isExpanded()),'journal-apple-toggle');
  const songName=document.createElement('span');title.append(songName);
  const isExpanded=()=>title.getAttribute('aria-expanded')==='true';
  function refresh(){
   songName.textContent=journalSong(id).title;
   title.title=appleFrameTitle(id);
   if(!slot.hidden)showApple(slot,id);
  }
  // Closing only folds the view. The frame stays mounted, so playback and position
  // continue, and its own play/pause button remains visible beside the title.
  function setExpanded(expanded){
   const mini=!expanded&&!!slot.dataset.track;
   slot.hidden=!expanded&&!mini;
   slot.classList.toggle('journal-apple-mini',mini);
   title.setAttribute('aria-expanded',String(expanded));
   refresh();
  }
  function stop(){showApple(slot,null);setExpanded(false)}
  player.addEventListener('journal-stop',stop);
  player.append(title,slot);
  controls.prepend(player);
  setExpanded(false);
  return {player,slot,title,refresh,setExpanded,stop};
 }
 const button=b('',onPlay,'journal-song'),action=document.createElement('span');
 const player=onChoose?document.createElement('div'):button;
 const title=onChoose?b('',onChoose,'journal-song-title'):document.createElement('span');
 title.textContent=journalSong(id).title;
 action.setAttribute('aria-hidden','true');
 if(onChoose){
  title.setAttribute('aria-haspopup','dialog');
  title.title=title.textContent+' · 음악 선택';
  player.className='journal-song-editor';
  button.append(action);
  player.append(button,title);
 }else button.append(title,action);
 player.classList.add('journal-music-player');
 controls.prepend(player);
 if(creditedSong(id))credits.append(musicCredit(id));
 return {player,button,action,title};
}

function journalClipStart(total,length,seconds){
 return Math.round(Math.max(0,Math.min(Math.max(0,total-length),seconds)));
}
function journalClipPointerStart(total,length,pointer,grabOffset){
 return journalClipStart(total,length,pointer*total-grabOffset);
}
function journalClipSources(track,song){
 if(globalThis.studioSampleSession)return [studioSampleSong(song.seconds)];
 if(!song.source)return ['/static/journal/'+track+'.mp3'];
 const original=studioOriginal(song);
 if(!song.commons)return [original];
 const name=encodeURIComponent(song.title.replaceAll(' ','_'))+'_%28ISRC_'+track.toUpperCase()+'%29.mp3';
 return ['https://upload.wikimedia.org/wikipedia/commons/'+song.commons[0]+'/'+song.commons+'/'+name,original];
}
async function playJournalClip(audio,clip,isCurrent,position=clip.start||0){
 const song=journalSong(clip.track);
 if(!song||isAppleSong(clip.track))throw Error('음원을 사용할 수 없어요.');
 const sources=journalClipSources(clip.track,song);
 // Reuse a successfully loaded source when replaying the same clip.
 if(!audio.error&&sources[1]&&audio.dataset.source===sources[1])sources.reverse();
 for(const src of sources){
  let timer;
  try{
   if(audio.error||audio.dataset.source!==src){
    audio.dataset.track=clip.track;audio.dataset.source=src;audio.src=src;
   }
   audio.currentTime=position;
   // Start inside the tap. Bound stalled hosts even when no error event arrives.
   await Promise.race([audio.play(),new Promise((_,reject)=>{
    timer=setTimeout(()=>reject(Error('음원 응답 지연')),15000);
   })]);
   return;
  }catch(err){
   if(!isCurrent()||err.name==='AbortError'||err.name==='NotAllowedError'||src===sources.at(-1))throw err;
  }finally{clearTimeout(timer)}
 }
}
function loopJournalClip(audio,clip){
 if(clip?.length&&audio.currentTime>=clip.start+clip.length)audio.currentTime=clip.start;
}

function journalMusic(node,b,initial,changed,active,recommend,preferences){
 const tracks=journalTracks;
 let editing=false;
 const time=s=>Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
 const duration=choice=>choice.length||journalSong(choice.track).seconds;
 const range=choice=>choice.length?time(choice.start)+' – '+time(choice.start+choice.length):'전체 곡';
 let selection={},draft={},playing=null,frame=0,playVersion=0,loading=false;
 const applePreview=applePlayer();
 let previewButton=null;
 if(initial?.track&&journalSong(initial.track)){
  selection={track:initial.track};
  if(initial.length)Object.assign(selection,{start:initial.start,length:initial.length});
 }
 const panel=node('div','','journal-music'),audio=node('audio'),sheet=node('dialog','','music-sheet');
 const toggle=b('음악',open),credit=node('div','','journal-song-credit'),notice=node('p','','tiny');
 const heading=node('div','','music-heading'),title=node('h3','음악 선택');
 const cancel=b('취소',()=>sheet.close(),'music-cancel'), done=b('완료',()=>commit(draft),'music-confirm');
 const handle=b('',()=>setExpandedSheet(!sheet.classList.contains('music-expanded')),'music-sheet-handle');
 handle.type='button';
 function setExpandedSheet(expanded){
  sheet.classList.toggle('music-expanded',expanded);
  handle.setAttribute('aria-expanded',String(expanded));
  handle.setAttribute('aria-label',expanded?'음악 선택창 축소':'음악 선택창 확대');
 }
 let sheetDrag=null,ignoreHandleClick=false;
 setExpandedSheet(false);
 // The title row drags like the handle. A centred desktop dialog has no handle and does not move.
 for(const grip of [handle,heading]){
  grip.addEventListener('pointerdown',event=>{
   if(event.button!==0||sheetDrag||grip===heading&&event.target.closest('button')||getComputedStyle(handle).display==='none')return;
   ignoreHandleClick=false;
   sheetDrag={id:event.pointerId,y:event.clientY,height:sheet.getBoundingClientRect().height};
   grip.setPointerCapture(event.pointerId);
  });
  grip.addEventListener('pointermove',event=>{
   if(sheetDrag?.id!==event.pointerId)return;
   const delta=sheetDrag.y-event.clientY;
   if(Math.abs(delta)>6)ignoreHandleClick=true;
   if(ignoreHandleClick)sheet.style.setProperty('--music-drag-height',Math.max(0,sheetDrag.height+delta)+'px');
  });
  for(const type of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(type,finishSheetDrag);
 }
 function finishSheetDrag(event){
  if(sheetDrag?.id!==event.pointerId)return;
  const delta=sheetDrag.y-event.clientY;
  sheetDrag=null;sheet.style.removeProperty('--music-drag-height');
  if(event.type==='pointerup'&&Math.abs(delta)>24)setExpandedSheet(delta>0);
 }
 handle.addEventListener('click',event=>{
  if(!ignoreHandleClick||event.detail===0)return;
  ignoreHandleClick=false;event.stopImmediatePropagation();
 },true);
 const search=node('input'),list=node('div','','music-list'),empty=node('p','검색 결과가 없어요.','tiny');
 const contents=node('div','','music-results'),library=node('div','','music-library'),back=b('‹ 곡 목록',browse,'music-back');
 const current=node('div','','music-current'),clipPlay=b('',()=>play(draft),'music-play');
 const hint=node('span','파형에서 선택 영역을 드래그하세요','tiny');
 const editor=node('div','','music-clip'),lengths=node('div','','music-lengths'),wave=node('div','','music-wave');
 const bars=node('div','','music-bars'),slider=node('input'),windowBox=node('span','','music-window');
 const cursor=node('span','','music-cursor'),interval=node('output'),timeline=node('div','','music-timeline'),totalTime=node('span'),error=node('p','','tiny');
 timeline.append(node('span','0:00'),interval,totalTime);
 const rows=[],clipControls=node('div'),external=node('div');
 const progress=node('p','','tiny');progress.setAttribute('role','status');
 let searchTimer,searchVersion=0,searchRead=null;
 const fade=journalAudioFade(audio);
 const ids=name=>{
  const stored=preferences.get(name,[]);
  return Array.isArray(stored)?[...new Set(stored.filter(id=>typeof id==='string'&&journalSong(id))
   .map(id=>journalTracks[id]?.replacement||id))]:[];
 };
 const favorites=new Set(ids('favorites'));
 let recent=ids('recent');
 // Keep the genre key distinct from free-text searches for the same word.
 const categories={
  all:{label:'All',source:'all'},trending:{label:'Trending Now',source:'trending'},apple:{label:'Apple Music',source:'apple'},
  studio:{label:'Studio',source:'studio'},
  favorites:{label:'Favorites',source:'personal'},recent:{label:'Recent',source:'personal'},
  kr:{label:'K-Pop',source:'chart'},us:{label:'Pop',source:'chart'},
  soundtrack:{label:'Soundtrack',source:'local',ko:'사운드트랙'},
  jazz:{label:'Jazz',source:'genre',ko:'재즈'},
  bossaNova:{label:'Bossa Nova',source:'genre',ko:'보사노바'},
  lofi:{label:'Lo-fi',source:'genre',ko:'로파이'},
  piano:{label:'Piano',source:'local',ko:'피아노'},
  classical:{label:'Classical',source:'local',ko:'클래식'},
  acoustic:{label:'Acoustic',source:'local',ko:'어쿠스틱'},
  cafe:{label:'Café Music',source:'local',ko:'카페'},
  happy:{label:'Happy',source:'local'},calm:{label:'Calm',source:'local'},
  rainy:{label:'Rainy',source:'local'},worship:{label:'Worship',source:'local'}
 };
 const genres=Object.entries(categories).filter(([,item])=>['chart','genre','local'].includes(item.source));
 const tools=node('div','','music-discovery');
 const artists=['아이유','정국','Taylor Swift','aespa','BTS','Bruno Mars','IVE','Ariana Grande','Billie Eilish',
  'Ed Sheeran','ROSÉ','Mariah Carey','아일릿','베스티','Wham!','코드 쿤스트','리센느','NMIXX','이루마'];
 // The three navigation tabs select a collection. Source, genre and artist are native
 // filters, not another row of navigation or shortcut buttons.
 function makeFacet(label,choices,first='모든 '+label){
  const select=node('select','','music-facet');
  select.setAttribute('aria-label','음악 '+label);
  if(first)select.add(new Option(first,''));
  for(const [key,name] of choices)select.add(new Option(name,key));
  return select;
 }
 const genre=makeFacet('장르',genres.map(([key,item])=>[key,item.label]),'장르 전체');
 const artist=makeFacet('가수',artists.map(name=>[name,name]),'가수 전체');
 const source=makeFacet('음원',[['all','음원 전체'],['apple','Apple Music'],['studio','Studio']],'');
 const personalCollection=makeFacet('내 음악',[['favorites','즐겨찾기'],['recent','최근 재생']],'');
 const facets=node('div','','music-facets');
 facets.append(source,genre,artist,personalCollection);
 genre.onchange=artist.onchange=event=>{
  pause();(event.target===genre?artist:genre).value='';
  if(filter!=='studio')search.value='';
  refreshLibrary();
 };
 source.onchange=()=>selectFilter(source.value);
 personalCollection.onchange=()=>selectFilter(personalCollection.value);
 const more=b('',loadMore,'music-more studio-fold');
 more.title='곡 더 보기';more.setAttribute('aria-label',more.title);
 more.hidden=true;
 const normalize=text=>text.toLowerCase().replace(/é/g,'e').replace(/[\s-]+/g,'');
 const filters=node('div','','music-filters'),volume=node('input'),level=node('output');
 const volumeRow=node('label','음악 음량','music-volume');
 const sound=b('',()=>showVolume(volumeRow.hidden),'music-sound');
 const svgNS='http://www.w3.org/2000/svg',speaker=document.createElementNS(svgNS,'svg');
 speaker.setAttribute('viewBox','0 0 24 24');speaker.setAttribute('aria-hidden','true');
 const outline=document.createElementNS(svgNS,'path');
 outline.setAttribute('d','M3 9h4l5-4v14l-5-4H3z M16 8a6 6 0 0 1 0 8 M19 5a10 10 0 0 1 0 14');
 speaker.append(outline);sound.append(speaker);
 sound.setAttribute('aria-label','음량 설정');
 function showVolume(open){
  volumeRow.hidden=!open;sound.setAttribute('aria-expanded',String(open));
 }
 showVolume(false);
 sheet.addEventListener('pointerdown',event=>{
  if(!sound.contains(event.target)&&!volumeRow.contains(event.target))showVolume(false);
 });
 sheet.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!volumeRow.hidden){
   event.preventDefault();showVolume(false);sound.focus();
  }
 });
 let filter='all',suggested='';
 volume.type='range';volume.min=0;volume.max=100;volume.value=preferences.get('volume',40);
 volume.setAttribute('aria-label','음악 음량');
 volume.oninput=()=>{fade.cancel();audio.volume=Number(volume.value)/100;level.textContent=volume.value+'%'};
 volume.onchange=()=>preferences.set('volume',Number(volume.value));
 volumeRow.append(volume,level);volume.oninput();audio.preload='none';
 for(const [id,label] of [['all','All'],['trending','Trending'],['personal','My Music']]){
  const chip=b(label,()=>selectFilter(id==='personal'?'favorites':id),'music-length');
  chip.dataset.filter=id;chip.setAttribute('aria-label',label);
  filters.append(chip);
 }
 sheet.setAttribute('aria-label','음악 선택');
 cancel.setAttribute('aria-label','취소');
 journalMediaLabel(toggle,'music','음악');
 toggle.setAttribute('aria-haspopup','dialog');
 search.type='search';search.maxLength=100;search.placeholder='곡명·가수 검색';search.setAttribute('aria-label','음악 검색');
 slider.type='range';slider.min=0;slider.step=1;slider.setAttribute('aria-label','음악 시작 지점');
 bars.setAttribute('aria-hidden','true');
 error.setAttribute('role','alert');notice.setAttribute('role','alert');
 function artwork(id){
  const song=journalSong(id);
  if(song.art){
   const image=node('img','','music-cover');image.alt='';image.loading='lazy';image.referrerPolicy='no-referrer';
   image.src=song.art;return image;
  }
  const art=node('span','','music-cover');art.dataset.track=id;
  if(song.genre)art.dataset.genre=song.genre;
  art.setAttribute('aria-hidden','true');return art;
 }
 function description(id,subtitle){
  const text=node('span','','music-copy');
  text.append(node('strong',journalSong(id).title),node('span',subtitle));return text;
 }
 function setPlay(button,id){
  const busy=playing?.track===id&&loading;
  const on=playing?.track===id&&!busy&&!audio.paused;
  button.setAttribute('aria-busy',String(busy));
  button.setAttribute('aria-pressed',String(on));
  button.setAttribute('aria-label',journalSong(id).title+(busy?' 불러오는 중 · 취소':on?' 일시정지':' 미리 듣기'));
 }
 function updatePlay(){
  for(const row of rows){
   if(isAppleSong(row.id))continue;
   setPlay(row.listen,row.id);
   if(!editing&&row.id===playing?.track&&creditedSong(row.id)){
    if(!row.credit){row.credit=musicCredit(row.id);row.row.append(row.credit)}
   }else if(row.credit){row.credit.remove();row.credit=null}
  }
  if(attached.button)setPlay(attached.button,selection.track);
  if(editing&&!isAppleSong(draft.track))setPlay(clipPlay,draft.track);
 }
 function pause(){
  playVersion++;loading=false;
  if(previewButton){
   showApple(applePreview,null);applePreview.remove();
   previewButton.setAttribute('aria-expanded','false');previewButton=null;
  }
  cancelAnimationFrame(frame);fade.cancel();if(activeJournalPreview===pause)activeJournalPreview=null;playing=null;audio.pause();cursor.hidden=true;updatePlay();
 }
 function beginPreview(){
  pause();notice.textContent=error.textContent='';
  document.dispatchEvent(new Event('studio:journal-preview'));
  document.dispatchEvent(new Event('studio:journal-playback'));
  activeJournalPreview=pause;
 }
 function tick(){
  if(!playing||audio.paused)return;
  if(!active()||!panel.isConnected){pause();return}
  loopClip();
  cursor.hidden=!sheet.open||playing.track!==draft.track;
  cursor.style.left=Math.min(100,audio.currentTime/journalSong(playing.track).seconds*100)+'%';
  frame=requestAnimationFrame(tick);
 }
 function play(choice){
  if(playing?.track===choice.track){pause();return}
  beginPreview();
  const version=playVersion,isCurrent=()=>version===playVersion&&panel.isConnected&&active();
  playing=choice;loading=true;audio.volume=0;updatePlay();
  playJournalClip(audio,choice,isCurrent).then(()=>{
   if(!isCurrent())return;
   loading=false;updatePlay();fade.to(Number(volume.value)/100);
  }).catch(err=>{
   if(!isCurrent())return;
   pause();
   if(err.name!=='AbortError')(sheet.open?error:notice).textContent='음악을 재생할 수 없어요. 다시 시도해 주세요.';
  });
 }
 audio.onplaying=()=>{cancelAnimationFrame(frame);updatePlay();tick()};
 audio.onpause=()=>{if(audio.paused&&!loading&&playing)pause()};
 audio.onended=()=>pause();
 function loopClip(){
  loopJournalClip(audio,playing);
 }
 audio.ontimeupdate=loopClip;
 function browse(){
  clipPlay.disabled=false;pause();external.replaceChildren();editing=false;draft={...selection};
  title.textContent='음악 선택';showVolume(false);sound.hidden=filter==='apple';library.hidden=false;editor.hidden=done.hidden=true;
  error.textContent='';
  if(sheet.open){
   contents.scrollTop=libraryTop;
   const row=rows.find(r=>r.id===lastPick);
   (row&&!row.row.hidden?row.pick:search).focus({preventScroll:true});
  }
 }
 let lastPick='',libraryTop=0;
 // A retired clip opens as the same passage of the full recording.
 function currentTrack(choice){
  const replacement=tracks[choice.track]?.replacement;
  return !replacement?choice:choice.length?{...choice,track:replacement}:{track:replacement,start:0,length:tracks[choice.track].seconds};
 }
 function edit(choice){
  choice=currentTrack(choice);
  lastPick=choice.track;libraryTop=contents.scrollTop;
  showVolume(false);
  pause();
  draft=choice;editing=true;
  const apple=isAppleSong(draft.track);
  title.textContent=apple?'음악 선택':'구간 선택';library.hidden=true;editor.hidden=done.hidden=false;
  clipControls.hidden=sound.hidden=apple;
  done.disabled=false;
  if(apple){
   const player=applePlayer();showApple(player,draft.track);
   const song=journalSong(draft.track);
   external.replaceChildren(description(draft.track,song.artist),player);
   sheet.scrollTop=0;done.focus({preventScroll:true});return;
  }
  current.replaceChildren(artwork(draft.track),description(draft.track,journalSong(draft.track).artist||'Blissful Studio'),clipPlay);
  if(creditedSong(draft.track))external.replaceChildren(musicCredit(draft.track));else external.replaceChildren();
  paint();updatePlay();sheet.scrollTop=0;clipPlay.focus({preventScroll:true});
 }
 // One press adds the song. Pressing the song already chosen opens its passage.
 function choose(id){
  if(id===selection.track)edit({...selection});
  else commit(isAppleSong(id)?{track:id}:currentTrack({track:id,start:0,length:10}));
 }
 function preview(id,button){
  if(!isAppleSong(id)){play(draft.track===id?draft:{track:id});return}
  if(button===previewButton){pause();return}
  // Apple's own Play control stays in its frame. Opening a preview does
  // not change the draft, the attached track or the recent song list.
  beginPreview();previewButton=button;
  button.setAttribute('aria-expanded','true');
  button.parentElement.append(applePreview);showApple(applePreview,id);
  applePreview.scrollIntoView({block:'nearest'});
 }
 // Keep search and genre filtering over the full catalog while bounding DOM work.
 const batchSize=30;
 let remaining=[];
 function renderCatalog(ids){
  ids=availableJournalTracks(ids);
  remaining=ids.slice(batchSize);
  renderRows(ids.slice(0,batchSize));
  more.hidden=!remaining.length;
 }
 function renderRows(ids,append=false,target=list){
  if(!append){rows.length=0;list.replaceChildren()}
  const seen=new Set(rows.map(row=>row.id));
  for(const id of ids){
   if(seen.has(id)||retiredJournalSong(id))continue;
   seen.add(id);
   const track=journalSong(id),apple=isAppleSong(id);
   const row=node('div','','music-row journal-track');
   const pick=b('',()=>choose(id),'music-pick');
   const listen=b(apple?'♫':'',()=>preview(id,listen),apple?'music-note':'music-play');
   const subtitle=apple?track.artist+' · Apple Music':(track.genre===suggested?'추천 · ':'')+(track.artist||track.mood||categories[track.genre].label+' · Studio')+' · '+time(track.seconds);
   pick.append(description(id,subtitle));
   const action=node('span','선택','music-pick-action');action.setAttribute('aria-hidden','true');
   pick.append(action);
   pick.setAttribute('aria-label',track.title+' 선택');
   pick.setAttribute('aria-pressed',String(id===selection.track));
   if(apple){
    listen.title=track.title+' · Apple Music 미리 듣기';
    listen.setAttribute('aria-label',listen.title);listen.setAttribute('aria-expanded','false');
   }else setPlay(listen,id);
   const star=b('',()=>{
    if(favorites.has(id))favorites.delete(id);else favorites.add(id);
    preferences.set('favorites',[...favorites]);paintStar();
    if(filter==='favorites'){pause();refreshLibrary()}
   },'music-star');
   function paintStar(){
    star.textContent=favorites.has(id)?'★':'☆';star.setAttribute('aria-pressed',String(favorites.has(id)));
   }
   paintStar();star.setAttribute('aria-label',track.title+' 즐겨찾기');
   row.append(listen,pick,star);
   rows.push({id,row,pick,listen});target.append(row);
  }
  empty.hidden=rows.length>0;
 }
 function loadMore(){
  const start=rows.length;
  renderRows(remaining.splice(0,batchSize),true);
  more.hidden=!remaining.length;
  rows[start]?.pick.focus();
 }
 const trends=node('section','','music-trending'),trendHeader=node('div','','music-trend-header');
 const trendTracks=node('div'),sources=node('p','','tiny');
 const date=node('time');
 let trending=[],dates=null,trendState='loading';
 trendHeader.append(node('strong','Trending Now'),date);
 trends.append(trendHeader,trendTracks);
 const recommendations=node('div'),studioTitle=node('strong','Studio','music-section-title');
 function showTrending(only=false){
  if(trending.length){
   const short=value=>value.slice(5).replace('-','.');
   date.textContent=short(dates.kr);date.dateTime=dates.kr;
   sources.textContent=globalThis.studioSampleSession?'샘플 목록':'Apple Music KR · '+dates.kr+' / Billboard Hot 100 · '+dates.billboard;
   date.title=sources.textContent;
   // The Trending Now tab scrolls through the full chart. Other tabs keep a short preview.
   renderRows(only?trending:trending.slice(0,4),true,trendTracks);
   if(only)trendTracks.append(sources);
   trends.hidden=false;
  }
  if(only){
   if(!trending.length)progress.textContent=trendState==='loading'?'순위를 불러오는 중…':'현재 순위를 확인할 수 없어요. Apple Music 검색을 이용해 주세요.';
   return;
  }
  recommendations.append(node('strong','추천곡','music-section-title'));
  renderRows(journalPicks.map(([id])=>'apple:'+id),true,recommendations);
 }
 // One snapshot per opening. Returning from the player keeps the same rows and scroll position.
 async function loadTrending(){
  const request=++chartRequest;trendState='loading';
  try{
   const {songs,dates:datesForRequest}=await journalCatalog({chart:'trending'});
   if(request!==chartRequest||!sheet.open||!active())return;
   if(songs.length<4||![datesForRequest?.kr,datesForRequest?.billboard].every(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)))throw Error('Chart unavailable');
   trendState='ready';
   const firstLoad=!trending.length;
   trending=songs.map(song=>song.track);
   dates=datesForRequest;
   if(filter==='trending'&&firstLoad&&!editing){refreshLibrary();return}
   // A later snapshot must not reset a list that is being scrolled or previewed.
   if(!editing&&!search.value.trim()&&!genre.value&&!artist.value&&['all','trending','apple'].includes(filter)
      &&!playing&&!previewButton&&!contents.scrollTop&&!contents.querySelector('.journal-track:focus-within'))refreshLibrary();
  }catch{
   // The last genuine snapshot, Apple search and local music remain available.
   if(request===chartRequest&&sheet.open&&active()){trendState='unavailable';if(filter==='trending'&&!trending.length&&!editing)refreshLibrary()}
  }
 }
 let chartRequest=0;
 function refreshLibrary(){
  remaining=[];clearTimeout(searchTimer);searchRead?.abort();searchRead=null;error.textContent='';
  const token=++searchVersion,term=search.value.trim();
  const valid=()=>token===searchVersion&&active()&&sheet.open;
  const personal=categories[filter].source==='personal',studio=filter==='studio',apple=filter==='apple',chartOnly=filter==='trending';
  const selected=categories[genre.value];
  const featured=!personal&&!studio&&!term&&!selected&&!artist.value;
  const tab=personal?'personal':chartOnly?'trending':'all';
  for(const chip of filters.children)chip.setAttribute('aria-pressed',String(tab===chip.dataset.filter));
  source.hidden=personal||chartOnly;genre.hidden=personal||chartOnly;
  artist.hidden=personal||studio||chartOnly;personalCollection.hidden=!personal;
  facets.hidden=chartOnly;
  if(personal)personalCollection.value=filter;else if(!chartOnly)source.value=filter;
  for(const option of genre.options){
   if(option.value)option.hidden=option.disabled=studio&&categories[option.value].source==='chart';
  }
  sound.hidden=apple||chartOnly;showVolume(false);
  search.placeholder=apple?'Apple Music 곡명·가수 검색':'곡명·가수 검색';
  progress.textContent='';contents.scrollTop=0;
  trends.hidden=true;studioTitle.hidden=!featured||apple;
  trendTracks.replaceChildren();recommendations.replaceChildren();
  if(chartOnly){studioTitle.hidden=true;renderCatalog([]);empty.hidden=true;showTrending(true);return}
  const preferred=preferences.get('preferredGenre','');
  const rank=id=>Number(tracks[id].genre===suggested)*4+Number(tracks[id].genre===preferred)*2+Number(recent.includes(id));
  const local=personal?[...(filter==='favorites'?favorites:recent)]:
   apple||artist.value?[]:Object.keys(tracks).filter(id=>{
    const song=tracks[id],category=categories[song.genre];
    return !song.replacement&&!retiredJournalSong(id)&&(!genre.value||genre.value===song.genre)&&
     [song.title,song.artist,song.mood,category.label,category.ko,journalMoods[song.genre]].some(text=>normalize(text||'').includes(normalize(term)));
   }).sort((a,b)=>{
    const popular=(tracks[b].streams||0)-(tracks[a].streams||0);
    return studio||selected?popular:rank(b)-rank(a)||popular;
   });
  // Avoid showing one order briefly and swapping the song under a user's tap.
  const discoverGenre=selected&&!studio;
  renderCatalog(discoverGenre?[]:personal?local.filter(id=>!isAppleSong(id)||appleSongs.has(id)):local);
  if(featured){showTrending();return}
  const params=selected?.source==='chart'?{chart:genre.value}:{q:artist.value||selected?.label||term};
  if(studio||personal&&!local.some(id=>isAppleSong(id)&&!appleSongs.has(id)))return;
  if(discoverGenre)params.genre=genre.value;
  empty.hidden=true;progress.textContent='Apple Music 검색 중…';
  const reading=searchRead=new AbortController();
  searchTimer=setTimeout(async()=>{
   if(!valid())return;
   try{
    const remote=personal?await resolveJournalSongs(local):await journalCatalog(params,reading.signal);
    if(!valid())return;
    progress.textContent='';
    if(personal){renderCatalog(local);return}
    const matches=remote.songs.map(item=>item.track);
    if(discoverGenre){
     if(remote.ranked){renderCatalog([...matches,...local]);return}
     // Mood labels without their own chart: only promote known hits. Keep
     // the provider's original relevance order for unranked search results.
     const hits=trending.filter(id=>matches.includes(id));
     renderCatalog([...hits,...local.filter(id=>tracks[id].streams),
      ...matches.filter(id=>!hits.includes(id)),...local.filter(id=>!tracks[id].streams)]);
     return;
    }
    const first=Math.min(15,local.length);
    renderCatalog([...local.slice(0,first),...matches,...local.slice(first)]);
   }catch(err){
    if(valid()){
     if(discoverGenre)renderCatalog(local);
     empty.hidden=true;progress.textContent=err.message||'Apple Music을 불러올 수 없어요.';
    }
   }
  },term&&!journalCatalogKept(params)?350:0);
 }
 function selectFilter(id,clearSearch=true){
  pause();filter=id;genre.value=artist.value='';if(clearSearch)search.value='';
  refreshLibrary();
 }
 search.oninput=()=>{
  if(filter==='studio'){pause();refreshLibrary();return}
  selectFilter(filter==='apple'?'apple':'all',false);
 };
 let attached={},committedClose=false,reopenApple=false;
 const removeAttached=b('×',()=>commit({}),'journal-music-remove');
 removeAttached.type='button';removeAttached.title='음악 제거';removeAttached.setAttribute('aria-label','음악 제거');
 function paintAttached(){
  const id=selection.track;
  // The toolbar action manages Apple selections; Studio titles open the picker.
  toggle.hidden=!!id&&!isAppleSong(id);
  if(attached.track!==id){
   attached.stop?.();attached.player?.remove();
   credit.replaceChildren();
   attached=id?{track:id,...mountJournalMusic(panel,credit,id,b,()=>play(selection),open)}:{};
   if(id){
    attached.player.insertBefore(removeAttached,attached.title.nextSibling);
    if(isAppleSong(id))attached.setExpanded(true);
   }
   else removeAttached.remove();
  }
  attached.refresh?.();
  if(attached.button){
   attached.button.title=journalSong(id).title+' · '+range(selection);
   setPlay(attached.button,id);
  }
 }
 function commit(choice){
  clearPicker();selection={...choice};
  if(choice.track){
   recent=[choice.track,...recent.filter(id=>id!==choice.track)].slice(0,6);
   preferences.set('recent',recent);
   if(tracks[choice.track]?.genre)preferences.set('preferredGenre',tracks[choice.track].genre);
  }
  if(sheet.open){committedClose=true;sheet.close()}
  paintAttached();changed();
  (attached.title||toggle).focus({preventScroll:true});
  if(choice.track){
   if(isAppleSong(choice.track)){
    // Apple owns its playback controls. Reveal the official player; only the
    // local sample has a directly controllable audio element.
    attached.setExpanded(true);
    const sample=attached.slot.querySelector('audio');
    if(sample)sample.play().catch(()=>{});
   }else play(selection);
  }
 }
 function open(){
  committedClose=false;setExpandedSheet(false);warmAppleMusic();
  reopenApple=attached.title?.getAttribute('aria-expanded')==='true';
  attached.stop?.();
  suggested=recommend();selectFilter('all');error.textContent=notice.textContent='';
  selectedActions.hidden=!selection.track;
  currentChoice.textContent=selection.track?(isAppleSong(selection.track)?'선택한 곡 · ':'구간 편집 · ')+journalSong(selection.track).title:'';
  browse();sheet.showModal();list.scrollTop=sheet.scrollTop=0;
  loadTrending();
 }
 const selectedActions=node('div','','music-selected-actions');
 const currentChoice=b('',()=>edit({...selection}),'music-current-choice');
 const remove=b('',()=>commit({}),'music-remove');
 remove.dataset.studyIcon='trash';remove.title='음악 제거';remove.setAttribute('aria-label','음악 제거');
 selectedActions.append(currentChoice,remove);
 function clearPicker(){
  clearTimeout(searchTimer);searchRead?.abort();searchRead=null;searchVersion++;chartRequest++;external.replaceChildren();showVolume(false);
  sheetDrag=null;sheet.style.removeProperty('--music-drag-height');ignoreHandleClick=false;
  pause();editing=false;draft={};
 }
 sheet.onclose=()=>{
  if(sheet.open)return;
  if(committedClose){committedClose=false;return}
  clearPicker();paintAttached();
  if(reopenApple&&isAppleSong(selection.track))attached.setExpanded(true);
 };
 sheet.onclick=e=>{if(e.target===sheet&&e.clientY<sheet.getBoundingClientRect().top)sheet.close()};
 const bounds=node('div','','music-bounds');
 function endpoint(label){
  const field=node('input'),wrap=node('label',label);
  field.type='number';field.inputMode='numeric';field.step=1;field.required=true;
  wrap.append(field);bounds.append(wrap);return field;
 }
 const from=endpoint('시작(초)'),to=endpoint('종료(초)');
 function readBounds(){
  const start=from.valueAsNumber,end=to.valueAsNumber,total=tracks[draft.track].seconds;
  const valid=Number.isInteger(start)&&Number.isInteger(end)&&start>=0&&start<end&&end<=total;
  done.disabled=clipPlay.disabled=!valid;
  error.textContent=valid?'':'0초부터 '+total+'초 사이에서 종료 시간을 시작 시간보다 늦게 지정해 주세요.';
  if(!valid){pause();return}
  draft=start===0&&end===total?{track:draft.track}:{track:draft.track,start,length:end-start};
  changeRange();
  for(const button of lengths.children)button.setAttribute('aria-pressed',String(Number(button.dataset.seconds)===(draft.length||0)));
 }
 from.oninput=to.oninput=readBounds;
 function changeRange(seek=true){
  const total=journalSong(draft.track).seconds, size=duration(draft), start=journalClipStart(total,size,draft.start||0);
  totalTime.textContent=time(total);
  from.min=0;from.max=total-1;to.min=1;to.max=total;
  from.value=start;to.value=start+size;
  error.textContent='';done.disabled=clipPlay.disabled=false;
  slider.max=total-size;slider.value=start;slider.disabled=size===total;
  hint.hidden=slider.disabled;
  slider.setAttribute('aria-valuetext',range(draft));
  interval.textContent=range(draft);
  windowBox.style.left='min('+start/total*100+'%, calc(100% - 10px))';windowBox.style.width=size/total*100+'%';
  if(seek&&playing?.track===draft.track){playing=draft;audio.currentTime=start}
 }
 slider.oninput=()=>{draft.start=Number(slider.value);changeRange()};
 // Preserve where the finger grabbed the clip; tapping outside centers the clip.
 let clipDrag=null;
 function pointerFraction(e){const box=wave.getBoundingClientRect();return box.width?Math.max(0,Math.min(1,(e.clientX-box.left)/box.width)):0}
 function moveClip(e){
  if(clipDrag?.id!==e.pointerId)return;
  draft.start=journalClipPointerStart(journalSong(draft.track).seconds,duration(draft),pointerFraction(e),clipDrag.grab);
  changeRange(false);
 }
 wave.addEventListener('pointerdown',e=>{
  if(slider.disabled||!draft.track||isAppleSong(draft.track)||e.button!==0)return;
  const total=journalSong(draft.track).seconds,size=duration(draft),point=pointerFraction(e)*total,start=draft.start||0;
  clipDrag={id:e.pointerId,grab:point>=start&&point<=start+size?point-start:size/2};
  e.preventDefault();slider.focus({preventScroll:true});wave.setPointerCapture(e.pointerId);moveClip(e);
 });
 wave.addEventListener('pointermove',moveClip);
 function finishClip(e){
  if(clipDrag?.id!==e.pointerId)return;
  clipDrag=null;changeRange();
 }
 wave.addEventListener('pointerup',finishClip);
 wave.addEventListener('pointercancel',finishClip);
 wave.addEventListener('lostpointercapture',finishClip);
 function paint(){
  done.disabled=!draft.track;
  for(const {id,pick} of rows)pick.setAttribute('aria-pressed',String(id===draft.track));
  if(!draft.track)return;
  const track=journalSong(draft.track);
  lengths.replaceChildren();
  for(const seconds of [5,10,15,0]){
   if(seconds>track.seconds)continue;
   const choice=b(seconds?seconds+'초':'전체',()=>{
    if(seconds){draft.length=seconds;draft.start=Math.min(draft.start||0,track.seconds-seconds)}
    else{delete draft.length;delete draft.start}
    paint();
   },'music-length');
   choice.dataset.seconds=seconds;
   choice.setAttribute('aria-pressed',String((draft.length||0)===seconds));lengths.append(choice);
  }
  bars.replaceChildren(...Array.from(track.wave,n=>{
   const bar=node('i');bar.style.height=(16+parseInt(n,16)*5)+'%';return bar;
  }));
  changeRange();
 }
 cancel.autofocus=true;
 heading.append(cancel,title,done);wave.append(bars,windowBox,cursor,slider);
 tools.append(search);
 contents.append(selectedActions,progress,trends,recommendations,studioTitle,list,empty,more);
 library.append(tools,filters,facets,contents);
 clipControls.append(current,lengths,wave,timeline,bounds,hint);
 editor.append(back,clipControls,external);
 heading.append(sound);
 if(globalThis.studioSampleSession){
  for(const area of [contents,editor])area.prepend(node('p','샘플 목록이며 모든 곡에 같은 연습용 멜로디가 재생돼요.','tiny'));
 }
 sheet.append(handle,heading,library,editor,volumeRow,error);
 panel.append(credit,audio,notice,sheet);

 paintAttached();
 if(isAppleSong(selection.track))resolveJournalSongs([selection.track]).then(()=>{if(active())paintAttached()}).catch(()=>{});
 return {panel,toggle,get selection(){return selection},pause(){
  pause();
  attached.stop?.();
 }};
}

// Follow the visible post with one audio element. The Apple embed owns its own Play action.
function journalFeedMusic(feed,b,active,preferences={get:(_name,fallback)=>fallback,set(){}},{autoplay=true}={}){
 const audio=new Audio(),posts=new Map();
 audio.preload='none';audio.volume=0.4;const fade=journalAudioFade(audio);
 const volume=document.createElement('input');volume.type='range';volume.min=0;volume.max=100;volume.value=preferences.get('volume',40);volume.setAttribute('aria-label','게시판 음악 음량');volume.className='feed-sound-volume';volume.hidden=true;
 const targetVolume=()=>Number(volume.value)/100;
 // Clearing a filtered feed can queue one last timeupdate after both tracks are gone.
 const playingClip=()=>current&&audio.dataset.track===current.clip.track?current.clip:null;
 volume.oninput=()=>{if(playingClip()&&!audio.paused){fade.cancel();audio.volume=targetVolume()}};volume.onchange=()=>preferences.set('volume',Number(volume.value));
 let following=false,enabled=false,current=null,frame=0;
 const toggle=b('음악 켜기',()=>{
  if(!active())return;
  if(enabled){muteClips(true);return}
  enableClips();update();
 });
 toggle.classList.add('feed-sound-toggle');toggle.setAttribute('aria-pressed','false');
 function paintSound(){
  toggle.hidden=!!current?.slot;
  toggle.textContent=enabled?'음악 끄기':'음악 켜기';
  toggle.setAttribute('aria-pressed',String(enabled));
  volume.hidden=!enabled||toggle.hidden;
 }
 const header=document.querySelector('body > header');
 // Start observing before sound is enabled. The initial resize must not
 // immediately override a tap on a second visible post.
 const resize=new ResizeObserver(schedule);
 resize.observe(feed);
 function label(post,on,failed=false){
  if(!post?.button)return;
  const song=journalSong(post.clip.track);
  post.button.setAttribute('aria-pressed',String(on));
  post.button.title=song.title+' · '+(failed?'재생 실패':on?'일시정지':'재생');
  post.action.textContent=failed?'재생 실패':'';
  post.button.setAttribute('aria-label',post.button.title);
 }
 // An embedded Apple player is cross-origin. Observe focus on its frame,
 // without simulating a click or reading anything inside Apple's document.
 const applePosts=new WeakMap();
 let expandedApple=null,engaged=null,focusCheck=0;
 function releaseApple(){
  expandedApple?.stop();
  expandedApple=null;engaged=null;clearTimeout(focusCheck);
 }
 function toggleApple(post,expanded){
  if(!active())return;
  if(!expanded){
   if(expandedApple===post)post.setExpanded(false);
   return;
  }
  if(expandedApple===post){post.setExpanded(true);return}
  releaseApple();follow();select(post,true,true);
  expandedApple=post;post.setExpanded(true);
 }
 function checkAppleFocus(){
  clearTimeout(focusCheck);
  const frame=document.activeElement;
  if(!following||!active()||!frame?.matches('iframe')||!feed.contains(frame))return;
  const post=applePosts.get(frame.parentElement);
  if(!post)return;
  if(post!==engaged){
   select(post,true);
   engaged=post;
   document.dispatchEvent(new Event('studio:journal-playback'));
  }
  // Switching directly between two frames does not blur the parent again.
  focusCheck=setTimeout(checkAppleFocus,200);
 }
 let selectionVersion=0;
 function select(post,explicit=false,immediate=false){
  if(post&&!post.slot&&!enabled)post=null;
  if(post===current)return;
  const version=++selectionVersion;fade.cancel();
  const wasPlaying=!audio.paused;
  if(expandedApple&&expandedApple!==post)releaseApple();
  label(current,false);current=post;paintSound();
  const begin=()=>{
   if(version!==selectionVersion)return;audio.pause();
   if(!post||post.slot)return;
   label(post,true);
   document.dispatchEvent(new Event('studio:journal-playback'));
   audio.volume=0;
   const position=post.pausedAt;delete post.pausedAt;
   playJournalClip(audio,post.clip,()=>version===selectionVersion,position).then(()=>{if(version===selectionVersion)fade.to(targetVolume())}).catch(err=>{
    if(version!==selectionVersion)return;
    // A browser's autoplay decision is temporary. Leave the track's Play action usable.
    muteClips();
    if(err.name!=='NotAllowedError'&&err.name!=='AbortError')label(post,false,true);
   });
  };
  if(wasPlaying&&!post?.slot&&!explicit&&!immediate)fade.to(0,begin);else begin();
 }
 function muteClips(remember=false){
  if(remember)preferences.set('enabled',false);
  enabled=false;select(null,false,true);
  fade.cancel();audio.pause();paintSound();
 }
 function suspend(){
  following=false;muteClips();
  clearTimeout(focusCheck);
  releaseApple();
  window.removeEventListener('blur',checkAppleFocus);
  cancelAnimationFrame(frame);frame=0;
  window.removeEventListener('scroll',schedule,true);
  window.removeEventListener('resize',schedule);
 }
 function follow(){
  if(following)return;
  following=true;
  window.addEventListener('blur',checkAppleFocus);
  window.addEventListener('scroll',schedule,{capture:true,passive:true});
  window.addEventListener('resize',schedule);
 }
 function enableClips(){
  preferences.set('enabled',true);
  enabled=true;follow();paintSound();
 }
 function listen(post){
  if(!active())return;
  cancelAnimationFrame(frame);frame=0;
  if(current===post){
   if(playingClip()&&!audio.ended&&audio.currentTime>=(post.clip.start||0))post.pausedAt=audio.currentTime;
   muteClips(true);return;
  }
  enableClips();select(post,true);
 }
 function schedule(){
  if(following&&posts.size&&!frame)frame=requestAnimationFrame(update);
 }
 function update(){
  frame=0;
  if(!following||!active()||document.hidden){suspend();return}
  let best=null,distance=Infinity,currentVisible=false;
  const topEdge=Math.max(0,header?.getBoundingClientRect().bottom||0);
  const middle=(innerHeight+topEdge)/2;
  for(const [card,post] of posts){
   const {top,bottom}=card.getBoundingClientRect();
   const visible=bottom>topEdge&&top<innerHeight&&bottom>top;
   if(post&&post===expandedApple&&!visible)releaseApple();
   if(!visible)continue;
   if(post&&post===current)currentVisible=true;
   const gap=Math.max(top-middle,middle-bottom,0);
   if(gap<distance){best=post;distance=gap}
  }
  // Keep a chosen preview playing until its whole post leaves the viewport.
  if(expandedApple&&currentVisible)return;
  // A silent post wins the same way as a musical post.
  select(best,false,!currentVisible);
 }
 audio.ontimeupdate=()=>{const clip=playingClip();if(clip)loopJournalClip(audio,clip)};
 audio.onended=()=>{
  const post=current;
  if(playingClip()&&enabled&&active()&&!document.hidden){
   const version=selectionVersion;
   playJournalClip(audio,post.clip,()=>version===selectionVersion).catch(()=>{if(version===selectionVersion)muteClips()});
  }
 };
 function interrupt(){
  if(!following)return;
  releaseApple();muteClips();schedule();
 }
 function resume(){
  if(!active()||document.hidden||!posts.size)return;
  follow();schedule();
 }
 window.addEventListener('pagehide',suspend);
 window.addEventListener('pageshow',resume);
 document.addEventListener('studio:study-playback',interrupt);
 document.addEventListener('studio:journal-preview',interrupt);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();else resume()});
 return {
  toggle,volume,
  restore(){
   if(!active())return;
   volume.value=preferences.get('volume',40);
   enabled=preferences.get('enabled',autoplay);
   follow();paintSound();schedule();
  },
  add(card,clip,controls=card){
   let post=null;
   if(clip&&journalSong(clip.track)){
    const credits=controls.closest('.diary-feed-body,.post-music')||card;
    post={card,clip,...mountJournalMusic(controls,credits,clip.track,b,()=>listen(post),null,expanded=>toggleApple(post,expanded))};
    if(post.slot)applePosts.set(post.slot,post);
    else{
     post.button.classList.add('feed-music');
     label(post,false);
    }
   }
   posts.set(card,post);schedule();
  },
  resolve(items){
   const ids=items.map(item=>item.music?.track).filter(isAppleSong);
   if(!ids.length)return;
   resolveJournalSongs(ids).then(()=>{
    for(const post of posts.values()){
     post?.refresh?.();
    }
    schedule();
   }).catch(()=>{});
  },
  clear(){
   suspend();posts.clear();audio.removeAttribute('src');delete audio.dataset.track;delete audio.dataset.source;audio.load();
  }
 };
}
