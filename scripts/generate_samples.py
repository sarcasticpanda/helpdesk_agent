"""Regenerate the 600 labelled sample tickets and the training-only extra rows using the standard library."""

import json
import unicodedata
from pathlib import Path


FORMS = ("en", "hi", "hi", "bn", "bn")
OUTPUT_PATH = Path(__file__).resolve().parents[1] / "data" / "tickets.jsonl"
EXTRA_PATH = OUTPUT_PATH.with_name("training_extra.jsonl")

# Each issue family contains one subject and opening message per writing form.
ISSUES = {
    "billing": """
double-charge
One order, two charges | My statement shows the same card debit twice but I only placed one order.
एक ही खरीद की दो कटौतियाँ | मैंने सामान एक बार लिया था पर कार्ड से वही रकम दो बार कटी दिख रही है।
Paise do baar kat gaye | Maine ek hi order kiya tha lekin card pe same amount do bar debit hua hai.
এক অর্ডারে দুবার টাকা কাটা | একবারই অর্ডার দিয়েছি অথচ কার্ডের হিসাবে একই টাকা দুবার কেটেছে।
Ek order duibar charge | Ami ekbar order disi, kintu card theke eki taka duibar keteche.

refund
Refund still pending | The return was accepted and the money has yet to reach my original payment method.
वापसी की रकम बाकी | सामान लौटाना मंजूर हो चुका है लेकिन पैसा अभी पुराने भुगतान वाले खाते में नहीं आया।
Refund abhi tak nahi aaya | Return approve tha par jis account se diya usmein paisa wapas nhi dikha.
ফেরতের টাকা এখনো আসেনি | পণ্য ফেরত নেওয়া হয়েছে কিন্তু যে মাধ্যম দিয়ে দাম দিয়েছিলাম সেখানে টাকা আসেনি।
Feroter taka paini | Return accept korse, je account diye payment korsilam oikhane ekhono taka ashlo na.

tax-invoice
Correct tax details on invoice | The invoice has our old tax number even though I updated the billing profile.
बीजक में कर संख्या सही करें | भुगतान का प्रोफ़ाइल बदलने के बाद भी बीजक में पुरानी कर संख्या छपी है।
Invoice mein tax number galat | Billing details update kar di thi phir bhi invoice pe purana tax number hai.
চালানে কর নম্বর ভুল | Billing Profile-এ ঠিকানা ও তথ্য বদলেছি, তবু রসিদে আগের কর নম্বর পড়ে আছে।
Chalane bhul tax number | Billing er tottho bodlaisi, kintu invoice e purono tax number tai dekhay.

payment-declined
Payment keeps getting declined | The checkout says the payment was refused when I try to settle the invoice.
भुगतान अस्वीकार हो रहा है | बिल चुकाने की कोशिश पर हर बार भुगतान नामंजूर दिखता है।
Bill pay nahi ho raha | Jab bhi bill ka payment karta hun toh checkout pe declined likha aata hai.
বিল মেটাতে পারছি না | যখনই বিলের টাকা দিতে যাচ্ছি তখনই দেখাচ্ছে লেনদেন অনুমোদিত হয়নি।
Bill dite partesi na | Bill metate gelei bole payment reject hoise, taka dite parlam na.

renewal
Please check this renewal amount | The subscription renewed at a different price from the one on my renewal notice.
सदस्यता की नई कीमत | नवीनीकरण की सूचना में कम रकम थी लेकिन भुगतान कुछ और लिया गया।
Renewal ki rakam check karo | Jo subscription renew hone ka message tha usse zyada paisa liya hai.
নবায়নের খরচ মিলছে না | সাবস্ক্রিপশন নবায়নের বার্তায় এক দাম ছিল, কেটে নেওয়া হয়েছে অন্য দাম।
Renew er dam onno keno | Nobayon er message e ek dam chilo, amar theke onno dam nilo.

receipt
Copy of a missing receipt | I cannot find the receipt for a completed transfer and need a copy for our records.
रसीद की प्रति चाहिए | जमा की हुई रकम की PDF रसीद नहीं मिल रही। दफ्तर के हिसाब के लिए उसकी प्रति भेजिए।
Payment ki rasid chahiye | Transfer ho gaya tha par rasid nahi mil rahi, hisab ke liye copy bhej do.
রসিদের অনুলিপি চাই | টাকা পাঠিয়েছি কিন্তু রসিদ খুঁজে পাচ্ছি না। হিসাবের খাতায় জমা দিতে হবে।
Roshid er copy lagbe | Taka pathaisi kintu roshid khuje pachchi na, hisab e joma dibo.

credit
Credit did not apply | My account shows a credit balance and the checkout still asks for the full amount.
जमा राशि इस्तेमाल नहीं हुई | खाते में पहले से कुछ रकम बची है फिर भी पूरा भुगतान माँगा जा रहा है।
Balance adjust nahi hua | Account mein pehle ka credit pada hai, checkout pe phir bhi full payment mang raha hai.
জমা টাকা সমন্বয় হয়নি | অ্যাকাউন্টে কিছু টাকা জমা আছে, নতুন বিলে তাও পুরো দাম চাচ্ছে।
Joma taka adjust hoy nai | Amar account e credit ache, notun bill e tarporo pura dam chay.

currency
Invoice shows the wrong currency | I chose to pay in rupees and the amount due is still displayed in dollars.
बिल की मुद्रा गलत है | रुपये में भुगतान चुना था लेकिन देय रकम अब भी USD में दिख रही है।
Bill par wrong currency | Rupees select kiye the par payment waley bill pe dollars aa rahe hain.
বিলে ভুল মুদ্রা | টাকায় দিতে চেয়েছিলাম কিন্তু বিলে পরিমাণটা USD হিসেবে দেখাচ্ছে।
Bill e bhul currency | Taka diye pay korte chai, kintu bill e amount ta dollar e dekhay.
""",
    "technical": """
blank-page
Dashboard opens to a blank screen | After signing in I can see the header but the rest of the page stays empty.
डैशबोर्ड खाली खुलता है | अंदर जाने पर ऊपर की पट्टी आती है लेकिन नीचे कुछ भी नहीं दिखता।
Dashboard blank aa raha hai | Login ke baad upar ka header dikhta hai, baaki page khaali hai.
ড্যাশবোর্ডের পাতা ফাঁকা | ঢোকার পর শুধু উপরের অংশটা দেখি, নিচে কিছুই আসে না।
Dashboard faka dekhay | Login korle uporer ongsho ashe kintu niche kichu load hoy na.

upload
Upload stalls halfway | Every attempt to attach the file stops at about halfway and never completes.
फ़ाइल भेजना बीच में रुकता है | PDF दस्तावेज़ जोड़ते समय प्रगति बीच में रुक जाती है और आगे नहीं बढ़ती।
File upload atak gaya | Document attach karte hi aadhe pe rukta hai, phir aage nahi badhta.
ফাইল আপলোড মাঝপথে থেমে যায় | নথি যোগ করতে গেলেই অর্ধেক পর্যন্ত গিয়ে আটকে থাকে।
File upload atke ache | Document ta attach korle ordhek giye ar agay na.

search
Recent entries missing from search | I can open the new entries directly but searching for their exact titles finds nothing.
खोज में नई प्रविष्टियाँ गायब | नए रिकॉर्ड सीधे खुलते हैं पर उनका पूरा नाम खोजने पर भी नहीं मिलता।
Search se naye records gayab | Link kholun toh entries hain lekin exact naam search karne par bhi result zero.
খুঁজলে নতুন রেকর্ড আসছে না | সরাসরি খুলতে পারি, কিন্তু পুরো নাম দিয়ে খুঁজলেও কোনো ফল নেই।
Khuje notun record pachchhi na | Link diye khule jay, nam pura likhe search korleo fol ashe na.

export
Report export has missing rows | The report lists all items online but the downloaded spreadsheet skips several entries.
रिपोर्ट की फ़ाइल में कम पंक्तियाँ | रिपोर्ट में सभी नाम हैं लेकिन डाउनलोड की हुई फ़ाइल से कई पंक्तियाँ गायब हैं।
Export mein rows missing hain | Online report poori hai lekin download wali spreadsheet me kuch entries nahi hain.
রিপোর্টের ফাইলে কয়েকটি সারি নেই | অনলাইনে সব তালিকা আছে, নামিয়ে নেওয়া ফাইলে কয়েকটা সারি বাদ পড়ছে।
Export korle koyek row nai | Online report e shob ache, download deya sheet e koyekta entry bad pore.

crash
App closes when opening settings | Tapping settings makes the application close before the screen appears.
सेटिंग खोलते ही ऐप बंद | सेटिंग छूते ही स्क्रीन दिखने से पहले पूरा ऐप बंद हो जाता है।
Settings kholte app band | Settings pe tap karu toh screen aane se pehle app crash ho jata hai.
সেটিংস খুলতেই অ্যাপ বন্ধ | সেটিংসে চাপ দিলে পাতাটা দেখানোর আগেই অ্যাপটা বন্ধ হয়ে যাচ্ছে।
Settings khulte app bondho | Settings e chap dile screen ashar agei app ta bondho hoye jay.

notifications
App notifications repeat | A single update produces several identical alerts even after I clear them.
एक ही सूचना बार बार | एक बदलाव पर कई एक जैसी सूचनाएँ आती हैं और हटाने के बाद भी लौटती हैं।
Ek alert bar bar aata | Ek update ke 3-4 notification aa jate hain, hataun toh phir dikhte hain.
একই নোটিফিকেশন বারবার | একটা বদলের জন্য একই push notification কয়েকবার আসে, সরালেও আবার দেখায়।
Eki alert bar bar ashe | Ekta update er jonno koyekbar same notification pai, clear korleo abar ashe.

encoding
Accented text changes after save | Names look right while editing but display as question marks after the record is saved.
सहेजने पर अक्षर बिगड़ते हैं | लिखते समय नाम सही हैं, सहेजने के बाद उनकी जगह सवाल के निशान आते हैं।
Save ke baad naam bigadte hain | Edit karte waqt sahi naam hai, save hone pe question marks dikhte hain.
সেভের পর অক্ষর বদলে যায় | লেখার সময় নাম ঠিক থাকে, সেভ দিলে অক্ষরের জায়গায় প্রশ্নচিহ্ন দেখা যায়।
Save dile okkhor bodlay | Lekhar shomoy nam thik thake, save korle question mark dekhi.

sync
Updated records fail to sync | A record I updated on the phone still shows the old value on the desktop.
नए बदलाव दूसरे उपकरण पर नहीं आए | फ़ोन पर बदली जानकारी कंप्यूटर में अब भी पुराने रूप में दिख रही है।
Phone ka update desktop pe nahi | Mobile pe record badla tha, computer pe abhi bhi purani value hai.
ফোনের পরিবর্তন কম্পিউটারে নেই | ফোন থেকে যে রেকর্ডটা বদলেছি, কম্পিউটারে এখনো আগের তথ্য দেখছি।
Phone er update computer e nai | Phone theke record ta bodlalam, desktop e ekhono ager value.
""",
    "security": """
signin-location
Review a sign-in location | The account history shows a sign-in from a location I cannot place.
साइन इन की जगह जाँचें | खाते के इतिहास में एक ऐसी जगह से प्रवेश दिख रहा है जिसे पहचान नहीं पा रहा हूँ।
Login location pehchan nahi aayi | Account history mein ek shehar se login hai jo mujhe samajh nahi aa raha.
অচেনা জায়গা থেকে লগইন | আমার হিসাবের ইতিহাসে এমন শহর দেখাচ্ছে যেটা চিনতে পারছি না।
Ochena jayga theke login | Account history te emon ekta jayga dekhacche jeta ami chini na.

suspicious-message
Please review this sign-in message | I received a message asking for my login details and want to check whether it came from you.
संदिग्ध संदेश की जाँच | एक SMS में साइन इन की जानकारी माँगी गई है। क्या वह आपकी ओर से आया था?
Login details mangne wala msg | Koi message aaya hai login ki details maang raha, kya ye aapki taraf se tha?
সন্দেহজনক বার্তাটি দেখুন | একটি বার্তা আমার লগইনের তথ্য চাইছে। সেটি কি আপনাদের দিক থেকে এসেছে?
Login tottho chaiche | Ekta message amar login er details chay, eta ki apnader theke asche?

endpoint-alert
Help with a device protection alert | The security agent flagged one device and I need help interpreting the detection.
उपकरण की सुरक्षा चेतावनी | सुरक्षा सॉफ़्टवेयर ने एक कंप्यूटर पर चेतावनी दिखाई है। उसका मतलब समझना है।
Device pe security alert | Security software ne ek computer pe warning di hai, iska matlab bata sakte ho?
যন্ত্রে নিরাপত্তা সতর্কতা | সুরক্ষার সফটওয়্যার একটি কম্পিউটার নিয়ে সতর্ক করেছে। এর মানে বুঝতে সাহায্য করুন।
Device e nirapottar warning | Security software ekta computer niye alert dise, mane ta bujhte chacchi.

unexpected-session
Unknown sessions in account history | Some sessions have unfamiliar device names. Can you help identify who started them?
खाते में अनजाने सत्र | कुछ सत्रों के उपकरण के नाम पहचान में नहीं आ रहे। इन्हें किसने शुरू किया था?
Anjaan device par session | Account mem kuch sessions hain unfamiliar device names se. Pata kar sakte ho kisne khola?
অচেনা যন্ত্রের সেশন | কয়েকটি সেশনে অচেনা যন্ত্রের নাম। কে এগুলি শুরু করেছিল তা জানতে চাই।
Ochena device er session | Koyekta session e ochena device nam. Ke shuru korse check kora jabe?

file-access
Security alert about shared files | I got an alert about activity in a shared folder and need the access events reviewed.
साझा फ़ाइलों की सुरक्षा सूचना | साझे फ़ोल्डर में हुई गतिविधि की चेतावनी मिली। कृपया प्रवेश का लेखा देखें।
Shared files ka alert aaya | Shared folder me kuch activity ki warning mili, access ki history check karna hai.
শেয়ার করা ফাইলে অস্বাভাবিক কাজ | শেয়ার করা ফোল্ডারে কাজের জন্য সতর্কতা এসেছে, কারা ঢুকেছে একটু দেখবেন?
Share kora file niye alert | Shared folder e kichu hoise bole alert paisi, ke access korse dekhen.

token-review
Check a newly issued security token | An access token label in the audit history looks unfamiliar, and I want to confirm its source.
नए सुरक्षा टोकन की जाँच | Audit Log में नया टोकन दिख रहा है। जानना है उसे कहाँ से जारी किया गया।
Security token kisne banaya | Audit history mein naya access token dikh raha hai, source verify karna hai.
নতুন নিরাপত্তা টোকেনের উৎস | Audit Log-এ অচেনা টোকেনের নাম দেখেছি। কোথা থেকে জারি হয়েছে জানতে চাই।
Notun token kotha theke | Audit history te unfamiliar token ache, eta kotha theke issue hoise janate parben?

email-change-alert
Security notice about contact changes | An alert says a contact change was attempted. Please confirm the account activity.
संपर्क बदलने की सुरक्षा सूचना | चेतावनी में संपर्क बदलने की कोशिश लिखी है। खाते की गतिविधि की पुष्टि करें।
Contact change ka security notice | Contact badalne ki koshish ka alert hai, activity verify karke bata dena.
যোগাযোগ বদলের নিরাপত্তা বার্তা | যোগাযোগের তথ্য বদলানোর চেষ্টা হয়েছে বলে খবর এসেছে। ঘটনাটি যাচাই করুন।
Contact bodlanor security notice | Jogajoger details bodlanor cheshta hoise bole message paisi, ektu dekhen.

security-warning
Please explain a security warning | My workstation raised a security warning. I need someone to review the event as soon as they can.
सुरक्षा चेतावनी का मतलब बताएँ | मेरे कंप्यूटर ने सुरक्षा की चेतावनी दी है। कोई इस घटना की जाँच कर सकता है?
Security warning samjha do | Work computer pe security warning aayi hai, koi event ko dekh sakta hai kya?
নিরাপত্তা সতর্কতার ব্যাখ্যা | আমার কম্পিউটার নিরাপত্তা সতর্কতা দেখিয়েছে। কেউ ঘটনাটি দেখে বলবেন?
Security warning bujhlam na | Amar computer e warning dise, keu event ta dekhe bolben?
""",
    "account": """
password-reset
Password reset request | I forgot my password and need help completing the reset.
पासवर्ड रीसेट की मदद | पासवर्ड याद नहीं आ रहा है और उसे दोबारा बनाने में मदद चाहिए।
Password bhool gaya | Purana password yaad nahi, reset kaise karu zara bata do.
পাসওয়ার্ড বদলাতে সাহায্য | পাসওয়ার্ডটা ভুলে গেছি। নতুন করে সেট করতে সাহায্য করবেন?
Password bhule gesi | Purono password mone nai, reset korte shahajjo lagbe.

invite
Invitation has expired | The invitation to join my team is no longer valid. Could someone reissue it?
निमंत्रण की अवधि खत्म | मेरी टीम में जुड़ने वाली कड़ी की अवधि निकल गई। क्या उसे दोबारा भेज सकते हैं?
Team invite expire ho gaya | Team join karne wala link expire hua, ek naya invitation bhej doge?
আমন্ত্রণের মেয়াদ শেষ | দলে যোগ দেওয়ার আমন্ত্রণটির মেয়াদ পেরিয়ে গেছে। আবার পাঠানো যাবে?
Team invite er meyad shesh | Dole dhukar link ta expire korse, arekta pathaben?

profile-email
Update my profile email | I changed jobs and need to replace the old email address associated with my profile.
प्रोफ़ाइल में ईमेल बदलना है | नौकरी बदली है, इसलिए प्रोफ़ाइल में दफ्तर का पुराना ईमेल हटाकर नया जोड़ना है।
Mera profile email badalna hai | Job change ho gayi, profile se purana office mail hata ke naya jodna hai.
প্রোফাইলের ইমেইল বদলাতে চাই | কাজের জায়গা বদলেছে, প্রোফাইল থেকে আগের অফিসের ইমেইল ঠিকানাটি সরাতে হবে।
Profile er email bodlabo | Chakri bodlaisi, profile theke ager office mail ta shorate hobe.

role
Change team access for a colleague | One colleague needs the editor role in our workspace. Who can make the change?
सहकर्मी की भूमिका बदलें | हमारे कार्यक्षेत्र में एक सहकर्मी को संपादन की अनुमति चाहिए। यह बदलाव कौन करेगा?
Colleague ko editor access chahiye | Workspace mein ek colleague ka role editor karna hai, kisse bolun?
সহকর্মীর অনুমতি বদলানো | আমাদের কাজের জায়গায় একজন সহকর্মীর সম্পাদনার অনুমতি দরকার। কে করে দিতে পারবেন?
Colleague er role bodlano | Amader workspace e ekjon edit korte parbe emon permission chai, ke dibe?

locked
Locked out after repeated attempts | I mistyped the password several times and the system has locked my sign-in.
गलत प्रयासों के बाद खाता बंद | कई बार पासवर्ड गलत डालने पर सिस्टम ने मेरा प्रवेश रोक दिया है।
Galat password se lock hua | Kuch bar password typo ho gaya tha, ab login lock karke rakha hai.
ভুল চেষ্টায় অ্যাকাউন্ট আটকে গেছে | কয়েকবার ভুল পাসওয়ার্ড দেওয়ায় সিস্টেম আর আমাকে ঢুকতে দিচ্ছে না।
Bhul cheshtay account lock | Koyekbar password bhul disi, ekhon account e dhukte dicche na.

two-factor-recovery
Moved to a new phone | I replaced my phone and need to set up the sign-in verification app again.
नए फ़ोन में सत्यापन लगाना है | फ़ोन बदलने के बाद प्रवेश के लिए सत्यापन वाला ऐप दोबारा लगाना है।
Naye phone pe verification | Phone change kiya hai aur sign in ka verification app phir se set karna hai.
নতুন ফোনে যাচাই চালু চাই | ফোন পালটেছি, এখন সাইন ইন করার Authenticator অ্যাপটি আবার সেট করতে হবে।
Notun phone e verification | Phone bodlaisi, sign in er verification app ta abar set kora lagbe.

ownership
Transfer workspace ownership | Our team lead is leaving and we need another person listed as workspace owner.
कार्यक्षेत्र का मालिक बदलना है | दल का प्रमुख जा रहा है। किसी दूसरे व्यक्ति को कार्यक्षेत्र का मालिक बनाना है।
Workspace ka owner badalna hai | Team lead ja rahe hain, kisi aur ko workspace owner banana hai.
কাজের জায়গার মালিকানা বদল | দলের প্রধান চলে যাচ্ছেন। অন্য কাউকে ওয়ার্কস্পেসের মালিক করতে হবে।
Workspace er owner change | Team lead chole jaben, arekjon ke workspace er owner banate hobe.

username
Fix the name attached to my account | My account uses an old surname and I need it updated across our workspace.
खाते में नाम ठीक करें | मेरे खाते में पुराना उपनाम है। उसे पूरे कार्यक्षेत्र में बदलना है।
Account pe purana naam hai | Profile purane surname se hai, meri team mein bhi naya naam dikhna chahiye.
অ্যাকাউন্টের নাম ঠিক করা | আমার হিসাবে পুরোনো পদবি আছে। কাজের সব জায়গায় সেটি বদলানো দরকার।
Account e ager nam ache | Amar profile e ager podobi roye geche, workspace e shob jaygay bodlate hobe.
""",
    "other": """
training
Is there an onboarding session? | Our team is looking for a short orientation and wants to know the available times.
परिचय सत्र का समय | हमारी टीम को एक छोटा परिचय सत्र चाहिए। किस समय मिल सकता है?
Intro session kab milega | Nayi team ko chhota sa walkthrough chahiye. Available time bata do.
পরিচিতি সেশনের সময় | আমাদের দল ছোট একটা পরিচিতি সেশন করতে চায়। কোন সময়গুলো ফাঁকা আছে?
Intro session kobe pabo | Amader team choto ekta porichiti session chay, kon shomoy faka ache?

sales-contact
Contact for purchasing questions | I need the right person to speak to about evaluating this service for a new department.
खरीद की बात किससे करें | नया विभाग इस सेवा का मूल्यांकन कर रहा है। इस बारे में किस व्यक्ति से बात करें?
Purchase ki baat kisse karein | Naya department service evaluate kar raha hai, sahi contact kaun hoga?
কেনাকাটার বিষয়ে কার সঙ্গে কথা বলব | নতুন একটি বিভাগ সেবাটি যাচাই করছে। কার সঙ্গে যোগাযোগ করতে হবে জানাবেন?
Kenar bepare kar sathe kotha | Notun department service ta dekhche, thik contact ke janaben?

accessibility
Request for a large-print guide | A teammate needs a large-print copy of the getting-started guide for a workshop.
बड़े अक्षरों वाली पुस्तिका चाहिए | कार्यशाला के लिए एक साथी को शुरुआती PDF पुस्तिका बड़े अक्षरों में चाहिए।
Bade akshar wali guide chahiye | Workshop ke liye ek teammate ko shuru karne wali guide bade print mein chahiye.
বড় হরফে নির্দেশিকা চাই | কর্মশালার জন্য একজন সহকর্মীর শুরুর নির্দেশিকা বড় হরফে দরকার।
Boro horof e guide lagbe | Workshop er jonno ek sohokormir shurur guide boro print e dorkar.

hours
Confirm support hours | Could you share the hours for live support and whether they change on public holidays?
सहायता का समय बताइए | सीधे सहायता लेने का समय क्या है? क्या छुट्टी के दिन समय बदलता है?
Support timings kya hain | Live support ka time bata dena, public holidays par bhi yehi rahega kya?
সহায়তার সময়সূচি | সরাসরি সহায়তা কখন পাওয়া যায়? সরকারি ছুটির দিনে সময় বদলায় কি?
Support er shomoy koto | Live support kokhon khola thake, sorkari chhutir din time bodlay naki?

feedback
Suggestion for a future release | It would help if users could pin their favorite links in one place. Where should I send the details?
अगले संस्करण के लिए सुझाव | पसंद की कड़ियाँ एक जगह रख सकें तो सुविधा होगी। पूरा सुझाव कहाँ भेजूँ?
Future release ke liye suggestion | Favorite links ko ek jagah pin kar saken toh achha hoga, details kahan bheju?
পরের সংস্করণের জন্য পরামর্শ | পছন্দের লিঙ্কগুলো এক জায়গায় রাখার উপায় হলে ভালো হয়। বিস্তারিত কোথায় পাঠাব?
Porer version er jonno poramorsho | Pochonder link ek jaygay pin korte parle bhalo hoto, details kothay pathabo?

terms
Where can I find the service terms? | Our project coordinator needs an accessible copy of the terms before they can finish our paperwork.
सेवा की शर्तों की प्रति | परियोजना के कागज़ पूरे करने के लिए हमारे समन्वयक को पढ़ने योग्य प्रति चाहिए।
Service ki conditions kahan milengi | Coordinator ko paperwork khatam karne ke liye service terms ki readable copy chahiye.
সেবার শর্তাবলি কোথায় পাব | আমাদের সমন্বয়কারী কাগজপত্র শেষ করার আগে শর্তাবলির পড়া যায় এমন কপি চান।
Service er terms kothay pabo | Coordinator er kagoj shesh korte shartogulor pora jay emon copy lagbe.

appointment
Need to move a scheduled call | We already have a support call booked and need to find a different time.
तय कॉल का समय बदलना है | सहायता के लिए बातचीत तय है। हमें दूसरा समय चुनना पड़ेगा।
Support call ka time change | Call book thi par ab koi aur slot chahiye, reschedule ho jayega?
নির্ধারিত কলের সময় বদলাতে চাই | সহায়তার জন্য একটি কল ঠিক করা আছে। অন্য সময় নিতে হবে।
Call er time bodlate hobe | Support er sathe kotha bolar shomoy book kora, onno ekta slot lagbe.

documentation
Request for a written walkthrough | I can see a video tutorial and would like the steps written out for a colleague.
लिखे हुए निर्देश चाहिए | वीडियो मिल गया है। एक साथी के लिए वही कदम लिखित रूप में चाहिए।
Tutorial ke steps likh kar bhej do | Video mil gaya, par colleague ko wahi steps text mein chahiye.
লেখা নির্দেশিকা দরকার | ভিডিওটা পেয়েছি। সহকর্মীর জন্য একই ধাপগুলোর লিখিত রূপ চাই।
Lekha guide dorkar | Video ta paisi, sohokormir jonno eki step lekha thakle bhalo hoy.
""",
}

