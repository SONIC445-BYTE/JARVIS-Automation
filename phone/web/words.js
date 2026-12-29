/* Everything JARVIS says or shows, in English, Hindi and Bengali. {0} {1} are filled in. */
(function (root) {
'use strict';
const T = {
  // tabs and buttons
  talk: ['Talk', 'बात', 'কথা'], day: ['My day', 'मेरा दिन', 'আমার দিন'], pc: ['My PC', 'मेरा PC', 'আমার PC'], more: ['More', 'और', 'আরও'],
  tapToTalk: ['Tap and talk', 'दबाएँ और बोलें', 'চাপ দিয়ে বলুন'], tapToStop: ['Tap to stop', 'रोकने के लिए दबाएँ', 'থামাতে চাপ দিন'], typeHere: ['Or type here', 'या यहाँ लिखें', 'অথবা এখানে লিখুন'], send: ['Send', 'भेजें', 'পাঠান'],
  yes: ['Yes', 'हाँ', 'হ্যাঁ'], no: ['No', 'नहीं', 'না'], cancel: ['Cancel', 'रहने दें', 'থাক'], add: ['Add', 'जोड़ें', 'যোগ করুন'], remove: ['Delete', 'हटाएँ', 'মুছুন'], back: ['Back', 'वापस', 'ফিরে যান'], open: ['Open', 'खोलें', 'খুলুন'], on: ['On', 'चालू', 'চালু'], off: ['Off', 'बंद', 'বন্ধ'],
  call: ['Call', 'कॉल करें', 'কল করুন'], bySms: ['Open in SMS', 'SMS में खोलें', 'SMS-এ খুলুন'], byWhatsapp: ['Open in WhatsApp', 'WhatsApp में खोलें', 'WhatsApp-এ খুলুন'],
  youSaid: ['You said', 'आपने कहा', 'আপনি বলেছেন'],
  // talk
  hello: ['Hello{0}. What can I do for you?', 'नमस्ते{0}। मैं क्या करूँ?', 'নমস্কার{0}। কী করতে পারি?'], listening: ['I’m listening.', 'मैं सुन रहा हूँ।', 'আমি শুনছি।'], thinking: ['One moment.', 'एक पल।', 'এক মুহূর্ত।'],
  notHeard: ['I didn’t hear anything. Tap and try again.', 'कुछ सुनाई नहीं दिया। फिर से दबाकर बोलें।', 'কিছু শুনতে পাইনি। আবার চাপ দিয়ে বলুন।'],
  noMic: ['I may not use the microphone. You can allow it in the phone’s settings, or type.', 'मुझे माइक्रोफ़ोन की अनुमति नहीं है। फ़ोन की सेटिंग में अनुमति दें, या लिखें।', 'আমার মাইক্রোফোন ব্যবহারের অনুমতি নেই। ফোনের সেটিংসে অনুমতি দিন, অথবা লিখুন।'],
  noEar: ['This phone can’t turn speech into text in this language right now. Please type.', 'यह फ़ोन अभी इस भाषा में बोली को लिखाई में नहीं बदल सकता। कृपया लिखें।', 'এই ফোন এখন এই ভাষায় কথা থেকে লেখা করতে পারছে না। অনুগ্রহ করে লিখুন।'],
  unknown: ['I can’t do that yet. Under More you can see what I can do.', 'यह मैं अभी नहीं कर सकता। “और” में देखें कि मैं क्या कर सकता हूँ।', 'এটা আমি এখনও পারি না। “আরও” তে দেখুন আমি কী কী পারি।'],
  who: ['I’m JARVIS. I do small jobs on this phone, and I’m your line to JARVIS on your PC.', 'मैं JARVIS हूँ। मैं इस फ़ोन पर छोटे काम करता हूँ और आपके PC के JARVIS से जोड़ता हूँ।', 'আমি JARVIS। এই ফোনে ছোট কাজ করি, আর আপনার PC-র JARVIS-এর সঙ্গে জুড়ে দিই।'],
  night: ['Good night.', 'शुभ रात्रि।', 'শুভ রাত্রি।'], stopped: ['Stopped.', 'रुक गया।', 'থামলাম।'], okNot: ['Okay, I won’t.', 'ठीक है, नहीं करूँगा।', 'ঠিক আছে, করব না।'],
  help: ['For example: remind me at 5 to call the lab. Open WhatsApp. Torch on. What is 15 percent of 240?', 'जैसे: शाम 5 बजे माँ को फ़ोन करने की याद दिलाओ। WhatsApp खोलो। टॉर्च जलाओ।', 'যেমন: বিকেল ৫টায় মাকে ফোন করতে মনে করিয়ে দিও। WhatsApp খোলো। টর্চ জ্বালাও।'],
  held: ['That’s about a patient, so I don’t send it to the internet.', 'यह किसी मरीज़ के बारे में है, इसलिए मैं इसे इंटरनेट पर नहीं भेजता।', 'এটা একজন রোগীর ব্যাপারে, তাই আমি ইন্টারনেটে পাঠাই না।'],
  // reminders, alarms, timers
  remindWhen: ['When shall I remind you?', 'कब याद दिलाऊँ?', 'কখন মনে করাব?'], remindWhat: ['What shall I remind you of?', 'क्या याद दिलाऊँ?', 'কী মনে করাব?'], remindSet: ['I’ll remind you {1}: {0}', '{1} याद दिलाऊँगा: {0}', '{1} মনে করিয়ে দেব: {0}'],
  noTime: ['I didn’t get the time. Say it like “tomorrow at 8 in the morning”.', 'समय समझ नहीं आया। ऐसे कहें: “कल सुबह 8 बजे”।', 'সময়টা বুঝিনি। এভাবে বলুন: “কাল সকাল ৮টায়”।'],
  alarmWhen: ['For what time?', 'कितने बजे का?', 'কটার সময়?'], alarmSet: ['The alarm rings {0}.', '{0} का अलार्म लगा दिया।', '{0} অ্যালার্ম বাজবে।'], alarmFar: ['The phone’s alarm only knows the next 24 hours. Shall I remind you {0} instead?', 'फ़ोन का अलार्म सिर्फ़ अगले 24 घंटे का होता है। {0} याद दिला दूँ?', 'ফোনের অ্যালার্ম শুধু পরের ২৪ ঘণ্টার জন্য। {0} মনে করিয়ে দেব?'],
  timerLong: ['For how long?', 'कितनी देर का?', 'কতক্ষণের?'], timerSet: ['The timer runs: {0}.', 'टाइमर चालू है: {0}।', 'টাইমার চলছে: {0}।'], clockOpen: ['Here are your alarms. You can switch them off there.', 'ये रहे आपके अलार्म। यहीं से बंद कर सकते हैं।', 'এই যে আপনার অ্যালার্ম। এখান থেকেই বন্ধ করতে পারেন।'],
  noClock: ['I found no clock app that takes this.', 'ऐसा कोई घड़ी ऐप नहीं मिला।', 'এমন কোনো ঘড়ি অ্যাপ পাইনি।'], wakeUp: ['Wake up', 'उठने का समय', 'ওঠার সময়'],
  everyDay: ['every day', 'हर दिन', 'প্রতিদিন'], everyWeek: ['every week', 'हर हफ़्ते', 'প্রতি সপ্তাহে'], today: ['today at {0}', 'आज {0}', 'আজ {0}'], tomorrow: ['tomorrow at {0}', 'कल {0}', 'কাল {0}'], onDay: ['on {0} at {1}', '{0}, {1}', '{0}, {1}'],
  // apps, calls, messages
  opening: ['Opening {0}.', '{0} खोल रहा हूँ।', '{0} খুলছি।'], noApp: ['I found no app called {0}.', '{0} नाम का कोई ऐप नहीं मिला।', '{0} নামে কোনো অ্যাপ পাইনি।'], whichApp: ['Which one?', 'कौन सा?', 'কোনটা?'],
  whichPerson: ['Who do you mean?', 'किसको?', 'কাকে?'], noPerson: ['I found nobody called {0} in your contacts.', 'आपके संपर्कों में {0} नहीं मिला।', 'আপনার কন্টাক্টে {0} পাইনি।'], noContacts: ['I may not look into your contacts. You can allow it, or say the number.', 'मुझे संपर्क देखने की अनुमति नहीं है। अनुमति दें, या नंबर बोलें।', 'আমার কন্টাক্ট দেখার অনুমতি নেই। অনুমতি দিন, অথবা নম্বর বলুন।'],
  callReady: ['{0} is ready. You press Call.', '{0} तैयार है। कॉल आप दबाएँ।', '{0} তৈরি। কল আপনি চাপবেন।'], msgWhat: ['What shall I write to {0}?', '{0} को क्या लिखूँ?', '{0}-কে কী লিখব?'], msgReady: ['Your message to {0} is ready. You press Send.', '{0} के लिए संदेश तैयार है। भेजना आपको है।', '{0}-এর জন্য মেসেজ তৈরি। পাঠাবেন আপনি।'], msgTo: ['Message to {0}', '{0} को संदेश', '{0}-কে মেসেজ'],
  searching: ['I’m opening the search.', 'खोज खोल रहा हूँ।', 'সার্চ খুলছি।'],
  // notes and lists
  noted: ['Noted.', 'लिख लिया।', 'লিখে রাখলাম।'], listed: ['It’s on your list: {0}', 'सूची में जोड़ दिया: {0}', 'তালিকায় রাখলাম: {0}'],
  reminders: ['Reminders', 'रिमाइंडर', 'রিমাইন্ডার'], todo: ['To do', 'करने के काम', 'করণীয়'], notes: ['Notes', 'नोट', 'নোট'], nothingYet: ['Nothing here yet.', 'अभी कुछ नहीं।', 'এখনও কিছু নেই।'], newReminder: ['Say or type: remind me at 5 to…', 'बोलें या लिखें: शाम 5 बजे याद दिलाओ…', 'বলুন বা লিখুন: বিকেল ৫টায় মনে করিয়ে দিও…'], newTodo: ['Something to do', 'नया काम', 'নতুন কাজ'], newNote: ['A new note', 'नया नोट', 'নতুন নোট'],
  brief: ['{0} {1} {2}', '{0} {1} {2}', '{0} {1} {2}'], goodMorning: ['Good morning{0}.', 'सुप्रभात{0}।', 'সুপ্রভাত{0}।'], goodDay: ['Good afternoon{0}.', 'नमस्ते{0}।', 'শুভ দুপুর{0}।'], goodEvening: ['Good evening{0}.', 'शुभ संध्या{0}।', 'শুভ সন্ধ্যা{0}।'],
  briefDate: ['It’s {0}.', 'आज {0} है।', 'আজ {0}।'], briefRem: ['Still to come today: {0}.', 'आज बाकी: {0}।', 'আজ বাকি: {0}।'], briefNoRem: ['No more reminders today.', 'आज और कोई रिमाइंडर नहीं।', 'আজ আর কোনো রিমাইন্ডার নেই।'], briefTodo: ['To do: {0}.', 'करने के काम: {0}।', 'করণীয়: {0}।'], briefNoTodo: ['Your list is empty.', 'सूची खाली है।', 'তালিকা খালি।'], readBrief: ['Read me my day', 'मेरा दिन सुनाओ', 'আমার দিনটা শোনাও'],
  // the phone
  torchOn: ['The torch is on.', 'टॉर्च जल रही है।', 'টর্চ জ্বলছে।'], torchOff: ['The torch is off.', 'टॉर्च बंद है।', 'টর্চ বন্ধ।'], noTorch: ['This phone gives me no torch.', 'इस फ़ोन में टॉर्च नहीं मिली।', 'এই ফোনে টর্চ পাইনি।'], volumeAt: ['The volume is at {0} percent.', 'आवाज़ {0} प्रतिशत पर है।', 'আওয়াজ {0} শতাংশে।'], batteryAt: ['The battery is at {0} percent.', 'बैटरी {0} प्रतिशत है।', 'ব্যাটারি {0} শতাংশ।'], charging: ['It is charging.', 'चार्ज हो रही है।', 'চার্জ হচ্ছে।'],
  hereYouAre: ['Here you are.', 'यह लीजिए।', 'এই নিন।'], switchYourself: ['Android lets only you switch this. Here is the place.', 'यह स्विच सिर्फ़ आप बदल सकते हैं। यह रही जगह।', 'এটা শুধু আপনিই বদলাতে পারেন। এই যে জায়গাটা।'], timeIs: ['It’s {0}.', 'अभी {0} हैं।', 'এখন {0}।'], dateIs: ['It’s {0}.', '{0}।', '{0}।'], sumIs: ['That makes {0}.', '{0} होता है।', '{0} হয়।'], unitIs: ['{0} is {1} {2}.', '{0} = {1} {2}', '{0} = {1} {2}'], noSum: ['That can’t be worked out.', 'यह हिसाब नहीं हो सकता।', 'এটা হিসাব করা যায় না।'],
  failed: ['That didn’t work.', 'यह नहीं हो पाया।', 'এটা হলো না।'],
  // the PC
  pcNone: ['No PC is paired yet.', 'अभी कोई PC जुड़ा नहीं है।', 'এখনও কোনো PC জোড়া হয়নি।'], pcWhat: ['Connect this phone to JARVIS on your PC: see what it is doing, stop it, answer its questions, and take over when it gets stuck.', 'इस फ़ोन को अपने PC के JARVIS से जोड़ें: देखें वह क्या कर रहा है, उसे रोकें, उसके सवालों का जवाब दें, और अटकने पर खुद सँभालें।', 'এই ফোনটা আপনার PC-র JARVIS-এর সঙ্গে জুড়ুন: কী করছে দেখুন, থামান, প্রশ্নের উত্তর দিন, আর আটকে গেলে নিজে হাতে নিন।'],
  pcStep1: ['On the PC, say: “Jarvis, pair my phone.” It shows a code.', 'PC पर कहें: “Jarvis, pair my phone.” वह एक कोड दिखाएगा।', 'PC-তে বলুন: “Jarvis, pair my phone.” একটা কোড দেখাবে।'], pcStep2: ['Phone and PC must be on the same Wi-Fi.', 'फ़ोन और PC एक ही Wi-Fi पर हों।', 'ফোন আর PC একই Wi-Fi-তে থাকতে হবে।'], pcStep3: ['Type the code here.', 'कोड यहाँ लिखें।', 'কোডটা এখানে লিখুন।'], pair: ['Pair', 'जोड़ें', 'জুড়ুন'], pcCode: ['The 16 characters from the PC', 'PC के 16 अक्षर', 'PC-র ১৬টি অক্ষর'], pcAddress: ['PC address, only if it isn’t found', 'PC का पता, सिर्फ़ जब न मिले', 'PC-র ঠিকানা, শুধু না পেলে'],
  pcLooking: ['Looking for the PC…', 'PC खोज रहा हूँ…', 'PC খুঁজছি…'], pcNotFound: ['I can’t find the PC. Is JARVIS running there, and are both on the same Wi-Fi?', 'PC नहीं मिला। क्या वहाँ JARVIS चल रहा है और दोनों एक ही Wi-Fi पर हैं?', 'PC পাচ্ছি না। ওখানে JARVIS চলছে তো, আর দুটোই একই Wi-Fi-তে তো?'], pcWrong: ['That code isn’t right, or it is too old. Ask the PC for a new one.', 'कोड सही नहीं है या पुराना है। PC से नया माँगें।', 'কোডটা ঠিক নয় বা পুরোনো। PC থেকে নতুন নিন।'], pcFake: ['Something answered that isn’t your PC. I didn’t connect.', 'किसी और ने जवाब दिया, आपके PC ने नहीं। मैं नहीं जुड़ा।', 'আপনার PC নয়, অন্য কিছু উত্তর দিয়েছে। আমি জুড়িনি।'],
  pcPaired: ['Paired with {0}.', '{0} से जुड़ गया।', '{0}-এর সঙ্গে জোড়া হলো।'], pcOn: ['Connected to {0}', '{0} से जुड़ा है', '{0}-এর সঙ্গে জোড়া'], pcAway: ['{0} can’t be reached', '{0} नहीं मिल रहा', '{0} পাওয়া যাচ্ছে না'], pcTry: ['Try again', 'फिर कोशिश करें', 'আবার চেষ্টা করুন'], pcIdle: ['JARVIS is waiting for an order.', 'JARVIS आदेश की प्रतीक्षा में है।', 'JARVIS আদেশের অপেক্ষায়।'], pcStop: ['Stop', 'रोको', 'থামাও'], pcAsks: ['JARVIS asks', 'JARVIS पूछता है', 'JARVIS জিজ্ঞেস করছে'], pcOrder: ['An order for the PC', 'PC के लिए आदेश', 'PC-র জন্য আদেশ'], pcJobs: ['What it did', 'क्या किया', 'কী করেছে'],
  pcSent: ['I told your PC: {0}', 'PC को बताया: {0}', 'PC-কে বললাম: {0}'], pcControl: ['Take control', 'खुद सँभालें', 'নিজে হাতে নিন'], pcControlWhy: ['For a “Are you human?” check or a sign-in that only you may do. You see the window in front and can tap in it.', '“क्या आप इंसान हैं?” जाँच या साइन-इन के लिए, जो सिर्फ़ आप कर सकते हैं। सामने की विंडो दिखेगी और आप उसमें दबा सकेंगे।', '“আপনি কি মানুষ?” যাচাই বা সাইন-ইনের জন্য, যা শুধু আপনিই পারেন। সামনের উইন্ডোটা দেখবেন আর তাতে চাপ দিতে পারবেন।'], pcHandBack: ['Hand back', 'वापस दें', 'ফিরিয়ে দিন'], needLock: ['Set a screen lock on this phone first. Otherwise anyone who holds it could use your PC.', 'पहले इस फ़ोन में स्क्रीन लॉक लगाएँ। नहीं तो जिसके हाथ में फ़ोन हो, वह आपका PC चला सकेगा।', 'আগে এই ফোনে স্ক্রিন লক দিন। নইলে যার হাতে ফোন, সে-ই আপনার PC চালাতে পারবে।'], pcKeyboard: ['Type', 'लिखें', 'লিখুন'], pcForget: ['Forget this PC', 'इस PC को भूल जाओ', 'এই PC ভুলে যাও'], pcForgetSure: ['Forget this PC? You need a new code to pair again.', 'इस PC को भूल जाऊँ? फिर जोड़ने के लिए नया कोड चाहिए।', 'এই PC ভুলে যাব? আবার জুড়তে নতুন কোড লাগবে।'], pcWaitPicture: ['Waiting for the picture…', 'तस्वीर आ रही है…', 'ছবি আসছে…'], demo: ['Sample PC, only to show how it looks', 'नमूना PC, सिर्फ़ दिखाने के लिए', 'নমুনা PC, শুধু দেখানোর জন্য'],
  pcListen: ['Listening', 'सुन रहा हूँ', 'শুনছি'], pcThink: ['Thinking', 'सोच रहा हूँ', 'ভাবছি'], pcSpeak: ['Speaking', 'बोल रहा हूँ', 'বলছি'], pcWork: ['Working', 'काम कर रहा हूँ', 'কাজ করছি'],
  pcTooFar: ['On the PC I can only set a reminder for the next 24 hours. I can set it on this phone instead: say it without “PC”.', 'PC पर मैं सिर्फ़ अगले 24 घंटे का रिमाइंडर लगा सकता हूँ। इस फ़ोन पर लगाने के लिए इसे “PC” के बिना कहें।', 'PC-তে শুধু আগামী ২৪ ঘণ্টার রিমাইন্ডার দিতে পারি। এই ফোনে দিতে হলে “PC” না বলে বলুন।'],
  // more
  canDo: ['What I can do', 'मैं क्या कर सकता हूँ', 'আমি যা পারি'], soon: ['Coming soon', 'जल्द आ रहा है', 'শীঘ্রই আসছে'], setup: ['Settings', 'सेटिंग', 'সেটিংস'], log: ['What JARVIS did', 'JARVIS ने क्या किया', 'JARVIS যা করেছে'], logWhy: ['Only on this phone. The last 200 entries.', 'सिर्फ़ इसी फ़ोन में। आख़िरी 200।', 'শুধু এই ফোনে। শেষ ২০০টি।'],
  language: ['Language', 'भाषा', 'ভাষা'], yourName: ['Your name', 'आपका नाम', 'আপনার নাম'], speakAnswers: ['Speak the answers', 'जवाब बोलकर दें', 'উত্তর বলে শোনান'], asAssistant: ['Open JARVIS by holding the Home or power button', 'होम या पावर बटन दबाकर JARVIS खोलें', 'হোম বা পাওয়ার বোতাম ধরে JARVIS খুলুন'], choose: ['Choose', 'चुनें', 'বেছে নিন'], homeButton: ['Talk button on the home screen', 'होम स्क्रीन पर बोलने का बटन', 'হোম স্ক্রিনে কথা বলার বোতাম'], exact: ['Reminders to the minute', 'ठीक समय पर रिमाइंडर', 'ঠিক সময়ে রিমাইন্ডার'], allow: ['Allow', 'अनुमति दें', 'অনুমতি দিন'], allowed: ['Allowed', 'अनुमति है', 'অনুমতি আছে'],
  privacy: ['What stays where', 'क्या कहाँ रहता है', 'কী কোথায় থাকে'], privacy1: ['Notes, lists, reminders and this record stay on this phone. JARVIS has no server.', 'नोट, सूची, रिमाइंडर और यह रिकॉर्ड इसी फ़ोन में रहते हैं। JARVIS का कोई सर्वर नहीं है।', 'নোট, তালিকা, রিমাইন্ডার আর এই রেকর্ড এই ফোনেই থাকে। JARVIS-এর কোনো সার্ভার নেই।'], privacy2: ['Speech becomes text in your phone’s own speech service. If it can’t do your language offline, it sends the sound to its maker, usually Google. So please don’t say a patient’s name.', 'बोली को लिखाई में आपके फ़ोन की अपनी सेवा बदलती है। ऑफ़लाइन न हो सके तो आवाज़ उसके निर्माता को, अक्सर Google को, जाती है। इसलिए कृपया मरीज़ का नाम न बोलें।', 'কথাকে লেখায় বদলায় আপনার ফোনের নিজের পরিষেবা। অফলাইনে না পারলে শব্দটা তার নির্মাতার কাছে, সাধারণত Google-এ, যায়। তাই অনুগ্রহ করে রোগীর নাম বলবেন না।'], privacy3: ['The PC is reached over your own Wi-Fi, encrypted. Anything about a patient stays on the PC’s screen.', 'PC से बात आपके अपने Wi-Fi पर, एन्क्रिप्ट होकर होती है। मरीज़ से जुड़ी हर बात PC की स्क्रीन पर ही रहती है।', 'PC-র সঙ্গে কথা হয় আপনার নিজের Wi-Fi-তে, এনক্রিপ্ট করে। রোগীর ব্যাপারে সব কিছু PC-র পর্দাতেই থাকে।'], eraseAll: ['Delete everything', 'सब कुछ हटाएँ', 'সব মুছুন'], eraseSure: ['Delete all notes, lists, reminders, the record and the pairing? This can’t be undone.', 'सारे नोट, सूची, रिमाइंडर, रिकॉर्ड और PC का जोड़ हटा दूँ? यह वापस नहीं होगा।', 'সব নোট, তালিকা, রিমাইন্ডার, রেকর্ড আর PC-র জোড় মুছে দেব? এটা ফেরানো যাবে না।'], erased: ['Everything is deleted.', 'सब हटा दिया।', 'সব মুছে দিয়েছি।'], version: ['Test version {0}', 'परीक्षण संस्करण {0}', 'পরীক্ষামূলক সংস্করণ {0}'],
  welcome: ['Hello, I’m JARVIS.', 'नमस्ते, मैं JARVIS हूँ।', 'নমস্কার, আমি JARVIS।'], welcomeAsk: ['What shall I call you?', 'आपको किस नाम से बुलाऊँ?', 'আপনাকে কী বলে ডাকব?'], start: ['Start', 'शुरू करें', 'শুরু করুন']
};
/* what it can do: examples a person can tap to try */
const CAN = [
  ['clock', ['Reminders and alarms', 'रिमाइंडर और अलार्म', 'রিমাইন্ডার ও অ্যালার্ম'], [['Remind me at 5 to call the lab', 'शाम 5 बजे माँ को फ़ोन करने की याद दिलाओ', 'বিকেল ৫টায় মাকে ফোন করতে মনে করিয়ে দিও'], ['Wake me up at 6 am', 'सुबह 6 बजे जगा देना', 'সকাল ৬টায় ডেকে দিও'], ['Set a timer for 10 minutes', '10 मिनट का टाइमर लगाओ', '১০ মিনিটের টাইমার দাও']]],
  ['app', ['Apps, calls, messages', 'ऐप, कॉल, संदेश', 'অ্যাপ, কল, মেসেজ'], [['Open WhatsApp', 'WhatsApp खोलो', 'WhatsApp খোলো'], ['Call Rahul', 'राहुल को फ़ोन करो', 'রাহুলকে ফোন করো'], ['Message Priya that I am late', 'प्रिया को मैसेज करो कि मैं लेट हूँ', 'প্রিয়াকে মেসেজ করো যে আমি দেরি করব'], ['Search for dengue guidelines', 'डेंगू के लक्षण सर्च करो', 'ডেঙ্গুর লক্ষণ সার্চ করো']]],
  ['list', ['Notes and lists', 'नोट और सूची', 'নোট ও তালিকা'], [['Note that the library closes at 8', 'लाइब्रेरी 8 बजे बंद होती है नोट करो', 'লাইব্রেরি ৮টায় বন্ধ হয় লিখে রাখো'], ['Add milk to my list', 'दूध लिस्ट में डालो', 'দুধ লিস্টে যোগ করো'], ['What is my day?', 'आज का दिन कैसा है', 'আজকের দিন কেমন']]],
  ['phone', ['This phone', 'यह फ़ोन', 'এই ফোন'], [['Torch on', 'टॉर्च जलाओ', 'টর্চ জ্বালাও'], ['Volume 50', 'आवाज़ 50 करो', 'আওয়াজ ৫০ করো'], ['How much battery is left?', 'बैटरी कितनी है', 'ব্যাটারি কত']]],
  ['sum', ['Sums, units, date', 'हिसाब, माप, तारीख', 'হিসাব, মাপ, তারিখ'], [['What is 15 percent of 240?', '12 गुणा 8 कितना होता है', '১২ গুণ ৮ কত'], ['70 kg in pounds', '5 किलोमीटर में कितने मील', '৫ কিলোমিটারে কত মাইল'], ['What is the date?', 'आज क्या तारीख है', 'আজ কত তারিখ']]],
  ['pc', ['Your PC', 'आपका PC', 'আপনার PC'], [['On my PC open Notepad', 'PC पर नोटपैड खोलो', 'কম্পিউটারে নোটপ্যাড খোলো'], ['What is my PC doing?', 'मेरा PC क्या कर रहा है', 'আমার PC কী করছে']]]
];
/* what is planned; nothing here can be tapped into doing something */
const SOON = [
  [['“Hey Jarvis” without touching the phone', 'फ़ोन छुए बिना “Hey Jarvis”', 'ফোন না ছুঁয়ে “Hey Jarvis”']],
  [['Ask anything', 'कुछ भी पूछें', 'যা খুশি জিজ্ঞেস করুন'], ['With an AI model you choose. Never with patient data.', 'आपके चुने हुए AI मॉडल से। मरीज़ का डेटा कभी नहीं।', 'আপনার বেছে নেওয়া AI মডেল দিয়ে। রোগীর তথ্য কখনও নয়।']],
  [['Reach the PC from anywhere', 'कहीं से भी PC तक', 'যে কোনো জায়গা থেকে PC'], ['Today both must be on the same Wi-Fi.', 'अभी दोनों एक ही Wi-Fi पर होने चाहिए।', 'এখন দুটোই একই Wi-Fi-তে থাকতে হয়।']],
  [['A spoken morning brief at a set time', 'तय समय पर सुबह की जानकारी', 'ঠিক সময়ে সকালের খবর']],
  [['Calendar and e-mail', 'कैलेंडर और ई-मेल', 'ক্যালেন্ডার ও ই-মেল']],
  [['Read a page with the camera', 'कैमरे से पन्ना पढ़ना', 'ক্যামেরা দিয়ে পাতা পড়া']],
  [['Files between phone and PC', 'फ़ोन और PC के बीच फ़ाइलें', 'ফোন ও PC-র মধ্যে ফাইল']],
  [['Whole jobs in several steps', 'कई चरणों के पूरे काम', 'কয়েক ধাপের পুরো কাজ'], ['“Every evening, collect my notes and make a list for tomorrow.”', '“हर शाम मेरे नोट इकट्ठा करो और कल की सूची बनाओ।”', '“রোজ সন্ধ্যায় আমার নোট জড়ো করে কালকের তালিকা বানাও।”']],
  [['Undo what JARVIS did on the PC', 'PC पर किया काम वापस लेना', 'PC-তে করা কাজ ফেরানো']],
  [['Talk to JARVIS in a phone call', 'फ़ोन कॉल पर JARVIS से बात', 'ফোন কলে JARVIS-এর সঙ্গে কথা']],
  [['iPhone', 'iPhone', 'iPhone']]
];
/* What the PC and the notifications say, always in English there. * is a part that stays as it is. */
const SAID = {
  'This is about a patient, so it stays on the PC.': ['', 'यह किसी मरीज़ के बारे में है, इसलिए PC पर ही रहेगा।', 'এটা কোনো রোগীর বিষয়, তাই PC-তেই থাকবে।'],
  'JARVIS has a question that needs an answer at the PC.': ['', 'JARVIS का एक सवाल है, जिसका जवाब PC पर ही देना होगा।', 'JARVIS-এর একটা প্রশ্ন আছে, উত্তর PC-তেই দিতে হবে।'],
  'Do this at the PC: *?': ['', 'PC पर यह करूँ: *?', 'PC-তে এটা করব: *?'],
  'It\'s open.': ['', 'खुल गया।', 'খুলে গেছে।'], 'It\'s closed.': ['', 'बंद हो गया।', 'বন্ধ হয়ে গেছে।'], 'Done.': ['', 'हो गया।', 'হয়ে গেছে।'],
  'The reminder is set.': ['', 'रिमाइंडर लग गया।', 'রিমাইন্ডার দেওয়া হয়েছে।'], 'The alarm is set.': ['', 'अलार्म लग गया।', 'অ্যালার্ম দেওয়া হয়েছে।'], 'The volume is changed.': ['', 'आवाज़ बदल गई।', 'শব্দ বদলে গেছে।'],
  'I did it, but I couldn\'t see for certain that it worked.': ['', 'मैंने किया, पर पक्का नहीं देख पाया कि हुआ या नहीं।', 'করেছি, তবে হয়েছে কি না নিশ্চিত দেখতে পাইনি।'],
  'I don\'t do that from a phone. Please do it at the PC.': ['', 'यह मैं फ़ोन से नहीं करता। कृपया PC पर करें।', 'এটা আমি ফোন থেকে করি না। PC-তে করুন।'],
  'That didn\'t work. Please look at the PC.': ['', 'यह नहीं हो पाया। कृपया PC पर देखें।', 'এটা হলো না। PC-তে দেখুন।'],
  'Someone is using JARVIS at the PC right now, so I didn\'t do it. Try again in a minute.': ['', 'अभी कोई PC पर JARVIS से बात कर रहा है, इसलिए मैंने यह नहीं किया। एक मिनट बाद फिर कहें।', 'এখন কেউ PC-তে JARVIS-এর সঙ্গে কথা বলছে, তাই করিনি। এক মিনিট পরে আবার বলুন।'],
  'I\'m still busy with your last order.': ['', 'मैं अभी आपके पिछले काम में लगा हूँ।', 'আগের কাজটা এখনও করছি।'], 'Okay, I didn\'t do it.': ['', 'ठीक है, मैंने नहीं किया।', 'ঠিক আছে, করিনি।'],
  'That was too long ago, so I didn\'t do it. Please ask again.': ['', 'बहुत देर हो गई थी, इसलिए मैंने नहीं किया। कृपया फिर कहें।', 'অনেক দেরি হয়ে গেছে, তাই করিনি। আবার বলুন।'],
  'JARVIS is here.': ['', 'JARVIS यहीं है।', 'JARVIS এখানেই আছে।'], 'The job stopped before its end. Please look at the PC.': ['', 'काम पूरा होने से पहले रुक गया। कृपया PC पर देखें।', 'কাজ শেষ হওয়ার আগেই থেমে গেছে। PC-তে দেখুন।'],
  'All * steps are done, and each one was checked.': ['', 'सभी * चरण पूरे हुए, और हर एक जाँचा गया।', 'সব *টি ধাপ শেষ, প্রতিটি মিলিয়ে দেখা হয়েছে।'],
  'Okay, I haven\'t done any of it.': ['', 'ठीक है, मैंने इसमें से कुछ नहीं किया।', 'ঠিক আছে, এর কিছুই করিনি।'],
  'Only a browser window can be controlled from the phone. Bring it to the front at the PC, or ask JARVIS to open the browser.': ['', 'फ़ोन से सिर्फ़ ब्राउज़र की खिड़की चलाई जा सकती है। PC पर उसे सामने लाएँ, या JARVIS से ब्राउज़र खोलने को कहें।', 'ফোন থেকে শুধু ব্রাউজারের জানালা চালানো যায়। PC-তে সেটা সামনে আনুন, বা JARVIS-কে ব্রাউজার খুলতে বলুন।'],
  'This window seems to be about a patient, so it stays on the PC.': ['', 'यह खिड़की किसी मरीज़ के बारे में लगती है, इसलिए PC पर ही रहेगी।', 'এই জানালা কোনো রোগীর বিষয়ে মনে হচ্ছে, তাই PC-তেই থাকবে।'],
  'I can\'t read this window, so I can\'t tell whether it is about a patient. It stays on the PC.': ['', 'मैं यह खिड़की पढ़ नहीं पा रहा, इसलिए नहीं बता सकता कि यह किसी मरीज़ के बारे में है या नहीं। यह PC पर ही रहेगी।', 'এই জানালা পড়তে পারছি না, তাই এটা কোনো রোগীর কি না বলতে পারছি না। PC-তেই থাকবে।'],
  'JARVIS is working right now. Stop it first, or wait until it has finished.': ['', 'JARVIS अभी काम कर रहा है। पहले उसे रोकें, या पूरा होने तक रुकें।', 'JARVIS এখন কাজ করছে। আগে থামান, বা শেষ হওয়া পর্যন্ত অপেক্ষা করুন।'],
  'Control is over.': ['', 'अब PC आपके हाथ में नहीं है।', 'নিয়ন্ত্রণ শেষ।'],
  'Stop': ['', 'रोकें', 'থামান'], 'Disconnect': ['', 'अलग करें', 'বিচ্ছিন্ন করুন'], 'Yes': ['', 'हाँ', 'হ্যাঁ'], 'No': ['', 'नहीं', 'না'],
  'Questions from the PC': ['', 'PC के सवाल', 'PC-র প্রশ্ন'], 'Done on the PC': ['', 'PC पर पूरा हुआ', 'PC-তে শেষ'], 'Reminders': ['', 'रिमाइंडर', 'রিমাইন্ডার']
};
const LANGS = [['en', 'English', 'en-IN'], ['hi', 'हिन्दी', 'hi-IN'], ['bn', 'বাংলা', 'bn-IN']];
let at = 0;
const t = (k, ...a) => (T[k] ? T[k][at] : k).replace(/\{(\d)\}/g, (_, i) => a[i] === undefined ? '' : a[i]);
/* Keep.said in the Android part does the same for the notifications */
function said(text) {
  for (const k in SAID) {
    const i = k.indexOf('*'), out = SAID[k][at];
    if (!out) continue;
    if (i < 0 ? text === k : text.length >= k.length && text.startsWith(k.slice(0, i)) && text.endsWith(k.slice(i + 1))) return i < 0 ? out : out.replace('*', () => text.slice(i, text.length - (k.length - i - 1)));
  }
  return text;
}
const spoken = () => Object.fromEntries(Object.entries(SAID).filter(x => x[1][at]).map(([k, v]) => [k, v[at]]));
const api = { t, T, CAN, SOON, SAID, LANGS, said, spoken, use(l) { at = Math.max(0, LANGS.findIndex(x => x[0] === l)); }, lang: () => LANGS[at], pick: a => a ? a[at] : '' };
if (typeof module !== 'undefined') module.exports = api; else root.JarvisWords = api;
})(this);
