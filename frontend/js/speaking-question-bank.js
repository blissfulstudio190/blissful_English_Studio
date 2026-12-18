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
 const pictures=Object.freeze({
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
 });
 const comparisons=[
  ['What did you enjoy doing when you were younger, and what do you enjoy doing now?','Describe how your morning routine changed as you grew older.','What was your favorite place to visit before, and where do you go now?'],
  ['Compare how you spent your free time in the past with how you spend it now.','Compare the way you communicate with friends today and several years ago.','How have your shopping habits changed over time? Compare two periods.'],
  ['Compare how people in your community spend their free time now with how they did several years ago. Why has this changed?','Compare how people in your community obtain information now and in the past. Explain what drove the changes.','Compare attitudes toward work-life balance across generations. Describe changes and their effects.']
 ];
 const opinionTopics=[
  ['What is one thing you like to do with your phone? Explain why.','What is one activity you enjoy doing with friends? Explain why.','Which place in your neighborhood is useful to you? Explain why.'],
  ['What is one everyday service that has become easier to use because of technology? Why?','Which is more useful for a busy person: shopping online or in a local store? Explain.','What is one change that could improve public spaces in your area? Give reasons.'],
  ['Many everyday services are becoming digital. Discuss the benefits and challenges this creates for different groups of people.','Discuss the advantages and disadvantages of flexible work hours for workers and employers.','Should cities invest more in shared public spaces? Discuss benefits, costs and possible alternatives.']
 ];
 return Object.freeze({topics,alternateTopics,scenarios,information,readPassages,responseClusters,infoSets,opinions,pictures,comparisons,opinionTopics});
})();