# Training-only issue families. They widen the vocabulary the classifier learns from without
# changing the 600 evaluation samples above. They never appear in validation or test.
EXTRA_ISSUES = {
    "billing": """
plan-downgrade
Charged for the old plan after downgrading | I moved to the basic plan last month but this month's bill is still for the premium plan.
प्लान घटाने के बाद भी पुराना शुल्क | पिछले महीने बेसिक प्लान लिया था, फिर भी इस महीने प्रीमियम प्लान का बिल आया है।
Downgrade ke baad bhi purana charge | Last month basic plan pe shift kiya tha, phir bhi is mahine premium ka bill aaya hai.
প্ল্যান কমানোর পরও পুরোনো চার্জ | গত মাসে বেসিক প্ল্যানে গিয়েছি, তবু এ মাসে প্রিমিয়ামের বিল এসেছে।
Plan komanor poro purono charge | Goto mashe basic plan e gechi, tobu ei mashe premium er bill ashche.

upi-pending
UPI payment deducted but order unpaid | The money left my bank through UPI, but the order still says payment pending.
UPI से पैसा कटा पर ऑर्डर अधूरा | बैंक से UPI द्वारा पैसा कट गया, लेकिन ऑर्डर में अब भी भुगतान बाकी लिखा है।
UPI se paisa kat gaya par order pending | Bank se UPI se paise chale gaye lekin order pe abhi bhi payment pending dikh raha hai.
UPI-তে টাকা কেটেছে কিন্তু অর্ডার অপরিশোধিত | ব্যাংক থেকে UPI দিয়ে টাকা চলে গেছে, অথচ অর্ডারে এখনও পেমেন্ট বাকি দেখাচ্ছে।
UPI te taka katlo kintu order pending | Bank theke UPI diye taka chole geche, tao order e ekhono payment baki dekhacche.

discount
Coupon discount not applied | I entered a valid coupon at checkout but was charged the full price.
कूपन की छूट नहीं मिली | चेकआउट पर सही कूपन डाला था, फिर भी पूरी कीमत ली गई।
Coupon ka discount nahi laga | Checkout pe valid coupon daala tha phir bhi full price kaat liya.
কুপনের ছাড় পাইনি | চেকআউটে ঠিক কুপন দিয়েছিলাম, তবু পুরো দাম কেটে নিয়েছে।
Coupon er discount pai nai | Checkout e thik coupon disilam, tobu pura dam kete nise.
""",
    "technical": """
slow-load
Pages take a minute to load | Every page in the app now takes almost a minute to open, even on a fast connection.
पेज खुलने में एक मिनट लगता है | तेज़ इंटरनेट पर भी ऐप का हर पेज खुलने में लगभग एक मिनट लग रहा है।
Page load hone mein ek minute | Fast internet pe bhi app ka har page khulne mein almost ek minute lag raha hai.
পাতা খুলতে এক মিনিট লাগে | দ্রুত ইন্টারনেটেও অ্যাপের প্রতিটি পাতা খুলতে প্রায় এক মিনিট লাগছে।
Page khulte ek minute lage | Fast net eo app er protita page khulte prai ek minute lagche.

error-code
Error 502 when saving a form | Submitting the order form shows error 502 and the data is not saved.
फ़ॉर्म सहेजते समय त्रुटि 502 | ऑर्डर फ़ॉर्म जमा करने पर त्रुटि 502 आती है और जानकारी सहेजी नहीं जाती।
Form save karte waqt error 502 | Order form submit karo toh error 502 aata hai aur data save nahi hota.
ফর্ম সেভ করার সময় ত্রুটি ৫০২ | অর্ডারের ফর্ম জমা দিলে ত্রুটি ৫০২ দেখায় আর তথ্য সেভ হয় না।
Form save korte gele error 502 | Order form submit korle error 502 dekhay ar data save hoy na.

integration
Calendar integration stopped working | Meetings booked in the app no longer appear in our connected calendar.
कैलेंडर से जुड़ाव काम नहीं कर रहा | ऐप में तय की गई बैठकें अब जुड़े हुए कैलेंडर में नहीं दिखतीं।
Calendar integration band ho gaya | App mein book ki hui meetings ab connected calendar mein nahi aa rahi.
ক্যালেন্ডারের সংযোগ কাজ করছে না | অ্যাপে ঠিক করা মিটিংগুলো এখন যুক্ত ক্যালেন্ডারে আর দেখা যাচ্ছে না।
Calendar integration kaj korche na | App e book kora meeting gulo ekhon connected calendar e ashche na.
""",
    "security": """
phishing-link
Clicked a link in a fake email | A colleague clicked a link in an email that looked like yours and entered details on that page.
नकली ईमेल की कड़ी पर क्लिक | एक साथी ने आपके जैसे दिखने वाले ईमेल की कड़ी खोलकर उस पेज पर जानकारी डाल दी।
Fake email ka link khol diya | Ek colleague ne aapke jaisa dikhne wala email ka link khola aur us page pe details daal di.
ভুয়া ইমেইলের লিঙ্কে ক্লিক | একজন সহকর্মী আপনাদের মতো দেখতে একটি ইমেইলের লিঙ্ক খুলে সেই পাতায় তথ্য দিয়ে ফেলেছেন।
Fake email er link e click | Ekjon colleague apnader moto dekhte ekta email er link khule oi page e details diye felse.

data-exposure
Customer data visible to another user | One user could see another company's invoices in their dashboard.
ग्राहक की जानकारी किसी और को दिखी | एक उपयोगकर्ता को अपने डैशबोर्ड में दूसरी कंपनी के बिल दिख रहे थे।
Customer data dusre user ko dikh gaya | Ek user ko apne dashboard mein dusri company ke invoices dikh rahe the.
গ্রাহকের তথ্য অন্য ব্যবহারকারী দেখছেন | একজন ব্যবহারকারী নিজের ড্যাশবোর্ডে অন্য কোম্পানির বিল দেখতে পাচ্ছিলেন।
Customer er data onno user dekhche | Ekjon user nijer dashboard e onno company r invoice dekhte paccilo.

otp-request
Someone keeps sending me login codes | I am getting sign-in codes I never requested, several times an hour.
बिना माँगे लॉगिन कोड आ रहे हैं | मुझे ऐसे साइन इन कोड मिल रहे हैं जो मैंने कभी माँगे नहीं, घंटे में कई बार।
Bina maange OTP aa rahe hain | Mujhe login ke OTP aa rahe hain jo maine kabhi request nahi kiye, ghante mein kai baar.
না চাইতেই লগইন কোড আসছে | ঘণ্টায় কয়েকবার এমন সাইন ইন কোড পাচ্ছি যা আমি কখনো চাইনি।
Na chaitei OTP ashche | Ghontay koyekbar login er OTP pacchi ja ami kokhono chai ni.
""",
    "account": """
close-account
Please close my account | We no longer use the service and want the account and its data deleted.
मेरा खाता बंद कर दें | हम अब यह सेवा इस्तेमाल नहीं करते, खाता और उसका डेटा हटा दीजिए।
Mera account band kar do | Ab hum service use nahi karte, account aur uska data delete kar dijiye.
আমার অ্যাকাউন্ট বন্ধ করুন | আমরা আর সেবাটি ব্যবহার করি না, অ্যাকাউন্ট আর তার তথ্য মুছে দিন।
Amar account bondho kore din | Amra ar service ta use kori na, account ar tar data delete kore din.

verify-email
Verification email never arrives | I signed up but the email to confirm my address has not come, even in spam.
पुष्टि वाला ईमेल नहीं आया | मैंने खाता बनाया पर पता पक्का करने वाला ईमेल स्पैम में भी नहीं आया।
Verification mail aaya hi nahi | Sign up kiya tha par email confirm karne wala mail spam mein bhi nahi aaya.
যাচাইয়ের ইমেইল আসছে না | নিবন্ধন করেছি কিন্তু ঠিকানা নিশ্চিত করার ইমেইল স্প্যামেও আসেনি।
Verification mail ashe nai | Sign up korsi kintu email confirm korar mail spam eo ashe nai.

add-user
Add more users to our plan | We hired three people and need to add them as users on our company account.
हमारे प्लान में और लोग जोड़ने हैं | तीन नए लोग आए हैं, उन्हें कंपनी के खाते में उपयोगकर्ता बनाना है।
Plan mein naye users add karne hain | Teen naye log join hue hain, unko company account mein user banana hai.
আমাদের প্ল্যানে আরও ব্যবহারকারী যোগ | তিনজন নতুন লোক এসেছেন, তাঁদের কোম্পানির অ্যাকাউন্টে যুক্ত করতে হবে।
Plan e aro user add korbo | Tinjon notun lok join korse, oder company account e user banate hobe.
""",
    "other": """
partnership
Interested in a partnership | We run a training institute and would like to discuss becoming a reseller.
साझेदारी में रुचि | हमारा एक प्रशिक्षण संस्थान है और हम विक्रेता बनने के बारे में बात करना चाहते हैं।
Partnership mein interest hai | Hamara training institute hai, reseller banne ke baare mein baat karni hai.
অংশীদারির আগ্রহ | আমাদের একটি প্রশিক্ষণ প্রতিষ্ঠান আছে, পুনর্বিক্রেতা হওয়া নিয়ে কথা বলতে চাই।
Partnership e agroho | Amader ekta training institute ache, reseller howar bepare kotha bolte chai.

language-support
Is the app available in Marathi? | Some of our staff prefer Marathi. Do you plan to add it?
क्या ऐप मराठी में मिलेगा? | हमारे कुछ कर्मचारी मराठी पसंद करते हैं। क्या आप इसे जोड़ने वाले हैं?
App Marathi mein milega kya? | Hamare kuch staff Marathi prefer karte hain, kya aap add karoge?
অ্যাপটি কি অসমীয়াতে পাওয়া যাবে? | আমাদের কিছু কর্মী অসমীয়া পছন্দ করেন। এটা যোগ করার পরিকল্পনা আছে কি?
App ta ki Assamese e pawa jabe? | Amader kichu staff Assamese pochondo kore, eta add korben ki?

certificate
Certificate for completed course | I finished the online course last week and would like the completion certificate.
पूरा किए कोर्स का प्रमाणपत्र | पिछले हफ्ते ऑनलाइन कोर्स पूरा किया, अब उसका प्रमाणपत्र चाहिए।
Course complete ka certificate | Pichle hafte online course khatam kiya, ab certificate chahiye.
শেষ করা কোর্সের সনদ | গত সপ্তাহে অনলাইন কোর্স শেষ করেছি, এখন তার সনদপত্র চাই।
Course shesh er certificate | Gotho shoptahe online course shesh korsi, ekhon certificate ta chai.
""",
}

