-- Saved replies: ready-made answers that staff start a ticket reply from.
-- Each reply is written in one of the five forms customers write in: English, Hindi
-- in Devanagari, Hinglish (Hindi in Latin letters), Bangla in Bengali script, and
-- Banglish (Bangla in Latin letters). The keys match app/labels.py and app/display.py,
-- and tests/test_invariants.py keeps these CHECK constraints in step with them.
-- A reply with a team is for that team (and admins) only. No team means every team.

CREATE TABLE saved_replies (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 80),
    body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 2000),
    language TEXT NOT NULL CHECK (language IN ('en', 'hi', 'bn')),
    script TEXT NOT NULL CHECK (script IN ('latin', 'devanagari', 'bengali')),
    category TEXT CHECK (category IN ('billing', 'technical', 'security', 'account', 'other')),
    team TEXT CHECK (team IN ('triage', 'security', 'billing', 'technical', 'account', 'general')),
    created_by INTEGER REFERENCES staff(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    -- Only the five writing forms: English in Latin letters, Hindi and Bangla in their own script or in Latin letters.
    CHECK ((language = 'en' AND script = 'latin') OR (language = 'hi' AND script IN ('devanagari', 'latin'))
        OR (language = 'bn' AND script IN ('bengali', 'latin')))
);
-- One title per writing form, so a reply picker never shows two entries with the same name.
CREATE UNIQUE INDEX saved_replies_title ON saved_replies(language, script, title COLLATE NOCASE);

-- Starter replies, so every install has the common answers in all five writing forms.
-- They never promise a refund or a time, and never ask for a password or OTP.
INSERT INTO saved_replies(title, body, language, script, category, created_at, updated_at)
SELECT starter.column1, starter.column2, starter.column3, starter.column4, starter.column5,
       strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')
