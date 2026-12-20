/* Original practice content only. Keep related prompts, information tables and images together. */
const StudioSpeakingQuestionBank = (() => {
const topics = {
  home: ['Describe the place where you live. Which part do you like most?', 'What do you usually do at home after a busy day?', 'Tell me about a memorable change you made to your home.'],
  travel: ['Describe a place you enjoy visiting. What makes it special?', 'How do you usually prepare for a trip?', 'Tell me about a trip that did not go as planned.'],
  hobbies: ['Describe a hobby you enjoy. What do you need to do it?', 'When and where do you usually spend time on your hobby?', 'Tell me about a memorable experience related to your hobby.'],
  work: ['Describe your usual work environment.', 'Walk me through a typical work day.', 'Tell me about a challenge you faced at work.'],
  study: ['Describe the place where you usually study.', 'How do you organize a typical study session?', 'Tell me about a time you learned something difficult.'],
  movies: ['What types of movies or shows do you enjoy watching?', 'When and where do you usually watch movies?', 'Tell me about a movie that surprised you.'],
  music: ['What kind of music do you enjoy listening to?', 'When do you normally listen to music?', 'Tell me about a memorable experience involving music.'],
  parks: ['Describe a park or outdoor place that you enjoy.', 'What do you usually do when you spend time outdoors?', 'Tell me about an unexpected event that happened outdoors.'],
  shopping: ['Describe a shop or shopping area that you like.', 'How do you usually decide what to buy?', 'Tell me about a memorable shopping experience.'],
  meals: ['Describe a kind of food or restaurant you enjoy.', 'How do you usually choose what to eat?', 'Tell me about an especially memorable meal.'],
  exercise: ['Describe an exercise or sport that you enjoy.', 'How do you usually prepare for exercise?', 'Tell me about a time you tried a new exercise or activity.'],
  swimming: ['Describe the place where you swim or do water activities.', 'What is your usual routine when you go swimming?', 'Tell me about a memorable experience in or near the water.'],
  reading: ['Describe the kinds of books or articles you enjoy.', 'When and where do you usually read?', 'Tell me about a book or article that changed your perspective.'],
  friends: ['Describe a person you often spend time with.', 'What activities do you usually do with friends or family?', 'Tell me about a memorable gathering with people you know.'],
  staycation: ['Describe what a relaxing holiday at home looks like for you.', 'What do you usually do when you have a few days off?', 'Tell me about a holiday at home that was memorable.']
 };
 const information = [
  ['9:00 AM', 'Welcome and registration', 'Lobby'],
  ['9:30 AM', 'Customer Service Basics', 'Room A'],
  ['11:00 AM', 'Working with Teams', 'Room B'],
  ['12:00 PM', 'Lunch', 'Cafeteria'],
  ['1:30 PM', 'Effective Email Writing', 'Room A'],
  ['3:00 PM', 'Closing discussion', 'Room B']
 ];
 const readPassages=[
  'Good morning, everyone. The community library will reopen on Monday after a two-week renovation. Visitors can now use the new study rooms and enjoy a larger reading area. Please check our website for updated opening hours and information about upcoming events.',
  'Are you looking for a comfortable place to meet your colleagues? Our conference center offers spacious rooms, wireless internet, and a variety of refreshments. Contact our events team to discuss the best package for your next meeting or workshop.',
  'Attention, passengers. Due to maintenance work, the express train will depart from platform six instead of platform four this afternoon. Please follow the signs to the new platform and have your tickets ready before boarding. We apologize for any inconvenience.',
  'The Riverside Farmers Market welcomes local growers every Saturday morning. This month, shoppers can also attend free cooking demonstrations and learn how to prepare seasonal vegetables. Bring your own shopping bag and arrive early for the widest selection.',
  'Thank you for joining our neighborhood photography tour. We will start at the visitor center and walk along the waterfront. Please wear comfortable shoes, bring drinking water, and let your guide know if you need to stop along the way.',
  'Our company is introducing a new online reservation system next week. Employees will be able to reserve meeting rooms, check available equipment, and cancel bookings from their phones. A short training video will be available on the staff website.'
 ];
 const responseClusters=[
  ['How often do you visit a café, and when do you usually go?','What is the most important thing you look for when choosing a café?','Would you prefer to meet a friend at a café or in a park? Explain your choice.'],
  ['How do you usually get to work or school, and how long does it take?','What would make your daily commute more comfortable?','Would you prefer to live close to work or have a larger home farther away? Explain your choice.'],
  ['When did you last shop online, and what did you buy?','What matters most to you when choosing an online store?','Do you prefer buying clothes online or in a physical store? Explain why.'],
  ['How often do you exercise, and where do you usually exercise?','What helps you stay motivated to exercise?','Would you recommend exercising alone or with a partner? Explain your answer.'],
  ['How often do you visit a library, and what do you do there?','What service would you like a local library to offer?','Would you prefer to read printed books or electronic books? Give reasons.'],
  ['How often do you travel for a short break, and who do you go with?','What is most important when choosing a place to stay?','Would you prefer to plan a trip yourself or join a guided tour? Explain why.']
 ];
 const infoSets=[
  {title:'Staff development day',rows:information,prompts:['What time does registration begin, and where does it take place?','I heard the email writing session is in Room B. Is that correct?','Could you tell me about all the sessions taking place in Room A?'],hints:['Registration starts at 9:00 AM in the lobby.','No. It takes place in Room A at 1:30 PM.','Mention Customer Service Basics at 9:30 AM and Effective Email Writing at 1:30 PM.']},
  {title:'Saturday arts festival',rows:[['9:00 AM','Volunteer check-in','Main hall'],['10:00 AM','Watercolor workshop','Studio 1'],['11:30 AM','Pottery demonstration','Studio 2'],['1:00 PM','Lunch break','Courtyard'],['2:00 PM','Portrait drawing','Studio 1'],['4:00 PM','Closing concert','Main hall']],prompts:['When and where should volunteers check in?','Is the pottery demonstration scheduled for Studio 1?','Which two workshops can I attend in Studio 1?'],hints:['9:00 AM in the main hall.','No, it is at 11:30 AM in Studio 2.','Watercolor at 10:00 AM and portrait drawing at 2:00 PM.']},
  {title:'Customer conference',rows:[['9:00 AM','Registration','Reception'],['9:45 AM','Product update','Hall A'],['11:15 AM','Software demonstration','Hall B'],['12:30 PM','Lunch','Terrace'],['2:15 PM','Customer panel','Hall A'],['3:45 PM','Networking','Reception']],prompts:['When and where does registration take place?','Does the software demonstration begin at 11:45 AM?','What events will be held in Hall A?'],hints:['9:00 AM at reception.','No, it begins at 11:15 AM in Hall B.','Product update at 9:45 AM and customer panel at 2:15 PM.']},
  {title:'Community center open day',rows:[['9:00 AM','Welcome desk opens','Entrance'],['10:30 AM','Beginner yoga','Room 3'],['11:45 AM','Cooking class','Kitchen'],['1:00 PM','Lunch break','Garden'],['2:30 PM','Dance class','Room 3'],['4:00 PM','Community discussion','Meeting room']],prompts:['What time does the welcome desk open, and where is it?','I heard the cooking class starts at noon. Is that right?','What activities are available in Room 3?'],hints:['9:00 AM at the entrance.','No, it starts at 11:45 AM in the kitchen.','Beginner yoga at 10:30 AM and dance at 2:30 PM.']}
 ];
 const opinions=[
  'Do you agree or disagree that employees should have the option to work from home at least one day a week? Support your opinion with reasons and examples.',
  'Do you think public transportation should be free for everyone? Give reasons and examples to support your opinion.',
  'Some people believe that a small team is more effective than a large team. Do you agree or disagree? Explain your position.',
  'Which is more important when choosing a job: opportunities to learn or a high salary? Support your choice.',
  'Do you agree or disagree that companies should give employees paid time for volunteering? Give specific reasons and examples.',
  'Should schools offer more practical skills classes instead of some traditional academic subjects? Explain your opinion.'
 ];
 const alternateTopics={
  home:['Describe your favorite room at home and the things you keep there.','What household chores do you do on a normal weekend?','Tell me about a time something broke at home and how you handled it.'],
  travel:['Describe a destination you would recommend to a first-time visitor.','What do you normally pack and arrange before leaving?','Tell me about a time you discovered an unexpected place while traveling.'],
  hobbies:['Describe a creative activity or pastime you have tried.','How do you fit your hobbies into a busy week?','Tell me about the first time you tried your favorite hobby.'],
  work:['Describe the people and equipment in your workspace.','How do you prepare for meetings or important tasks?','Tell me about an occasion when you helped solve a problem at work.'],
  study:['Describe a course or subject you find interesting.','How do you review what you have learned?','Tell me about an assignment or exam that took a lot of effort.'],
  movies:['Describe a theater or a place where you like watching films.','How do you choose what to watch?','Tell me about a film you watched with somebody else.'],
  music:['Describe an artist or style of music you especially enjoy.','How do you discover and organize new music?','Tell me about a concert, performance or special musical memory.'],
  parks:['Describe the facilities and scenery of a park you know well.','What do you bring when you plan to spend time outdoors?','Tell me about a day when the weather affected your outdoor plans.'],
  shopping:['Describe a store you would recommend and what it sells.','How do you compare products and prices?','Tell me about returning or exchanging a purchase.'],
  meals:['Describe a dish you would recommend to a visitor.','What is your usual routine when preparing or ordering meals?','Tell me about a meal you shared on a special occasion.'],
  exercise:['Describe a place where people exercise in your neighborhood.','How do you organize an exercise session?','Tell me about a time your exercise routine changed.'],
  swimming:['Describe a swimming pool or beach you know.','How do you prepare before getting into the water?','Tell me about a time you learned or improved a swimming skill.'],
  reading:['Describe a place where you can read comfortably.','How do you choose your next book or article?','Tell me about a time you recommended something you read.'],
  friends:['Describe a friend or family member with whom you share an interest.','How do you stay in touch when people are busy?','Tell me about a time you made plans to celebrate something together.'],
  staycation:['Describe a comfortable place to relax near home.','How do you decide what to do on a day off?','Tell me about a stay-at-home holiday that turned out differently than expected.']
 };
 const scenarios=[
  ['a language school','a course','a class','school','schedule, level, location or fee'],
  ['a hotel','a room reservation','a room','hotel','room type, check-in, price or services'],
  ['a recreation center','a group activity','an activity','center','schedule, equipment, membership or fee'],
  ['a repair shop','a repair appointment','an appointment','shop','available times, cost, duration or warranty'],
  ['a travel agency','a weekend trip','a tour','agency','destination, departure, transport or price'],
  ['a community center','a cooking workshop','a workshop','center','ingredients, experience level, schedule or fee']
 ];
 const problems=[
  'The school placed you in a beginner class even though you registered for an advanced course.',
  'Your confirmation lists one bed, but you asked for two.',
  'The activity has moved outdoors, and a member of your group needs a wheelchair-accessible venue.',
  'The shop quoted twice the amount you were originally told.',
  'The tour now leaves before the first train arrives.',
  'One of the ingredients is unsafe for a guest with a food allergy.',
  'The name on the cake is spelled incorrectly.',
  'Your guide speaks a language that some members of your group do not understand.',
  'Your tickets show seats in different rows even though you booked them together.',
  'The clinic has no record of your appointment, but you have a confirmation email.',
  'The stylist you requested is away this week.',
  'The brakes on the bicycle do not work properly.',
  'High winds have forced the crew to cancel the cruise.',
  'The exhibition you wanted to see has closed early.',
  'The studio sent you someone else’s photographs.',
  'The meeting room has no projector, and you need to give a presentation.',
  'Four more guests want to join your dinner, but the restaurant is almost full.',
  'The flowers arrived a day early, before the recipient returned home.',
  'The movers cannot fit your sofa into the elevator.',
  'The invoice includes a service you did not request.',
  'Heavy rain has flooded your tent site.',
  'Your instructor expects you to bring a violin, but you thought one was included.',
  'The bowling alley has reserved only one lane for your large group.',
  'Your trainer has designed a routine that is too difficult for you.',
  'The pool is closing for repairs halfway through your course.',
  'The van you reserved is too small for your furniture.',
  'The salon requires a vaccination record that you left at home.',
  'The dance school now requires a partner, and you signed up alone.',
  'The shuttle to the vineyard is fully booked.',
  'The rental desk has no boots in your size.',
  'The show has been shortened, and the segment you came to see was removed.',
  'The studio misplaced the bowl you made before it could be fired.'
 ];
 scenarios.forEach((row,i)=>row.push(problems[i]));
 const pictures={
  office:Object.freeze({
   src:'/static/toss-picture-03.webp',
   context:'An office meeting room with four adults. A man stands by a whiteboard, holding a marker and gesturing with one hand. Three colleagues sit around a wooden table: a woman on the left writes in a notebook, a man in the middle looks at an open laptop, and a woman on the right holds papers. A white mug, notebooks, a water bottle, a plant and stationery are on the table. A clock and window are in the background.',
   example:'This picture shows an office meeting. A man is standing next to a whiteboard and gesturing. Three people are sitting around a table. A woman is taking notes, a man is looking at a laptop, and another woman is holding papers. There are several office supplies on the table.'
  }),
  cafe:Object.freeze({
   src:'/static/toss-picture-04.webp',
   context:'A café with five adults. Behind the counter, a barista hands a cup and saucer to a standing customer with a backpack. In the foreground, a woman reads a book at the left table and a man uses a laptop at the right table. Near the window on the left, another man sits holding a cup. Cups, wooden tables, chairs, a pastry display and plants are visible.',
   example:'This picture was taken in a café. A barista is handing a cup to a customer at the counter. In the foreground, a woman is reading a book, and a man is using a laptop. Another customer is sitting by the window. There are pastries on display.'
  }),
  "supermarket":Object.freeze({src:"/static/toss-pictures/supermarket.webp",context:"A supermarket produce section. A woman examines a red apple, a man pushes a shopping cart, and a worker in a green apron arranges vegetables.",example:"This picture shows a supermarket. A woman is looking at an apple. Behind her, a man is pushing a shopping cart with groceries. On the right, a worker is arranging vegetables. There are many fruits and vegetables on display."}),
  "library":Object.freeze({src:"/static/toss-pictures/library.webp",context:"A library with tall bookshelves. A woman reaches toward a shelf while holding a book. A man reads at a table beside a lamp and stacked books, and another woman carries books.",example:"This picture was taken in a library. On the left, a woman is reaching for a book. A man is reading at a wooden table. Another woman is carrying a stack of books. There are bookshelves and large windows in the background."}),
  "train-station":Object.freeze({src:"/static/toss-pictures/train-station.webp",context:"A station platform next to a train. Two travelers face each other with wheeled suitcases. A man looks at his phone near a pillar, and another traveler walks past benches.",example:"This picture shows a train station. Two people are standing next to their suitcases near a train. A man is looking at his phone beside a pillar. A woman is walking along the platform, and there are seats behind her."}),
  "park":Object.freeze({src:"/static/toss-pictures/park.webp",context:"A sunny park with grassy areas and trees. A woman reads on a bench, two people walk along a path, and a cyclist rides nearby.",example:"This picture was taken in a park. A woman is sitting on a bench and reading a book. Two people are walking along a path, and a cyclist is riding nearby. There are many trees and grassy areas around them."}),
  "restaurant":Object.freeze({src:"/static/toss-pictures/restaurant.webp",context:"A restaurant with diners seated at wooden tables. A server holds a plate beside two diners, and another man pours water into a glass. Plates, glasses and flowers are on the tables.",example:"This picture shows a restaurant. A server is bringing a plate of food to two customers. In the background, a man is pouring water into a glass. There are glasses, plates and flowers on the tables, and other people are sitting nearby."}),
  "hotel":Object.freeze({src:"/static/toss-pictures/hotel.webp",context:"A hotel lobby with a reception counter. A traveler with a wheeled suitcase speaks to a receptionist. A suited man stands nearby, and a woman sits on a sofa looking at a phone.",example:"This picture was taken in a hotel lobby. A man with a suitcase is talking to a receptionist at the counter. Another man is standing nearby in a suit. On the left, a woman is sitting on a sofa and looking at her phone."}),
  "airport":Object.freeze({src:"/static/toss-pictures/airport.webp",context:"An airport terminal with large windows and luggage. A seated man looks at his phone, a woman beside him reads, and a standing traveler looks toward the windows.",example:"This picture shows an airport terminal. Two people are sitting together. The man is using his phone and the woman is reading. They have suitcases beside them. Another man is standing near the large windows, and a traveler is walking in the background."}),
  "classroom":Object.freeze({src:"/static/toss-pictures/classroom.webp",context:"An adult classroom. A teacher stands in front of a whiteboard. One learner raises a hand, and other learners sit at tables with notebooks.",example:"This picture shows a classroom. A teacher is standing next to a whiteboard and holding a marker. One student is raising his hand, while other students are writing at their desks. A bookshelf and a plant are visible in the background."}),
  "gym":Object.freeze({src:"/static/toss-pictures/gym.webp",context:"A gym with exercise machines, free weights and a blue mat. A woman holds dumbbells, another woman stretches on the mat, and a man walks on a treadmill.",example:"This picture was taken in a gym. On the left, a woman is holding dumbbells. Another woman is stretching on a blue mat. On the right, a man is exercising on a treadmill. There are several exercise machines and fitness balls in the room."}),
  "bike-shop":Object.freeze({src:"/static/toss-pictures/bike-shop.webp",context:"A bicycle repair shop. A man works on a raised bicycle, a woman holds a helmet nearby, and another person stands with a bicycle. Tools and bicycles fill the background.",example:"This picture shows a bicycle shop. A man is working on a bicycle that is attached to a stand. A woman beside him is holding a helmet. Another person is standing near a bicycle in the background. Many tools are hanging on the wall."}),
  "market":Object.freeze({src:"/static/toss-pictures/market.webp",context:"An outdoor produce market under tents. A vendor arranges carrots, a shopper holds a piece of produce beside a woven bag, and a man carries a green bag.",example:"This picture was taken at an outdoor market. A vendor is arranging vegetables. A woman is looking at some produce and carrying a basket. A man is walking beside her with a green bag. Many colorful vegetables and flowers are displayed on the stall."}),
  "museum":Object.freeze({src:"/static/toss-pictures/museum.webp",context:"A museum gallery with framed paintings. Two visitors stand in front of a large landscape painting, a woman stands beside the wall, and another visitor reads a leaflet on a bench.",example:"This picture shows an art gallery. Two people are looking at a large painting on the wall. A woman is standing to their left, and another woman is sitting on a bench reading a leaflet. There are several other artworks in the background."}),
  "kitchen":Object.freeze({src:"/static/toss-pictures/kitchen.webp",context:"A commercial kitchen. A cook mixes ingredients in a metal bowl, another cook cuts vegetables, and a third carries a tray behind them.",example:"This picture shows a kitchen. On the left, a cook is mixing ingredients in a bowl. Another cook is cutting vegetables on a counter. A third person is holding a tray in the background. There are many vegetables and cooking utensils on the work surface."}),
  "bookstore":Object.freeze({src:"/static/toss-pictures/bookstore.webp",context:"A bookstore with wooden shelves. A woman reads a book beside a display table, a man reaches toward a shelf, and a woman behind the counter handles books.",example:"This picture was taken in a bookstore. A woman is reading a book beside a table covered with books. A man is browsing the shelves in the background. On the right, another woman is arranging books at the counter. The shop has large wooden bookshelves."}),
  "flower-shop":Object.freeze({src:"/static/toss-pictures/flower-shop.webp",context:"A flower shop with colorful blooms and wrapping paper. A florist arranges a bouquet at a counter while a customer gestures toward it. Another worker holds sunflowers behind them.",example:"This picture shows a flower shop. A woman in an apron is arranging a bouquet on the counter. A customer is pointing toward the flowers. In the background, a man is holding some sunflowers. There are many flowers and rolls of wrapping paper around the shop."}),
  "waiting-room":Object.freeze({src:"/static/toss-pictures/waiting-room.webp",context:"A waiting area with chairs and a reception desk. A seated man reads a magazine, a woman looks at her phone, and a standing man speaks with a receptionist.",example:"This picture shows a waiting room. A man is sitting on a chair and reading a magazine. A woman next to him is using her phone. In the background, another man is talking to a receptionist. There is a small table with a plant in front."}),
  "warehouse":Object.freeze({src:"/static/toss-pictures/warehouse.webp",context:"A warehouse with shelves of cardboard boxes. Workers in bright safety vests pack boxes and use packing tape. A third worker pushes a cart carrying boxes.",example:"This picture was taken in a warehouse. Two workers are packing boxes at a table. One is handling packing material and the other is using tape. In the background, another worker is pushing a cart with boxes. Large shelves are filled with cardboard boxes."}),
  "picnic":Object.freeze({src:"/static/toss-pictures/picnic.webp",context:"A picnic table under trees. A man handles a picnic basket, a woman pours a drink from a clear pitcher, and another woman sits holding food.",example:"This picture shows people having a picnic in a park. A man is putting a basket on the table, and a woman is pouring a drink from a pitcher. Another woman is sitting nearby with food in her hands. Trees and grass surround the picnic table."})
 };
 const comparisons=[
  ['What did you enjoy doing when you were younger, and what do you enjoy doing now?','Describe how your morning routine changed as you grew older.','What was your favorite place to visit before, and where do you go now?'],
  ['Compare how you spent your free time in the past with how you spend it now.','Compare the way you communicate with friends today and several years ago.','How have your shopping habits changed over time? Compare two periods.'],
  ['Compare how people in your community spend their free time now with how they did several years ago. Why has this changed?','Compare how people in your community obtain information now and in the past. Explain what drove the changes.','Compare attitudes toward work-life balance across generations. Describe changes and their effects.']
 ];
 const opinionTopics=[
  ['What activity from your childhood would you recommend to a child today? Why?','What is the best way to start the morning? Explain why.','What makes a place worth visiting again? Give an example.'],
  ['Do you think people have enough free time today? Why or why not?','Which way of staying in touch with friends works best for you? Why?','Which is more useful for a busy person: shopping online or in a local store? Explain.'],
  ['Should cities provide more places for people to spend their free time? Explain the benefits and costs.','What can communities do to help people find reliable information? Discuss the challenges.','Discuss the advantages and disadvantages of flexible work hours for workers and employers.']
 ];
 // Stable order: append new material so existing history remains valid.
 const subjects=[
  'a quiet corner|your kitchen|your front door|the view from home|a shared space|your storage space|your favorite chair|a household appliance|your bedroom|your neighborhood|a piece of furniture|your windows|your dining area',
  'a train station|a local market abroad|a scenic route|a travel app|your suitcase|an airport lounge|a historic site|a seaside town|a hotel lobby|a mountain trail|a souvenir shop|a bus terminal|a city square',
  'your hobby supplies|a beginner workshop|a weekend project|your creative workspace|a hobby group|an online tutorial|a craft fair|your favorite tool|a local club|a collection|a challenging technique|a finished project|a hobby exhibition',
  'your desk|a meeting room|your commute|a team project|a lunch break|a training session|a video call|a work deadline|a business trip|a company event|a shared calendar|a typical client request|an office tradition',
  'a library desk|a group assignment|a lecture hall|your study notes|an online course|a language class|an exam room|a research project|a textbook|a study group|your learning app|a practice test|a class presentation',
  'a movie trailer|a film festival|a cinema lobby|a movie soundtrack|a memorable villain|an opening scene|an animated movie|a documentary|an outdoor screening|a movie poster|a comedy|a theater snack bar|a surprising ending',
  'a concert venue|your headphones|a favorite album|a live band|a music video|a workout playlist|a street performance|a musical instrument|a radio show|a karaoke room|a song from childhood|a summer festival|a relaxing melody',
  'a park entrance|a picnic area|a walking path|a public garden|a playground|a pond|a shaded bench|a cycling path|a park fountain|an outdoor stage|a tree-lined avenue|a riverside park|a nature reserve',
  'a checkout line|a fitting room|a neighborhood store|a shopping website|a department store|a discount event|a gift shop|a clothing brand|a secondhand market|a product review|a grocery aisle|a store display|a delivery service',
  'a family recipe|a breakfast dish|a food stall|a lunch box|a holiday meal|a kitchen utensil|a restaurant menu|a dessert|a healthy snack|a dinner party|a spicy dish|a cooking class|a local specialty',
  'a warm-up exercise|a running route|a fitness class|a gym locker room|a workout partner|a stretching routine|a team sport|a pair of running shoes|a fitness tracker|a training plan|a sports field|a home workout|a local race',
  'a pool deck|a swimming lane|your goggles|a swimming lesson|a diving board|a beach swim|a changing room|a swimming stroke|a pool safety rule|a swim meet|your swim bag|an outdoor pool|a breathing exercise',
  'a book cover|a library shelf|a book club|a favorite character|a reading chair|a bookstore|an audiobook|a mystery novel|a biography|a short story|an e-reader|a book review|a surprising chapter',
  'a meeting place|a group chat|a birthday celebration|a shared interest|a school friend|a group outing|a weekly phone call|a reunion|a shared meal|a neighborhood friend|a friendship tradition|a group photo|a trip with friends',
  'a slow morning|a home movie night|a nearby cafe|a day without screens|a relaxing evening|a home spa day|a weekend brunch|a puzzle|a favorite blanket|a local day trip|a board game|a rainy afternoon|a balcony garden'
 ];
 const themes=Object.keys(topics);
 // Everyday actions tailored to each survey topic. The index pairs each action with its scene.
 const routines=[
 'find a quiet moment at home|prepare breakfast|check your home before leaving|start your day at home|share household chores|put things away|relax after a long day|take care of household appliances|get ready for bed|run errands near home|choose furniture|air out your home|set the table for guests',
 'catch a train|explore a market on vacation|plan a scenic drive|find your way around a new city|pack for a trip|pass the time before a flight|learn about the history of a place|plan a day by the sea|check into a hotel|prepare for a hike|pick out souvenirs|buy a bus ticket|explore a city on foot',
 'organize your supplies|get started with a new hobby|make time for a project|set up your work area|meet people with similar interests|follow an online lesson|choose a handmade gift|look after your equipment|find activities near home|decide what to keep|practice a difficult skill|share something you made|find exhibits to visit',
 'plan your workday|prepare for a meeting|get to work|divide up tasks|spend your lunch break|learn a new skill at work|get ready for a video call|keep track of deadlines|prepare for a business trip|meet people at work events|schedule meetings|respond to requests|welcome a new colleague',
 'find a place to study|divide up group work|prepare for class|review your notes|study online|practice speaking a foreign language|prepare for an exam|check information for a project|study a new chapter|prepare for a study session|review vocabulary|check your mistakes|rehearse a presentation',
 'choose a film to watch|find local screenings|get tickets at the theater|find music from a movie|discuss movie characters|decide whether to keep watching a film|choose a film for a family gathering|find films about real events|prepare to watch a movie outdoors|learn about new releases|choose a comedy|get snacks before a film|discuss the ending without giving it away',
 'plan a night out at a concert|listen to music on the go|discover a new album|find live music nearby|watch music videos|choose music for exercise|spend time around street performers|learn to play a song|listen to radio programs|choose a song to sing|rediscover old songs|plan a festival visit|use music to unwind',
 'get to the park|pack for a picnic|choose a walking route|enjoy a garden in spring|spend time with family outdoors|watch wildlife|take breaks during a walk|prepare for a bike ride|cool off on a hot day|find outdoor performances|enjoy the changing seasons|spend an afternoon by the river|prepare for a nature walk',
 'pay for purchases|decide whether clothes fit|shop close to home|compare prices online|find what you need in a large store|look for discounts|choose a present|pick out clothes|check the condition of used goods|decide which reviews to trust|shop for groceries|find new products|track a delivery',
 'follow a recipe|make breakfast|choose street food|pack lunch|prepare for a holiday meal|clean up after cooking|choose a dish when eating out|decide on dessert|pick a snack|plan a meal for guests|adjust the flavor of a dish|learn new cooking skills|find local food when traveling',
 'warm up|plan a run|choose a fitness class|pack for the gym|organize exercise with a friend|stretch after a workout|practice with a team|shop for sports shoes|track your progress|plan a week of exercise|prepare for outdoor sports|exercise at home|prepare for a race',
 'get ready before entering the water|choose a lane|look after your goggles|practice between lessons|enter the water safely|prepare for a day at the beach|get ready to go home after a swim|improve your technique|check pool rules|watch swimming competitions|pack for the pool|protect yourself from the sun|control your breathing while swimming',
 'choose a new book|find a book at the library|prepare for a book discussion|keep track of characters|settle in for a long read|browse a bookstore|listen to books|look for clues in a story|learn more about an interesting person|make time for reading|organize digital books|decide which book reviews to read|talk about a book with friends',
 'choose where to meet|make plans in a group chat|celebrate birthdays|enjoy a hobby together|keep in touch with old friends|organize a day out|catch up over the phone|reconnect with people|decide where to eat together|spend time with friends nearby|mark special occasions|share photos with friends|plan a group trip',
 'spend a free morning|set up a movie night|choose a cafe nearby|take a break from your phone|unwind at home|make time for self-care|plan a weekend brunch|solve a puzzle|make your room comfortable|plan a short outing|choose a game to play|spend a rainy day indoors|look after plants'
 ].map(row=>row.split('|'));
 const topicSets=Object.fromEntries(themes.map((topic,i)=>[topic,[
  topics[topic],alternateTopics[topic],...subjects[i].split('|').map((subject,j)=>[
   ['Describe','Give me a clear picture of','Tell me what stands out about'][j%3]+' '+subject+'. Include two specific details.',
   ['How do you usually '+routines[i][j]+'? Walk me through the steps.',
    'When you '+routines[i][j]+', what do you do first? What comes next?',
    'Tell me how you normally '+routines[i][j]+'. What part of that routine matters most to you?'][j%3],
   'Tell me about '+['an unexpected change','a problem you solved','a pleasant surprise','a decision you made','a funny incident','a first experience','a memorable conversation'][j%7]+' involving '+subject+'. What happened?'
  ])
 ]]));
 // These topics have no survey option. Each variant is a complete three-question set.
 const unexpected={
  weather:[
   ['What is the weather like where you live at this time of year?', 'How do you normally prepare for a rainy day?', 'Tell me about a time the weather forced you to change your plans.'],
   ['Describe the hottest season in your country. What does a typical day feel like?', 'How do people in your area keep cool when it gets very hot?', 'Think of a particularly hot day you remember. What happened that day?']
  ],
  recycling:[
   ['Describe the recycling area near your home. What can people leave there?', 'How do you sort and prepare things for recycling?', 'Tell me about a time you were unsure how to recycle something. What did you do?'],
   ['What kinds of packaging do people throw away in your area?', 'What do people around you do to cut down on waste?', 'Tell me about something you reused instead of throwing it away. How did that work out?']
  ],
  transit:[
   ['What kinds of public transportation are available in your area?', 'Walk me through a trip you often take by bus or train.', 'Tell me about a time you missed a bus or train, or had to find another route.'],
   ['Describe a bus stop or station you know well. What is nearby?', 'How do people usually pay for public transportation where you live?', 'Tell me about the first time you went somewhere new on public transportation.']
  ],
  banking:[
   ['Describe a bank branch you know. What services can people use there?', 'What do you normally do when you need to take out cash?', 'Tell me about a visit to a bank or an ATM that you remember well.'],
   ['What kinds of banking services can people use on their phones?', 'How do people around you usually send money to each other?', 'Tell me about a time you learned to use a new way of paying for something.']
  ],
  appointments:[
   ['What kinds of places in your town require an appointment?', 'How do you usually make an appointment and keep track of it?', 'Describe a time you had to reschedule an appointment. What happened?'],
   ['Describe a waiting room you have visited. What was it like?', 'What do you usually do while waiting for your turn?', 'Tell me about a time you had to wait much longer than you expected.']
  ],
  technology:[
   ['Describe an electronic device that people often carry. What does it do?', 'How do you usually look after your electronic devices?', 'Tell me about a time a device stopped working when you needed it.'],
   ['What is the internet connection like in your neighborhood?', 'How do you normally get online when you are away from home?', 'Tell me about a time you lost your internet connection. What did you do next?']
  ],
  holidays:[
   ['Tell me about a major holiday in your country. What makes it special?', 'What do people usually do to get ready for that holiday?', 'Think of one celebration of that holiday that stands out. What happened?'],
   ['Describe a traditional holiday dish in your country. What is it like?', 'How do people usually share holiday food with others?', 'Tell me about a holiday meal you remember from childhood. Who was there?']
  ],
  geography:[
   ['Describe the landscape of your country. What would a visitor notice?', 'How do people get around the different regions of your country?', 'Tell me about a time you saw a landscape that was very different from what you expected.'],
   ['What natural features are close to your town? Describe one in detail.', 'How do people in your area spend time near that natural feature?', 'Tell me about a memorable visit to a river, mountain or coast.']
  ],
  deliveries:[
   ['What delivery services are available where you live?', 'What do you usually do when you are expecting a package?', 'Tell me about a delivery that arrived late or went to the wrong place.'],
   ['Describe a post office or parcel pickup point in your area.', 'How do you normally prepare a package to send to someone?', 'Tell me about a time you sent or received something special in the mail.']
  ],
  clothing:[
   ['What kinds of clothes are popular in your area right now?', 'How do you decide what to wear on an ordinary day?', 'Tell me about an outfit you wore for a special occasion. How did you feel?'],
   ['Describe a piece of clothing that has lasted a long time.', 'How do you take care of clothes you want to keep in good condition?', 'Tell me about a time you had to repair or replace something you wore.']
  ],
  phones:[
   ['Describe the phone you use most often. Which features stand out?', 'How do you manage calls and messages during a busy day?', 'Tell me about a time you missed an important call or message.'],
   ['What kinds of phone apps are especially useful in your area?', 'How do you usually decide whether to install a new app?', 'Tell me about a time a phone app helped you solve a problem.']
  ],
  gatherings:[
   ['Describe a typical community event in your area. Where does it take place?', 'How do people usually hear about local events?', 'Tell me about a local event that turned out differently from what you expected.'],
   ['What kinds of festivals take place in your country? Describe one.', 'What do visitors usually do when they arrive at a festival?', 'Tell me about an interesting moment at a festival you attended or watched.']
  ],
  publicservices:[
   ['Describe a public building in your area. What can people do there?', 'How do people find information about the local services they need?', 'Tell me about a time you asked for help at a public office or service desk.'],
   ['What kinds of information are posted in public spaces where you live?', 'How do you usually check for changes to local services?', 'Describe a time a public announcement affected your plans.']
  ],
  streettraffic:[
   ['What is traffic like in your town during the busiest part of the day?', 'How do people in your area usually avoid heavy traffic?', 'Tell me about a time traffic made you late. How did you handle it?'],
   ['Describe a busy intersection or street near you. What is around it?', 'How do people usually cross busy streets safely in your area?', 'Tell me about a time a street was closed and you had to take a different route.']
  ],
  news:[
   ['What sources of news are popular where you live?', 'How do you usually find out what is happening in your area?', 'Tell me about a news story that changed something you did that day.'],
   ['Describe a news program or website you know. What does it cover?', 'How do you check whether a story you hear is accurate?', 'Tell me about a time you heard two different versions of the same story.']
  ],
  repairs:[
   ['Describe a local repair service. What kinds of things can people get fixed there?', 'How do you usually decide whether to fix something or replace it?', 'Tell me about a time a repair took longer than you expected.'],
   ['What tools do people near you keep for simple repairs?', 'What steps do you take before trying to fix something yourself?', 'Tell me about a time you or someone you know fixed a broken item.']
  ]
 };
 const bookings=[
  ['a bakery','a custom cake pickup'],['a museum','a guided visit'],['a theater','a matinee performance'],['a clinic','a checkup'],['a salon','a haircut'],['a bike shop','a bicycle rental'],['a marina','a sunset cruise'],['a gallery','a private viewing'],['a studio','a portrait session'],['a library','a meeting room'],['a restaurant','a group dinner'],['a florist','a flower delivery'],['a moving company','a furniture pickup'],['a garage','an oil change'],['a campsite','a tent site'],['a music school','a violin lesson'],['a bowling alley','a bowling lane'],['a gym','a personal training session'],['a pool','a diving lesson'],['a rental agency','a moving van'],['a pet salon','a grooming session'],['a dance school','a salsa lesson'],['a vineyard','a vineyard tour'],['a ski resort','a snowboarding lesson'],['a planetarium','a star show'],['a pottery studio','a wheel throwing class']
 ];
 bookings.forEach(([place,item],i)=>scenarios.push([place,item,item,place.replace(/^an? /,''),'availability, price, preparation and cancellation terms',problems[i+6]]));
 const related=['Tell me about a time you had to arrange a new time for an appointment.','Tell me about a time you contacted a business to change a reservation or request.',
 ...'a lost receipt|an unexpected fee|a long waiting list|a late delivery|a helpful employee|an incorrect order|a broken machine|a misunderstanding over the phone|a last-minute invitation|a delayed train|bad weather during an outing|a forgotten password|an early closing time|a missing ticket|a refund request|a damaged package|a crowded venue|a language barrier|a special dietary request|a surprise upgrade|a payment problem|a confusing website|a lost bag|a missed call|a double booking|a change of address|an urgent repair|a sold-out event|a wrong turn|an unexpected guest'.split('|').map(x=>'Tell me about an experience involving '+x+'. What did you do and how did it turn out?')];
 const issues='public transport|neighborhood safety|home cooking|remote work|adult education|local tourism|public libraries|music streaming|outdoor sports|family celebrations|volunteer work|recycling|online privacy|housing costs|community gardens|street food|children’s play spaces|car sharing|public art|pet care|daily exercise|workplace training|language learning|small businesses|travel planning|news reporting|gift giving|grocery shopping|customer service|school lunches|live entertainment|local festivals|health education|weekend jobs|city parks|water conservation|digital payments|home deliveries|public beaches|road safety|school uniforms|museum admission|career advice|sports clubs|book publishing|urban farming|weather forecasts|bike rentals|night markets|working hours|childcare|historic buildings|food waste|social media|community events'.split('|');
 const comparisonPool=[...comparisons.flat(),...issues.map(x=>'Think about '+x+' when you were younger. What is different today? Give an example from each period.')];
 const opinionPool=[...opinionTopics.flat(),...issues.map(x=>'What is one change you would recommend in the area of '+x+'? Who would benefit and why?')];
 const scenes=[
  "A baker is kneading dough on a wooden counter. There are trays of bread behind him.",
  "A woman is arranging a bouquet. Red and pink flowers fill the shop around her.",
  "A barista is pouring milk into a cup. A large coffee machine is behind him.",
  "A woman is guiding dark fabric through a sewing machine. A measuring tape hangs around her neck.",
  "A barber is trimming a customer's hair. The customer is sitting in front of a mirror.",
  "A woman is shaping a bowl on a pottery wheel. Shelves of finished pots line the wall.",
  "A mechanic is leaning over an engine. The hood of the car is raised.",
  "An artist is working on a landscape painting. The canvas is standing on an easel.",
  "A photographer is looking through a camera on a tripod. The sea stretches out in the background.",
  "Two men are playing acoustic guitars. They are seated next to one another outdoors.",
  "A group of dancers is rehearsing in a bright studio. Several people have their arms extended.",
  "A chef in a white uniform is slicing vegetables. Fresh produce covers the counter.",
  "A cashier is working at a checkout counter. Several groceries are waiting to be scanned.",
  "A carpenter wearing ear protection is sanding a piece of wood. Tools hang on the wall behind him.",
  "A gardener in a wide hat is watering flowering plants. She is holding a watering can.",
  "A technician is working on an open computer. He is reaching inside the case.",
  "Passengers are getting on a bus. Several people are waiting near the open door.",
  "Two cyclists are riding beside a river. A bridge crosses the water behind them.",
  "Two travelers are looking at a folded map. They are standing in front of an old building.",
  "A woman is raising her arm at the curb. A yellow taxi is approaching.",
  "Two people are in a small rowboat. Trees line the opposite shore.",
  "People are loading luggage into a car. The rear hatch is open.",
  "Two travelers are walking through a bright terminal. Each is pulling a suitcase.",
  "Passengers are sitting along the railing of a ferry. The sea is visible on the left.",
  "A man is filling his car at a gas station. He is standing beside the pump.",
  "Several pedestrians are crossing a busy street. White stripes mark the crosswalk.",
  "A woman is walking a dog in a park. Trees shade the path beside the water.",
  "A man is flying a colorful kite. He is standing on a grassy hill.",
  "Two people are setting up a tent. There is a lake behind the campsite.",
  "A group of hikers is following a rocky trail. Mountains rise in the distance.",
  "Passengers are waiting on a station platform. A train is approaching on the right.",
  "A man is washing a white van. Water is spraying across the side of the vehicle.",
  "Several people are practicing yoga outdoors. They are standing on mats with their arms raised.",
  "Two men are playing tennis. The player closest to the camera is holding his racket in front of him.",
  "A player is dribbling a basketball on an outdoor court. Another player is trying to block him.",
  "Several swimmers are moving through a pool. Floating ropes separate the lanes.",
  "A woman has just released a bowling ball. Her friends are watching from behind.",
  "Two women are jogging beside a river. Tall buildings are visible across the water.",
  "Two men are fishing from a wooden pier. One is standing near the railing.",
  "People are skating on an outdoor rink. Snow covers the ground beyond the ice.",
  "Two people are playing chess in a park. They are seated across from one another.",
  "A group of friends is playing cards outdoors. They are smiling and sitting around a table.",
  "A man is lifting a barbell above his head. Large weights are attached to both ends.",
  "Two people are playing table tennis. A net stretches across the blue table.",
  "Several riders are following a trail on horseback. Green hills fill the background.",
  "Two people are paddling a yellow kayak. They are wearing life jackets.",
  "A group is playing volleyball on the beach. Two players are reaching above the net.",
  "People are stretching on the grass. They are seated with their legs extended.",
  "A woman is folding a blue towel. A basket of laundry sits beside her.",
  "A man is vacuuming a living room rug. A sofa stands in front of large windows.",
  "Two people are preparing a meal. One is stirring a pan while the other cuts vegetables.",
  "A woman is reading on a balcony. There is a cup on the table beside her.",
  "A man is putting a shelving unit together. Instructions and tools are spread across the floor.",
  "Four people are having a meal outdoors. Several dishes are arranged on a wooden table.",
  "A woman is washing dishes at the sink. Clean plates are standing in a rack.",
  "Two people are decorating a Christmas tree. One is reaching up to place a star at the top.",
  "People are carrying cardboard boxes out of a truck. The rear door is open.",
  "A woman is ironing a striped shirt. Folded clothes are stacked nearby.",
  "A man is painting a wall blue. He is using a roller next to a ladder.",
  "A woman is setting a bowl on the kitchen floor. A cat is eating from it.",
  "A man is hanging curtains above a window. He has both arms raised.",
  "A woman is tying a ribbon around a gift. Wrapping paper covers part of the table.",
  "A man is cooking food on an outdoor grill. Smoke is rising from the open lid.",
  "Two people are planting flowers in a garden. A watering can is next to them.",
  "A dentist is examining a patient's teeth. A dental X-ray is visible behind the chair.",
  "A veterinarian is examining a dog. The dog is sitting on a metal table.",
  "A woman is checking a man's blood pressure. A cuff is wrapped around his arm.",
  "A lifeguard is looking through binoculars. People are swimming near the shore.",
  "A postal worker is delivering mail. He is standing by a white mailbox surrounded by flowers.",
  "Workers in bright vests are sweeping a sidewalk. Leaves are scattered along the path.",
  "Three firefighters are talking beside a red fire engine. They are holding their helmets.",
  "A worker is lifting a green crate. Several stacks of crates are beside a truck.",
  "Three workers are studying a plan at a construction site. One is pointing into the distance.",
  "A woman is giving a presentation. Two charts are projected behind her.",
  "Students are taking notes in a lecture hall. They are seated in rows.",
  "A reporter is holding a microphone toward a man. A camera is visible on the left.",
  "Two people are working in a laboratory. One is using a microscope while the other handles samples.",
  "Two people are looking at a sofa in a furniture store. Several lamps are on display.",
  "A woman is trying on a white shoe. Rows of shoes are displayed behind her.",
  "A vendor is handing a bag of fruit to a customer. Apples and oranges cover the stall."
];
 scenes.forEach((example,i)=>{
  const key='set'+Math.floor(i/16)+'-'+String(i%16).padStart(2,'0');
  pictures[key]=Object.freeze({src:'/static/toss-pictures/'+key+'.webp',context:example,example});
 });
 const workshops=`Bread making|Mixing dough|Shaping rolls|Baking sourdough
Photography|Choosing lenses|Outdoor portraits|Editing photos
Gardening|Preparing soil|Growing herbs|Saving seeds
Business writing|Formal emails|Meeting minutes|Project reports
Web design|Choosing colors|Page layout|User testing
Public speaking|Opening a speech|Using gestures|Handling questions
Cycling|Bike fitting|Road signals|Fixing a flat
Coffee brewing|Choosing beans|Grinding coffee|Making espresso
Pottery|Preparing clay|Using a wheel|Applying glaze
Film production|Writing dialogue|Camera angles|Sound editing
Camping|Selecting gear|Setting up camp|Cooking outside
Furniture restoration|Repairing joints|Removing paint|Polishing wood
Job search|Resume writing|Interview practice|Negotiating offers
Travel planning|Booking flights|Planning routes|Packing light
Sewing|Taking measurements|Cutting fabric|Making seams
Team leadership|Setting goals|Delegating tasks|Giving feedback
Illustration|Pencil sketches|Adding shadows|Digital coloring
Music production|Writing lyrics|Recording vocals|Mixing tracks
Flower arranging|Selecting flowers|Making bouquets|Decorating tables
Language study|Listening skills|Building vocabulary|Conversation practice
Community theater|Reading scripts|Stage movement|Costume design
Customer support|Greeting visitors|Handling complaints|Follow-up calls
Event planning|Finding venues|Working with vendors|Managing guests
Swimming|Breathing exercises|Freestyle basics|Practicing turns
Creative writing|Creating characters|Building suspense|Revising drafts
Local history|Early settlements|Historic maps|Restoring landmarks
Astronomy|Reading star charts|Using telescopes|Finding planets
News reporting|Research methods|Interview techniques|Checking facts
Retail management|Ordering stock|Window displays|Training staff
Interior design|Lighting options|Choosing materials|Arranging furniture
Running|Choosing shoes|Pacing strategies|Race preparation
Bird watching|Using binoculars|Recognizing calls|Tracking migration
Digital art|Drawing tablets|Working with layers|Printing artwork
Volunteer training|Welcoming families|Sorting donations|Organizing deliveries
Museum studies|Collecting objects|Designing exhibits|Guided tours
Robot building|Assembling parts|Programming movement|Testing sensors
Recycling|Sorting waste|Reusing containers|Composting
Podcasting|Choosing a topic|Recording interviews|Publishing episodes
Fashion design|Seasonal trends|Sketching outfits|Selecting fabrics
Library services|Digital catalogs|Borrowing books|Research assistance
Restaurant management|Designing menus|Taking orders|Scheduling shifts
Dance|Learning steps|Partner practice|Group rehearsal
City planning|Traffic patterns|Public spaces|Designing neighborhoods
Sailing|Reading tides|Tying knots|Raising sails
Graphic design|Logo sketches|Selecting fonts|Poster layouts
Animal care|Feeding routines|Dog training|Grooming basics`.split('\n').map(row=>row.split('|'));
 const clock=minutes=>((Math.floor(minutes/60)-1)%12+1)+':'+String(minutes%60).padStart(2,'0')+(minutes<720?' AM':' PM');
 workshops.forEach(([name,a,b,c],i)=>{
  const room='Room '+(101+i),other='Studio '+(i%8+1),time=540+i%6*15;
  const rows=[[clock(time),'Registration','Lobby'],[clock(time+30),a,room],[clock(time+105),b,other],[clock(time+225),c,room]];
  infoSets.push({title:name+' workshop',rows,
   prompts:['When and where will the session on '+a.toLowerCase()+' begin?',
    'I was told that '+b.toLowerCase()+' would take place in '+room+'. Is that right?',
    'Could you tell me about both sessions in '+room+' at the '+name.toLowerCase()+' workshop?'],
   hints:['The session on '+a.toLowerCase()+' starts at '+rows[1][0]+' in '+room+'.','No. The session on '+b.toLowerCase()+' takes place in '+other+'.',a+' at '+rows[1][0]+' and '+c+' at '+rows[3][0]+'.']});
  if(i<44){
   const subject=name.toLowerCase();
   const first=a.toLowerCase(),second=b.toLowerCase();
   responseClusters.push([
    ['How interested are you in '+subject+', and why?',
     'Where could someone in your neighborhood learn about '+subject+'?',
     'What do you already know about '+subject+', and where did you learn it?',
     'How much time could you spend on a '+subject+' course each week?'][i%4],
    ['Who would you ask for advice about '+subject+', and why?',
     'What would you like to find out about '+first+'?',
     'Would you prefer to study '+subject+' alone or with a friend? Why?',
     'What would make a class on '+second+' worth attending?',
     'Would you watch a short video about '+first+'? Why or why not?'][i%5],
    ['For a course on '+subject+', would you choose '+first+' or '+second+'? Explain your choice.',
     'What could an instructor do to make '+subject+' interesting for beginners? Give an example.',
     'Would an online course be a good way to learn about '+subject+'? Give reasons for your answer.'][i%3]
   ]);
  }
 });
 const notices=[
  ['Welcome to our','Please sign in at the front desk and pick up your materials before taking a seat. Our instructors will be available during the break to answer individual questions.'],
  ['Thank you for registering for our','Due to building maintenance, we have moved the first session to the second floor. Signs near the elevator will direct you to the new location.'],
  ['We still have a few places available in our','Bring a friend and receive a discount on both tickets. To reserve your seats, call the number listed on our website by Friday afternoon.'],
  ['This is a reminder about our','Each participant will have a chance to work with an experienced instructor. If you need to borrow equipment, please contact the organizers in advance.'],
  ['We are pleased to announce a new','No previous experience is necessary. Participants who complete the program will receive a certificate by mail.'],
  ['There has been a schedule change for our','Doors will open thirty minutes later than originally planned. Anyone unable to attend at the new time can request a full refund at the information desk.']
 ];
 workshops.forEach(([name,a,b,c],i)=>{
  const [start,end]=notices[i%notices.length];
  readPassages.push(start+' '+name.toLowerCase()+' workshop. We will begin with '+a.toLowerCase()+' and then move on to '+b.toLowerCase()+'. '+end);
  const [,closing]=notices[(i+Math.floor(i/3)+3)%notices.length];
  const location=['the downtown branch','the education center','the main auditorium','our riverside campus','the community hall'][i%5];
  const lead=['Thank you for joining our series on '+name.toLowerCase()+'.',
   'This weekend, we are bringing our popular '+name.toLowerCase()+' program to '+location+'.',
   'Have you ever wanted to learn more about '+name.toLowerCase()+'?',
   'Good evening. Here is an update for everyone enrolled in our '+name.toLowerCase()+' program.'][i%4];
  const event=['Our guest speaker will give a demonstration on '+c.toLowerCase()+' at '+clock(810+i%6*15)+'.',
   'After a brief review of '+b.toLowerCase()+', you will work in pairs on a project involving '+c.toLowerCase()+'.',
   'Join us on Saturday for a special session on '+c.toLowerCase()+' followed by a question period.'][i%3];
  readPassages.push(lead+' '+event+' '+closing);
 });
 readPassages.push('Attention, shoppers. Our outdoor market will close at four this afternoon because of the approaching storm. The indoor food hall will remain open until eight. Please use the covered walkway near the east entrance to reach the parking garage.',
 'You are listening to the morning traffic report. Road repairs on the west bridge have finished earlier than expected. The regular bus route will resume at noon, and express service will be available again in time for the evening commute.');
 issues.slice(0,44).forEach((x,i)=>opinions.push([
  'Should local governments spend more money on '+x+'? Give reasons for your answer.',
  'Do you think technology has improved the way people approach '+x+'? Use specific examples.',
  'Should schools devote more class time to discussing '+x+'? Explain your view.',
  'Which has a greater influence on attitudes toward '+x+', family or the media? Give examples.'
 ][i%4]));
 // Release prewritten groups in KST. Append only: archived exposure keys stay stable.
 const editions=[
  ['a winter storage area|a snowy destination|an indoor craft|the first workday of the year|a winter course|a film set in winter|a holiday concert|a frozen lake|a winter sale|a hot soup|an indoor exercise class|a heated pool|a book of essays|a New Year gathering|a cozy reading spot',
   'a ski school|a private lesson|equipment that was the wrong size|winter travel|seasonal jobs',
   'Winter photography|Snowshoeing|Soup making|Home insulation','winter clothing donations|indoor community sports|shorter winter workdays'],
  ['a favorite family photo|a family trip|a handmade card|an office celebration|a study partner|a romantic comedy|a love song|a park meeting spot|a gift for a relative|a meal for two|a partner workout|a swimming partner|a family memoir|a surprise party|a family game night',
   'a chocolate shop|a tasting session|a gift that arrived too late|family communication|holiday discounts',
   'Chocolate making|Card design|Family history|Portrait lighting','gifts at work|school reunions|family businesses'],
  ['a study corner|a campus tour|a new skill|a first day at work|a school orientation|a campus movie|a student band|a campus green|a stationery shop|a school cafeteria|a sports club|a beginner pool|a school library|a new classmate|a quiet weekday',
   'a driving school|a road lesson|conflicting class schedules|school technology|after-school clubs',
   'First aid|Study planning|Campus radio|Academic writing','later school start times|group assignments|school sports funding'],
  ['a sunny windowsill|a spring excursion|a nature sketch|a team picnic|an outdoor lesson|a nature film|an open-air concert|a flower trail|a plant shop|a spring vegetable|a woodland run|a lakeside swim|a travel journal|a spring outing|a rooftop terrace',
   'a garden center|a planting demonstration|an outdoor event moved indoors|spring festivals|public tree planting',
   'Wildflower walks|Composting at home|Landscape painting|Outdoor cooking','garden spaces at work|car-free weekends|wildlife protection'],
  ['a family keepsake|a trip with parents|a family craft|a staff appreciation event|a favorite teacher|a family drama|a song you learned at school|a family picnic spot|a flower stall|a celebration cake|a charity walk|a family swim|a childhood book|a mentor|a family photo album',
   'a portrait studio|a family photo session|a relative who needed special arrangements|family vacations|care for older relatives',
   'Family portraits|Cake decoration|Oral history|Accessible travel','family leave|intergenerational learning|community care'],
  ['a fan or air conditioner|a coastal walk|a summer project|a summer work schedule|a summer course|a summer blockbuster|a beach concert|a shaded trail|a swimwear shop|a cold noodle dish|an early morning run|a seaside pool|a summer reading list|a beach outing|a cool room on a hot day',
   'a surf shop|a board rental|a beach closure|summer recreation|water conservation at home',
   'Ocean science|Sunrise yoga|Paddle boarding|Cold desserts','public swimming lessons|summer school|beach cleanup programs']
 ];
 let released=0;
 function releaseThrough(month){
  if(!Number.isInteger(month))return;
  while(released<Math.min(month,editions.length)){
   const [themesList,role,events,debates]=editions[released++];
   themesList.split('|').forEach((subject,i)=>topicSets[themes[i]].push([
    'Describe '+subject+' in detail. What would someone notice first?',
    'Think about '+subject+'. How does it fit into your routine at this time of year?',
    'Recall a memorable experience involving '+subject+'. What happened first, and how did it end?'
   ]));
   const [place,item,incident,change,policy]=role.split('|');
   const problem=['The school has no skis in your size.','You bought the tasting as a gift, but the voucher arrived after the event.',
    'Your road lesson overlaps with a class you must attend.','The demonstration has moved indoors, and there are too few seats for your group.',
    'A relative uses a wheelchair, and the studio is upstairs with no elevator.','The beach has closed, and you have already paid for the board.'][released-1];
   scenarios.push([place,item,item,place.slice(2),'available dates, group size and fees',problem]);
   related.push('Tell me about a time you had to deal with '+incident+'. How did you handle it?');
   comparisonPool.push('Compare '+change+' today with what you remember from ten years ago. What led to the changes?');
   opinionPool.push('Thinking about '+change+', how might '+policy+' affect people in your community? Give your own view and explain it.');
   const venues=['Main hall','Community room','East wing','Studio B'];
   events.split('|').forEach((event,i)=>{
    const room=venues[i],at=clock(540+i*30),end=clock(645+i*30);
    infoSets.push({title:event+' open house',rows:[[at,'Introduction',room],[clock(585+i*30),'Group practice','Annex'],[end,'Questions and answers',room]],
     prompts:['Where and when does the '+event.toLowerCase()+' introduction take place?',
      'Is the group practice for '+event.toLowerCase()+' in '+room+'?',
      'Which two activities are in '+room+' during the '+event.toLowerCase()+' open house?'],
     hints:[room+' at '+at+'.','No, in the Annex.','Introduction at '+at+' and questions at '+end+'.']});
    responseClusters.push(['How interested are you in '+event.toLowerCase()+', and why?',
     'Where would you look for information on '+event.toLowerCase()+'?',
     'Would you prefer to learn about '+event.toLowerCase()+' through videos or a class? Explain.']);
    readPassages.push('Welcome to the '+event.toLowerCase()+' open house. The introductory talk will begin at '+at+' in the area marked '+room+'. Please collect your visitor badge at the entrance. A volunteer will show you the way to the annex for the group activity.');
    if(i<2)readPassages.push('Thanks for calling the '+event.toLowerCase()+' program office. Our next course starts on Saturday, and registration closes at noon on Thursday. To reserve a place for a group, leave your contact details and the number of participants after the tone.');
   });
   for(const topic of debates.split('|'))opinions.push('Some people want more support for '+topic+'. Do you agree with them? Give specific reasons and an example.');
  }
 }
 Object.freeze(pictures);
 return Object.freeze({releaseThrough,topicSets,unexpected,related,comparisonPool,opinionPool,topics,alternateTopics,scenarios,information,readPassages,responseClusters,infoSets,opinions,pictures,comparisons,opinionTopics});
})();