# Context wording is split-specific so exact urgency phrases cannot cross splits.
CONTEXTS = {
    "normal": {
        "train": (
            "Whenever you have a chance is fine. | फुर्सत मिले तब देख लें। | Jab time mile tab dekh lena. | সময় হলে দেখে দিলেই চলবে। | Shomoy pele dekhben.",
            "I have a workaround for now. | फिलहाल दूसरा तरीका अपना लिया है। | Abhi doosra tareeka chal raha hai. | আপাতত অন্যভাবে কাজ চালাচ্ছি। | Apatoto onno bhabe kaj chalacchi.",
            "This came up while preparing for next week. | अगले सप्ताह की तैयारी में यह बात सामने आई। | Agle hafte ki taiyari karte huye ye dikha. | আগামী সপ্তাহের প্রস্তুতি নিতে গিয়ে বিষয়টা চোখে পড়েছে। | Agami shoptaher prostuti nite giye chokhe porlo.",
            "I'm following up for our records. | अपने रिकॉर्ड के लिए पूछ रहा हूँ। | Apne records ke liye pooch raha hun. | আমাদের হিসাবের জন্য খোঁজ নিচ্ছি। | Amader hisab er jonno khoj nicchi.",
            "No rush on this one. | इसमें कोई जल्दी नहीं है। | Isme koi jaldi nahi hai. | এটার কোনো তাড়া নেই। | Etar kono tara nai.",
            "It is not stopping our work, just letting you know. | इससे हमारा काम नहीं रुक रहा, बस आपको बताना था। | Isse kaam nahi ruk raha, bas aapko batana tha. | এতে আমাদের কাজ থামছে না, শুধু জানিয়ে রাখলাম। | Ete kaj thamche na, shudhu janiye rakhlam.",
            "Please reply when it is convenient for you. | आपकी सुविधा से जवाब दे दीजिए। | Aapki suvidha se reply kar dena. | আপনার সুবিধামতো উত্তর দিলেই হবে। | Apnar shubidha moto reply dilei hobe.",
            "Sometime in the next few days is okay. | अगले कुछ दिनों में कभी भी चलेगा। | Agle kuch dinon mein kabhi bhi chalega. | আগামী কয়েক দিনের মধ্যে হলেই চলবে। | Agami koyek diner moddhe holei cholbe.",
            "Just a general question, nothing is broken. | बस एक सामान्य सवाल है, कुछ खराब नहीं हुआ। | Bas ek normal sawal hai, kuch kharab nahi hua. | শুধু একটা সাধারণ প্রশ্ন, কিছু নষ্ট হয়নি। | Shudhu ekta normal proshno, kichu noshto hoy nai.",
            "We can wait for the normal process. | हम सामान्य प्रक्रिया का इंतज़ार कर सकते हैं। | Hum normal process ka wait kar sakte hain. | আমরা স্বাভাবিক নিয়মে অপেক্ষা করতে পারি। | Amra normal process er jonno wait korte pari.",
            "It's a minor thing, whenever the team is free. | छोटी सी बात है, टीम खाली हो तब देख ले। | Chhoti si baat hai, team free ho tab dekh lena. | ছোট্ট ব্যাপার, দল ফাঁকা হলে দেখে নেবেন। | Choto bepar, team free hole dekhe niben.",
            "Thanks in advance, no hurry. | पहले से धन्यवाद, कोई जल्दबाज़ी नहीं। | Advance mein thanks, koi hurry nahi. | আগাম ধন্যবাদ, কোনো তাড়াহুড়ো নেই। | Agam dhonnobad, kono tarahuro nai.",
        ),
        "validation": (
            "We can proceed as usual while this is reviewed. | इसकी जाँच के दौरान हमारा बाकी काम चलता रहेगा। | Aap check karein, hamara baaki kaam filhal chalega. | যাচাই চলার সময় আমাদের বাকি কাজ বন্ধ হবে না। | Jachai choluk, amader baki kaj cholbe.",
            "Could you get back to me before our next monthly review? | अगली मासिक बैठक से पहले जवाब दे सकें तो ठीक है। | Agli mahine wali meeting se pehle bata dijiyega. | পরের মাসিক সভার আগে জানালেই হবে। | Porer mashik shobhar aage janalei hobe.",
            "There's no deadline attached to this. | इसकी कोई समय सीमा नहीं है। | Iski koi deadline nahi hai. | এর কোনো সময়সীমা নেই। | Er kono deadline nai.",
            "Low priority, please check later. | कम ज़रूरी है, बाद में देख लें। | Low priority hai, baad mein dekh lena. | কম জরুরি, পরে দেখে নেবেন। | Kom joruri, pore dekhe niben.",
        ),
        "test": (
            "Please add this to the next routine check. | इसे अगली नियमित जाँच में देख लीजिएगा। | Ise next routine check mein dekh lijiyega. | পরের নিয়মিত পরীক্ষার সময় এটাও দেখবেন। | Porer niyomito check er shomoy etao dekhen.",
            "A reply this week would be handy. | इस हफ्ते कभी जवाब मिल जाए तो ठीक होगा। | Is hafte kabhi jawab mil jaye toh sahi hai. | এ সপ্তাহের মধ্যে উত্তর দিলেই ভালো হয়। | Ei shoptaher moddhe uttor dile bhalo hoy.",
        ),
    },
    "high": {
        "train": (
            "We need an update before the end of the workday. | आज दफ्तर बंद होने से पहले जानकारी चाहिए। | Aaj office band hone se pehle update chahiye. | আজ অফিস বন্ধ হওয়ার আগে খবরটা দরকার। | Aj office bondho howar aage khobor ta lagbe.",
            "Two colleagues have stopped their work while they wait for an answer. | जवाब के इंतज़ार में दो साथियों का काम रुका हुआ है। | Do logon ka kaam jawab ke intezar me ruka pada hai. | উত্তরের অপেক্ষায় দুই সহকর্মীর কাজ থেমে আছে। | Uttorer opekkhay dui sohokormir kaj atke ache.",
            "We have a customer handover tomorrow morning and need a plan by tonight. | कल सुबह ग्राहक को काम देना है। आज रात तक रास्ता सुझाएँ। | Kal subah client ko dena hai, aaj raat tak koi raasta bata do. | কাল সকালে গ্রাহককে কাজ বুঝিয়ে দিতে হবে। আজ রাতের মধ্যে উপায় লাগবে। | Kal shokale customer ke kaj bujhai dibo, aj raat er moddhe upay bolen.",
            "This is holding up today's shift. Can you look before lunch? | आज की पाली का काम रुका है। दोपहर से पहले देख सकते हैं? | Aaj ki shift ka kaam atka hai, lunch se pehle dekh sakte ho? | আজকের পালার কাজ আটকে আছে। দুপুরের আগে দেখা যাবে? | Ajker shift er kaj atke ache, dupurer aage dekha jabe?",
            "Please look at this today if you can. | हो सके तो आज ही देख लीजिए। | Ho sake toh aaj hi dekh lijiye. | সম্ভব হলে আজকেই দেখবেন। | Shombhob hole ajkei dekhben.",
            "Part of our work is stuck until this is fixed. | जब तक यह ठीक नहीं होता, हमारा कुछ काम अटका रहेगा। | Jab tak ye theek nahi hota, kuch kaam atka rahega. | এটা ঠিক না হওয়া পর্যন্ত আমাদের কিছু কাজ আটকে থাকবে। | Eta thik na howa porjonto kichu kaj atke thakbe.",
            "We have a submission due this evening. | आज शाम तक हमें जमा करना है। | Aaj shaam tak submit karna hai. | আজ সন্ধ্যার মধ্যে জমা দিতে হবে। | Aj shondhar moddhe joma dite hobe.",
            "Our manager is asking for an answer by end of day. | हमारे मैनेजर को दिन खत्म होने से पहले जवाब चाहिए। | Manager ko din khatam hone se pehle jawab chahiye. | আমাদের ম্যানেজার দিনের শেষে উত্তর চাইছেন। | Amader manager diner sheshe uttor chaiche.",
            "A few customers are already asking about it, please prioritise. | कुछ ग्राहक इसके बारे में पूछ रहे हैं, कृपया पहले देखें। | Kuch customers puch rahe hain, please isko pehle dekho. | কয়েকজন গ্রাহক এ নিয়ে জিজ্ঞেস করছেন, একটু আগে দেখবেন। | Koyekjon customer jiggesh korche, ektu aage dekhen.",
            "It is slowing the team down a lot today. | आज इससे टीम का काम बहुत धीमा हो गया है। | Aaj isse team ka kaam bahut slow ho gaya hai. | আজ এর জন্য দলের কাজ অনেক ধীর হয়ে গেছে। | Aj er jonno team er kaj onek slow hoye geche.",
            "Need this sorted before tomorrow's meeting. | कल की मीटिंग से पहले यह सुलझ जाना चाहिए। | Kal ki meeting se pehle ye sort ho jana chahiye. | কালকের মিটিংয়ের আগে এটা মিটে যাওয়া দরকার। | Kalker meeting er aage eta mitano dorkar.",
            "Please treat it as a priority, we are losing time. | कृपया इसे प्राथमिकता दें, हमारा समय बर्बाद हो रहा है। | Please ise priority do, hamara time waste ho raha hai. | দয়া করে এটাকে অগ্রাধিকার দিন, আমাদের সময় নষ্ট হচ্ছে। | Please eta priority te rakhen, amader time noshto hocche.",
        ),
        "validation": (
            "We can continue with some of the work, but I need an answer by this afternoon. | कुछ काम कर सकते हैं लेकिन आज दोपहर तक जवाब चाहिए। | Thoda kaam chal jayega par aaj dopahar tak jawab zaroor chahiye. | কিছু কাজ এগোচ্ছে, তবে আজ বিকেলের মধ্যে উত্তর দরকার। | Kichu kaj egocche, tobe aj bikeler moddhe uttor lagbe.",
            "Our review today depends on getting this sorted out. | इसे सुलझाने के बाद ही आज की समीक्षा पूरी होगी। | Ye sort ho tabhi aaj ki review poori kar payenge. | এটা না মিটলে আজকের পর্যালোচনা শেষ হবে না। | Eta na mitle ajker review shesh hobe na.",
            "We need it fixed before the end of today. | आज खत्म होने से पहले ठीक होना चाहिए। | Aaj khatam hone se pehle fix hona chahiye. | আজকের মধ্যেই ঠিক হওয়া দরকার। | Ajker moddhei thik howa dorkar.",
            "Half the team is waiting on this. | आधी टीम इसका इंतज़ार कर रही है। | Aadhi team iska wait kar rahi hai. | অর্ধেক দল এর জন্য অপেক্ষা করছে। | Ordhek team er jonno wait korche.",
        ),
        "test": (
            "Our backup option lasts until the next shift starts. | दूसरा इंतज़ाम बस अगली पाली शुरू होने तक है। | Backup jugaad bas agli shift shuru hone tak hai. | বিকল্প ব্যবস্থা পরের পালা শুরু হওয়া পর্যন্তই চলবে। | Bikalpo bebostha porer shift shuru howa porjonto cholbe.",
            "Send an update in the next couple of hours if possible. | हो सके तो अगले दो घंटे में स्थिति बता दें। | Ho sake toh agle do ghante mein haal bata do. | সম্ভব হলে দুই ঘণ্টার মধ্যে অবস্থাটা জানাবেন। | Shombhob hole dui ghontar moddhe obostha janaben.",
        ),
    },
    "urgent": {
        "train": (
            "We are in the middle of a live rollout and the team cannot proceed. Please respond now. | काम अभी चालू किया जा रहा है और पूरी टीम रुक गई है। तुरंत जवाब दें। | Live rollout chal raha hai aur puri team atki hai, abhi jawab chahiye. | কাজ এখনই চালু হচ্ছে আর পুরো দল আটকে গেছে। দয়া করে এখনই জানান। | Live rollout cholche ar pura team atke gese, ekhoni janan.",
            "The deadline is in a few minutes and the customer is waiting on the call. | कुछ ही मिनट बचे हैं और ग्राहक कॉल पर इंतज़ार कर रहे हैं। | Bas kuch minute bache hain aur client call par wait kar raha hai. | আর কয়েক মিনিট বাকি, গ্রাহক কলে অপেক্ষা করছেন। | Ar koyek minute baki, customer call e opekkha korche.",
            "My whole team is blocked right now and has no alternative. | इस समय पूरी टीम का काम बंद है और कोई दूसरा रास्ता नहीं है। | Puri team ka kaam abhi band hai, koi aur option nahi. | পুরো দলের কাজ এখন বন্ধ, অন্য কোনো ব্যবস্থা নেই। | Pura team er kaj ekhon bondho, onno upay nai.",
            "Please call back immediately. We cannot continue with the customer in front of us. | अभी वापस कॉल करें। ग्राहक सामने है और हम अगला कदम नहीं ले पा रहे। | Abhi callback karo please, customer saamne hai aur hum aage nahi ja pa rahe. | এখুনি ফিরতি ফোন করুন। গ্রাহক সামনে আছেন, আমরা এগোতে পারছি না। | Ekhoni phone koren, customer shamne ache, amra agate partesi na.",
            "This is an emergency, nothing works right now. | यह आपात स्थिति है, अभी कुछ भी काम नहीं कर रहा। | Emergency hai, abhi kuch bhi kaam nahi kar raha. | এটা জরুরি অবস্থা, এখন কিছুই কাজ করছে না। | Emergency, ekhon kichui kaj korche na.",
            "All our sales have stopped this minute. | इस समय हमारी सारी बिक्री बंद हो गई है। | Is waqt hamari saari sales band ho gayi hai. | এই মুহূর্তে আমাদের সব বিক্রি বন্ধ হয়ে গেছে। | Ei muhurte amader shob bikri bondho hoye geche.",
            "We are losing money every minute, please help immediately. | हर मिनट पैसे का नुकसान हो रहा है, तुरंत मदद करें। | Har minute paisa doob raha hai, turant help karo. | প্রতি মিনিটে টাকার ক্ষতি হচ্ছে, এখনই সাহায্য করুন। | Proti minute taka loss hocche, ekhuni help koren.",
            "Nobody in the office can work at all right now. | अभी दफ्तर में कोई भी काम नहीं कर पा रहा। | Abhi office mein koi bhi kaam nahi kar pa raha. | এখন অফিসে কেউই কাজ করতে পারছে না। | Ekhon office e keu kaj korte parche na.",
            "Please escalate this right away, it cannot wait. | इसे तुरंत ऊपर भेजिए, यह रुक नहीं सकता। | Ise turant escalate karo, ye wait nahi kar sakta. | এখনই বিষয়টা উপরে জানান, অপেক্ষা করা যাবে না। | Ekhuni escalate koren, wait kora jabe na.",
            "Our service is completely down for every user. | हमारी सेवा सभी उपयोगकर्ताओं के लिए पूरी तरह बंद है। | Hamari service sab users ke liye poori tarah down hai. | আমাদের সেবা সব ব্যবহারকারীর জন্য পুরোপুরি বন্ধ। | Amader service shob user er jonno puro down.",
            "Need someone on this in the next fifteen minutes. | अगले पंद्रह मिनट में कोई इसे देखे। | Agle pandrah minute mein koi isko dekho please. | পরের পনেরো মিনিটের মধ্যে কেউ এটা দেখুন। | Porer ponero minute er moddhe keu eta dekhen.",
            "Critical: everything is blocked and customers are complaining now. | गंभीर: सब कुछ रुका है और ग्राहक अभी शिकायत कर रहे हैं। | Critical hai: sab ruka hai aur customers abhi complain kar rahe hain. | গুরুতর: সব আটকে আছে আর গ্রাহকেরা এখনই অভিযোগ করছেন। | Critical: shob atke ache ar customer ra ekhoni complain korche.",
        ),
        "validation": (
            "The team on duty has no way to continue at this moment. | ड्यूटी पर मौजूद टीम के पास इस समय आगे बढ़ने का रास्ता नहीं है। | Duty wali team abhi kuch bhi aage nahi kar pa rahi. | দায়িত্বে থাকা দলটি এই মুহূর্তে কোনোভাবেই এগোতে পারছে না। | Duty te thaka team ekhon konobhabei agate parche na.",
            "People are lining up and we need a response before we can serve the next person. | लोग कतार में हैं और अगले व्यक्ति की मदद करने से पहले आपके जवाब की जरूरत है। | Line lag gayi hai, aapke jawab ke bina agle customer ka kaam nahi hoga. | মানুষ সারিতে দাঁড়িয়ে আছেন। উত্তর না পেলে পরের জনের কাজ শুরু করতে পারব না। | Lokjon line e daray, uttor chara porer joner kaj shuru hobe na.",
            "Urgent, everything is down at this moment. | अत्यावश्यक, इस पल सब कुछ बंद है। | Urgent hai, abhi sab kuch down hai. | অত্যন্ত জরুরি, এই মুহূর্তে সব বন্ধ। | Khub urgent, ekhon shob bondho.",
            "Customers are stuck at the counter right now. | ग्राहक अभी काउंटर पर फँसे हुए हैं। | Customers abhi counter pe phase hue hain. | গ্রাহকেরা এখন কাউন্টারে আটকে আছেন। | Customer ra ekhon counter e atke ache.",
        ),
        "test": (
            "Please treat this as an active interruption. The usual fallback is also unavailable. | यह अभी का व्यवधान है। सामान्य वैकल्पिक रास्ता भी बंद है। | Rukawat abhi chal rahi hai, jo backup rehta hai woh bhi nahi chal raha. | কাজ এই মুহূর্তে বন্ধ। নিয়মিত বিকল্প ব্যবস্থাও নেই। | Kaj ei muhurte bondho, normal backup tao nai.",
            "The team just went live and we have to resolve this before the next transaction. | टीम ने अभी काम शुरू किया है। अगले लेनदेन से पहले इसे ठीक करना होगा। | Team abhi live gayi hai, next transaction ke pehle ye theek karna padega. | দলটি এইমাত্র কাজ চালু করেছে, পরের লেনদেনের আগেই মেটাতে হবে। | Team ei matro kaj chalu korse, porer transaction er aage thik kora lagbe.",
        ),
    },
}