FROM (VALUES

-- English -----------------------------------------------------------------
('Ask for missing details', 'Thank you for contacting us, and sorry for the trouble. To look into this properly, we need a few more details:
1. Your order or transaction number, if this is about an order or a payment
2. A screenshot of the problem or the error message
3. The date and roughly what time it happened
Once we have these, our team will check and reply here.', 'en', 'latin', NULL),

('Double charge or refund check', 'Sorry that you were charged twice. Please don''t pay again while we check this.
To help us check, please send:
1. The transaction ID or UTR number of both payments
2. The date of the payments
3. The email or phone number registered with your account
If you send a bank statement screenshot, please hide your full card number. Our billing team will check the payments and tell you the next steps here, including how a refund works if one is due.', 'en', 'latin', 'billing'),

('Password reset steps', 'Sorry you''re having trouble signing in. You can reset your password yourself:
1. Open the sign-in page in our official app or website.
2. Tap "Forgot password".
3. Enter your registered email or phone number, then use the link or code you receive to set a new password.
Our team will never ask for your password or OTP, so please don''t share them with anyone, including us. If the reset doesn''t work, reply here with your registered email or phone number and a screenshot of the error.', 'en', 'latin', 'account'),

('Secure a hacked account', 'We''re very sorry this happened. Please secure your account now:
1. Change your password in our official app or website, and choose one you don''t use anywhere else.
2. Sign out of all other devices from your account settings.
3. Never share your OTP or password with anyone. Our team will never ask for them.
Our security team is looking into this. If you can''t sign in, tell us here. Please also send your registered email or phone number and when you first noticed something wrong.', 'en', 'latin', 'security'),

('App keeps crashing', 'Sorry the app keeps closing on you. Please try these steps first:
1. Update the app to the latest version from the Play Store or App Store.
2. Restart your phone and open the app again.
If it still crashes, please tell us your phone model, its Android or iOS version, the app version, and what you were doing when it closed. A screenshot or screen recording also helps our technical team.', 'en', 'latin', 'technical'),

-- Hindi in Devanagari -----------------------------------------------------
('Ask for missing details', 'हमसे संपर्क करने के लिए धन्यवाद, और आपको हुई परेशानी के लिए माफ़ी चाहते हैं। इस मामले को ठीक से देखने के लिए हमें कुछ और जानकारी चाहिए:
1. ऑर्डर या ट्रांज़ैक्शन नंबर, अगर बात किसी ऑर्डर या पेमेंट की है
2. दिक्कत या एरर मैसेज का स्क्रीनशॉट
3. यह किस तारीख़ को और लगभग कितने बजे हुआ
यह जानकारी मिलने के बाद हमारी टीम जाँच करके यहीं जवाब देगी।', 'hi', 'devanagari', NULL),

('Double charge or refund check', 'आपके पैसे दो बार कट गए, इसके लिए माफ़ी चाहते हैं। जब तक हम इसकी जाँच कर रहे हैं, कृपया दोबारा पेमेंट न करें।
जाँच के लिए कृपया ये भेज दीजिए:
1. दोनों पेमेंट की ट्रांज़ैक्शन ID या UTR नंबर
2. पेमेंट की तारीख़
3. आपका रजिस्टर्ड ईमेल या फ़ोन नंबर
बैंक स्टेटमेंट का स्क्रीनशॉट भेजें तो कार्ड का पूरा नंबर छिपा दें। हमारी बिलिंग टीम पेमेंट की जाँच करके आगे की जानकारी यहीं देगी, और अगर रिफ़ंड बनता है तो उसका तरीक़ा भी बताएगी।', 'hi', 'devanagari', 'billing'),

('Password reset steps', 'साइन इन करने में हो रही दिक्कत के लिए माफ़ी चाहते हैं। आप ख़ुद पासवर्ड रीसेट कर सकते हैं:
1. हमारे ऑफ़िशियल ऐप या वेबसाइट पर साइन इन पेज खोलें।
2. "Forgot password" या "पासवर्ड भूल गए" पर टैप करें।
3. अपना रजिस्टर्ड ईमेल या फ़ोन नंबर डालें, फिर जो लिंक या कोड आए, उससे नया पासवर्ड बनाएँ।
हमारी टीम कभी आपका पासवर्ड या OTP नहीं माँगती, इसलिए इन्हें किसी को न बताएँ, हमें भी नहीं। अगर रीसेट न हो पाए, तो अपना रजिस्टर्ड ईमेल या फ़ोन नंबर और एरर का स्क्रीनशॉट यहाँ भेजें।', 'hi', 'devanagari', 'account'),

('Secure a hacked account', 'आपके साथ ऐसा हुआ, इसका हमें बहुत अफ़सोस है। कृपया अभी अपना अकाउंट सुरक्षित करें:
1. हमारे ऑफ़िशियल ऐप या वेबसाइट से पासवर्ड बदलें, और ऐसा पासवर्ड रखें जो आप कहीं और इस्तेमाल नहीं करते।
2. अकाउंट सेटिंग्स में जाकर बाक़ी सभी डिवाइस से साइन आउट करें।
3. अपना OTP या पासवर्ड किसी को न बताएँ। हमारी टीम कभी इन्हें नहीं माँगती।
हमारी सिक्योरिटी टीम इस मामले की जाँच कर रही है। अगर आप साइन इन नहीं कर पा रहे हैं, तो यहाँ बताएँ। साथ में अपना रजिस्टर्ड ईमेल या फ़ोन नंबर और यह भी बताएँ कि गड़बड़ी पहली बार कब दिखी।', 'hi', 'devanagari', 'security'),

('App keeps crashing', 'ऐप बार-बार बंद होने से हुई परेशानी के लिए माफ़ी चाहते हैं। कृपया पहले ये करके देखें:
1. Play Store या App Store से ऐप को लेटेस्ट वर्ज़न पर अपडेट करें।
2. फ़ोन रीस्टार्ट करें और ऐप फिर से खोलें।
अगर इसके बाद भी ऐप बंद हो जाए, तो यहाँ बताएँ कि आपके फ़ोन का मॉडल क्या है, उसमें Android या iOS का कौन-सा वर्ज़न है, ऐप का वर्ज़न क्या है, और ऐप बंद होते समय आप क्या कर रहे थे। स्क्रीनशॉट या स्क्रीन रिकॉर्डिंग हो तो वह भी भेज दें।', 'hi', 'devanagari', 'technical'),

-- Hinglish: Hindi in Latin letters ----------------------------------------
('Ask for missing details', 'Humse contact karne ke liye thank you, aur aapko hui pareshani ke liye hum maafi chahte hain. Is maamle ko theek se dekhne ke liye humein kuch aur details chahiye:
1. Order ya transaction number, agar baat kisi order ya payment ki hai
2. Problem ya error message ka screenshot
3. Ye kis date ko aur lagbhag kitne baje hua
Ye details milne ke baad hamari team check karke yahin reply karegi.', 'hi', 'latin', NULL),

('Double charge or refund check', 'Aapke paise do baar kat gaye, iske liye hum maafi chahte hain. Jab tak hum check kar rahe hain, please dobara payment na karein.
Check karne ke liye ye bhej dijiye:
1. Dono payments ki transaction ID ya UTR number
2. Payment ki date
3. Aapka registered email ya phone number
Bank statement ka screenshot bhejein to card ka poora number chhupa dein. Hamari billing team payment check karke aage ki jaankari yahin degi, aur agar refund banta hai to uska process bhi batayegi.', 'hi', 'latin', 'billing'),

('Password reset steps', 'Sign in karne mein ho rahi dikkat ke liye hum maafi chahte hain. Aap khud password reset kar sakte hain:
1. Hamare official app ya website par sign in page kholiye.
2. "Forgot password" par tap kijiye.
3. Apna registered email ya phone number daaliye, phir jo link ya code aaye usse naya password banaiye.
Hamari team kabhi aapka password ya OTP nahi maangti, isliye inhe kisi ko na batayein, humein bhi nahi. Agar reset na ho paye, to apna registered email ya phone number aur error ka screenshot yahan bhejiye.', 'hi', 'latin', 'account'),

('Secure a hacked account', 'Aapke saath aisa hua, iska humein bahut afsos hai. Please abhi apna account secure kijiye:
1. Hamare official app ya website se password badliye, aur aisa password rakhiye jo aap kahin aur use nahi karte.
2. Account settings mein jaakar baaki sabhi devices se sign out kijiye.
3. Apna OTP ya password kisi ko na batayein. Hamari team kabhi ye nahi maangti.
Hamari security team is maamle ki jaanch kar rahi hai. Agar aap sign in nahi kar pa rahe hain, to yahan bataiye. Saath mein apna registered email ya phone number aur ye bhi bataiye ki gadbad pehli baar kab dikhi.', 'hi', 'latin', 'security'),

('App keeps crashing', 'App baar baar band ho raha hai, iske liye hum maafi chahte hain. Please pehle ye karke dekhiye:
1. Play Store ya App Store se app ko latest version par update kijiye.
2. Phone restart kijiye aur app phir se kholiye.
Agar iske baad bhi app band ho jaye, to yahan bataiye ki aapke phone ka model kya hai, usmein Android ya iOS ka kaun sa version hai, app ka version kya hai, aur app band hote waqt aap kya kar rahe the. Screenshot ya screen recording ho to woh bhi bhej dijiye.', 'hi', 'latin', 'technical'),

-- Bangla in Bengali script ------------------------------------------------
('Ask for missing details', 'আমাদের সঙ্গে যোগাযোগ করার জন্য ধন্যবাদ, আর আপনার অসুবিধার জন্য আমরা দুঃখিত। বিষয়টা ঠিকভাবে দেখার জন্য আমাদের আরও কিছু তথ্য দরকার:
১. অর্ডার বা ট্রানজ্যাকশন নম্বর, যদি বিষয়টা কোনো অর্ডার বা পেমেন্ট নিয়ে হয়
২. সমস্যা বা এরর মেসেজের একটা স্ক্রিনশট
৩. কোন তারিখে আর মোটামুটি কখন এটা হয়েছে
এগুলো পেলে আমাদের টিম বিষয়টা দেখে এখানেই উত্তর দেবে।', 'bn', 'bengali', NULL),

('Double charge or refund check', 'আপনার টাকা দুবার কেটে গেছে, এর জন্য আমরা দুঃখিত। আমরা বিষয়টা দেখে না নেওয়া পর্যন্ত দয়া করে আবার পেমেন্ট করবেন না।
দেখার জন্য এগুলো পাঠিয়ে দিন:
১. দুটো পেমেন্টেরই ট্রানজ্যাকশন আইডি বা UTR নম্বর
২. পেমেন্টের তারিখ
৩. আপনার রেজিস্টার করা ইমেল বা ফোন নম্বর
ব্যাংক স্টেটমেন্টের স্ক্রিনশট পাঠালে কার্ডের পুরো নম্বরটা ঢেকে দেবেন। আমাদের বিলিং টিম পেমেন্টগুলো দেখে পরের ধাপ এখানেই জানাবে, আর রিফান্ড পাওনা হলে সেটা কীভাবে পাবেন তাও জানাবে।', 'bn', 'bengali', 'billing'),

('Password reset steps', 'সাইন ইন করতে সমস্যা হচ্ছে, এর জন্য আমরা দুঃখিত। আপনি নিজেই পাসওয়ার্ড রিসেট করতে পারেন:
১. আমাদের অফিশিয়াল অ্যাপ বা ওয়েবসাইটে সাইন ইন পেজ খুলুন।
২. "Forgot password" অপশনে ট্যাপ করুন।
৩. রেজিস্টার করা ইমেল বা ফোন নম্বর দিন, তারপর যে লিংক বা কোড আসবে সেটা দিয়ে নতুন পাসওয়ার্ড সেট করুন।
আমাদের টিম কখনো আপনার পাসওয়ার্ড বা OTP চায় না, তাই এগুলো কাউকে বলবেন না, আমাদেরও না। রিসেট না হলে রেজিস্টার করা ইমেল বা ফোন নম্বর আর এররের স্ক্রিনশট এখানে পাঠান।', 'bn', 'bengali', 'account'),

('Secure a hacked account', 'আপনার সঙ্গে এমন হয়েছে জেনে আমরা খুবই দুঃখিত। দয়া করে এখনই আপনার অ্যাকাউন্ট সুরক্ষিত করুন:
১. আমাদের অফিশিয়াল অ্যাপ বা ওয়েবসাইট থেকে পাসওয়ার্ড বদলান, আর এমন পাসওয়ার্ড দিন যা অন্য কোথাও ব্যবহার করেন না।
২. অ্যাকাউন্ট সেটিংসে গিয়ে বাকি সব ডিভাইস থেকে সাইন আউট করুন।
৩. আপনার OTP বা পাসওয়ার্ড কাউকে বলবেন না। আমাদের টিম কখনো এগুলো চায় না।
আমাদের সিকিউরিটি টিম বিষয়টা খতিয়ে দেখছে। সাইন ইন করতে না পারলে এখানে জানান। সঙ্গে রেজিস্টার করা ইমেল বা ফোন নম্বর আর প্রথম কখন গোলমাল চোখে পড়ল সেটাও জানান।', 'bn', 'bengali', 'security'),

('App keeps crashing', 'অ্যাপ বারবার বন্ধ হয়ে যাচ্ছে, এর জন্য আমরা দুঃখিত। দয়া করে আগে এগুলো করে দেখুন:
১. Play Store বা App Store থেকে অ্যাপটা লেটেস্ট ভার্সনে আপডেট করুন।
২. ফোন রিস্টার্ট করে অ্যাপটা আবার খুলুন।
তারপরেও অ্যাপ বন্ধ হয়ে গেলে এখানে জানান আপনার ফোনের মডেল কী, Android বা iOS-এর কোন ভার্সন চলছে, অ্যাপের ভার্সন কত, আর অ্যাপ বন্ধ হওয়ার সময় আপনি কী করছিলেন। স্ক্রিনশট বা স্ক্রিন রেকর্ডিং থাকলে সেটাও পাঠান।', 'bn', 'bengali', 'technical'),

-- Banglish: Bangla in Latin letters ---------------------------------------
('Ask for missing details', 'Amader sathe jogajog korar jonno dhonnobad, ar apnar oshubidhar jonno amra dukkhito. Bishoyta thik vabe dekhar jonno amader aro kichu details dorkar:
1. Order ba transaction number, jodi bishoyta kono order ba payment niye hoy
2. Problem ba error message er ekta screenshot
3. Kon date e ar motamuti kokhon eta hoyeche
Egulo pele amader team bishoyta dekhe ekhanei uttor debe.', 'bn', 'latin', NULL),

('Double charge or refund check', 'Apnar taka dubar kete geche, er jonno amra dukkhito. Amra bishoyta dekhe na neya porjonto doya kore abar payment korben na.
Dekhar jonno egulo pathiye din:
1. Duto payment er transaction ID ba UTR number
2. Payment er date
3. Apnar registered email ba phone number
Bank statement er screenshot pathale card er puro number ta dheke diben. Amader billing team payment gulo dekhe porer step ekhanei janabe, ar refund pawna hole seta kivabe paben tao janabe.', 'bn', 'latin', 'billing'),

('Password reset steps', 'Sign in korte somossa hocche, er jonno amra dukkhito. Apni nijei password reset korte paren:
1. Amader official app ba website e sign in page khulun.
2. "Forgot password" option e tap korun.
3. Registered email ba phone number din, tarpor je link ba code ashbe seta diye notun password set korun.
Amader team kokhono apnar password ba OTP chay na, tai egulo kauke bolben na, amader o na. Reset na hole registered email ba phone number ar error er screenshot ekhane pathan.', 'bn', 'latin', 'account'),

('Secure a hacked account', 'Apnar sathe emon hoyeche jene amra khub dukkhito. Doya kore ekhoni apnar account secure korun:
1. Amader official app ba website theke password change korun, ar emon password din ja onno kothao use koren na.
2. Account settings e giye baki shob device theke sign out korun.
3. Apnar OTP ba password kauke bolben na. Amader team kokhono egulo chay na.
Amader security team bishoyta khotiye dekhche. Sign in korte na parle ekhane janan. Sathe registered email ba phone number ar prothom kokhon gondogol chokhe porlo seta o janan.', 'bn', 'latin', 'security'),

('App keeps crashing', 'App barbar bondho hoye jacche, er jonno amra dukkhito. Doya kore age egulo kore dekhun:
1. Play Store ba App Store theke app ta latest version e update korun.
2. Phone restart kore app ta abar khulun.
Tarporeo app bondho hoye gele ekhane janan apnar phone er model ki, Android ba iOS er kon version cholche, app er version koto, ar app bondho howar shomoy apni ki korchilen. Screenshot ba screen recording thakle seta o pathan.', 'bn', 'latin', 'technical')

) AS starter;