SECURITY_URGENT = {
    "signin-location": (
        "I have confirmed someone took over my account and is still signed in. | पता चल गया है कि मेरा खाता हैक हुआ है और वह व्यक्ति अभी भी अंदर है। | Mera account hack ho gaya hai aur woh abhi bhi login hai. | নিশ্চিত হয়েছি আমার অ্যাকাউন্ট হ্যাক হয়েছে এবং অপর ব্যক্তি এখনো ভেতরে আছে। | Amar account hack hoise, oi lok ekhono login ache."
    ),
    "endpoint-alert": (
        "A ransom note is on the desktop and our files are being encrypted right now. | स्क्रीन पर फिरौती का संदेश है और हमारी फ़ाइलें अभी एन्क्रिप्ट हो रही हैं। | Screen pe ransom ka note hai aur files abhi encrypt ho rahi hain. | পর্দায় মুক্তিপণের বার্তা এসেছে আর ফাইলগুলো এখনই এনক্রিপ্ট হচ্ছে। | Screen e muktiponer note, file gula ekhon encrypt hocche."
    ),
    "file-access": (
        "A ransomware note appeared in the folder and more documents are turning unreadable. | फ़ोल्डर में रैनसमवेयर का फिरौती संदेश आया है और दस्तावेज़ पढ़े नहीं जा रहे हैं। | Folder me ransomware ka ransom note aaya, aur documents ab nahi khul rahe. | ফোল্ডারে র‍্যানসমওয়্যারের মুক্তিপণের বার্তা এসেছে, আরও নথি খোলা যাচ্ছে না। | Folder e ransomware er note ashche, aro document khulte partesi na."
    ),
    "email-change-alert": (
        "The address has now been replaced by someone else and I cannot get back into my account. | किसी और ने पता बदलकर मेरे खाते पर कब्जा कर लिया है। मैं वापस नहीं जा पा रहा हूँ। | Kisi ne email badal ke mera account hack kar liya, ab main andar nahi ja pa raha. | অন্য কেউ ঠিকানা বদলে অ্যাকাউন্ট দখল করেছে। আমি আর ঢুকতে পারছি না। | Onno keu mail bodlai account dokhol korse, ami dhukte partesi na."
    ),
    "security-warning": (
        "This has escalated into a ransomware incident on the shared workstation. | साझे कंप्यूटर पर रैनसमवेयर का हमला हो गया है। | Shared computer pe ransomware attack ho gaya hai. | ভাগাভাগি করা কম্পিউটারে র‍্যানসমওয়্যার হামলা হয়েছে। | Share kora computer e ransomware hamla hoise."
    ),
}

SPLIT_FAMILY_COUNTS = {
    "billing": (5, 2, 1),
    "technical": (5, 1, 2),
    "security": (5, 2, 1),
    "account": (5, 1, 2),
    "other": (4, 2, 2),
}


def writing_script(text):
    scripts = set()
    for character in text:
        if not character.isalpha():
            continue
        name = unicodedata.name(character, "")
        for script in ("latin", "devanagari", "bengali"):
            if name.startswith(script.upper()):
                scripts.add(script)
                break
    if len(scripts) == 1:
        return scripts.pop()
    if len(scripts) > 1:
        return "mixed"
    raise ValueError("Ticket contains no recognized letters")


def context_for(options, split, category_index, family_index):
    """Pick a family's urgency wording. Training and validation spread families over every phrase.
    The test split keeps its original order so its rows stay identical across corpus versions."""
    if split == "test":
        return options[(category_index + family_index) % len(options)]
    return options[(category_index * 5 + family_index) % len(options)]


def generate_samples():
    sample_number = 0
    for category_index, (category, issue_text) in enumerate(ISSUES.items()):
        issue_families = issue_text.strip().split("\n\n")
        counts = SPLIT_FAMILY_COUNTS[category]
        splits = [
            split
            for split, count in zip(("train", "validation", "test"), counts)
            for _ in range(count)
        ]
        for family_index, (family, split) in enumerate(zip(issue_families, splits, strict=True)):
            scenario, *localized_issue = family.splitlines()
            for urgency, split_contexts in CONTEXTS.items():
                prompt = context_for(split_contexts[split], split, category_index, family_index)
                if category == "security" and urgency == "urgent":
                    prompt = SECURITY_URGENT.get(scenario, prompt)
                localized_context = prompt.split(" | ")
                for language, issue, context in zip(FORMS, localized_issue, localized_context, strict=True):
                    subject, opening = issue.split(" | ", 1)
                    body = f"{opening} {context}"
                    if (category_index + family_index) % 5 == 1:
                        body = f"{context} {opening}"
                    sample_number += 1
                    yield {
                        "sample_id": f"sample-{sample_number:03d}",
                        "scenario_group": f"{category}-{scenario}",
                        "split": split,
                        "subject": subject,
                        "body": body,
                        "language": language,
                        "script": writing_script(f"{subject} {body}"),
                        "category": category,
                        "urgency": urgency,
                    }


def generate_extra():
    """Training-only rows: every extra family with each urgency, using the training wording."""
    sample_number = 0
    for category_index, (category, issue_text) in enumerate(EXTRA_ISSUES.items()):
        for family_index, family in enumerate(issue_text.strip().split("\n\n")):
            scenario, *localized_issue = family.splitlines()
            for urgency, split_contexts in CONTEXTS.items():
                options = split_contexts["train"]
                localized_context = options[(category_index * 3 + family_index + 7) % len(options)].split(" | ")
                for language, issue, context in zip(FORMS, localized_issue, localized_context, strict=True):
                    subject, opening = issue.split(" | ", 1)
                    body = f"{context} {opening}" if (category_index + family_index) % 3 == 0 else f"{opening} {context}"
                    sample_number += 1
                    yield {
                        "sample_id": f"extra-{sample_number:03d}",
                        "scenario_group": f"extra-{category}-{scenario}",
                        "split": "train",
                        "subject": subject,
                        "body": body,
                        "language": language,
                        "script": writing_script(f"{subject} {body}"),
                        "category": category,
                        "urgency": urgency,
                    }


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def main():
    records = list(generate_samples())
    if len(records) != 600:
        raise ValueError(f"Expected 600 tickets, got {len(records)}")
    extra = list(generate_extra())
    if len(extra) != 225:
        raise ValueError(f"Expected 225 extra training tickets, got {len(extra)}")
    write_jsonl(OUTPUT_PATH, records)
    write_jsonl(EXTRA_PATH, extra)


if __name__ == "__main__":
    main()
