"""Regenerate the versioned multilingual evaluation corpus using the standard library."""

import json
import unicodedata
from pathlib import Path


FORMS = ("en", "hi", "hi", "bn", "bn")
OUTPUT_PATH = Path(__file__).resolve().parents[1] / "data" / "tickets.jsonl"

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

# Context wording is split-specific so exact urgency phrases cannot cross splits.
CONTEXTS = {
    "normal": {
        "train": (
            "Whenever you have a chance is fine. | फुर्सत मिले तब देख लें। | Jab time mile tab dekh lena. | সময় হলে দেখে দিলেই চলবে। | Shomoy pele dekhben.",
            "I have a workaround for now. | फिलहाल दूसरा तरीका अपना लिया है। | Abhi doosra tareeka chal raha hai. | আপাতত অন্যভাবে কাজ চালাচ্ছি। | Apatoto onno bhabe kaj chalacchi.",
            "This came up while preparing for next week. | अगले सप्ताह की तैयारी में यह बात सामने आई। | Agle hafte ki taiyari karte huye ye dikha. | আগামী সপ্তাহের প্রস্তুতি নিতে গিয়ে বিষয়টা চোখে পড়েছে। | Agami shoptaher prostuti nite giye chokhe porlo.",
            "I'm following up for our records. | अपने रिकॉर्ड के लिए पूछ रहा हूँ। | Apne records ke liye pooch raha hun. | আমাদের হিসাবের জন্য খোঁজ নিচ্ছি। | Amader hisab er jonno khoj nicchi.",
        ),
        "validation": (
            "We can proceed as usual while this is reviewed. | इसकी जाँच के दौरान हमारा बाकी काम चलता रहेगा। | Aap check karein, hamara baaki kaam filhal chalega. | যাচাই চলার সময় আমাদের বাকি কাজ বন্ধ হবে না। | Jachai choluk, amader baki kaj cholbe.",
            "Could you get back to me before our next monthly review? | अगली मासिक बैठक से पहले जवाब दे सकें तो ठीक है। | Agli mahine wali meeting se pehle bata dijiyega. | পরের মাসিক সভার আগে জানালেই হবে। | Porer mashik shobhar aage janalei hobe.",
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
        ),
        "validation": (
            "We can continue with some of the work, but I need an answer by this afternoon. | कुछ काम कर सकते हैं लेकिन आज दोपहर तक जवाब चाहिए। | Thoda kaam chal jayega par aaj dopahar tak jawab zaroor chahiye. | কিছু কাজ এগোচ্ছে, তবে আজ বিকেলের মধ্যে উত্তর দরকার। | Kichu kaj egocche, tobe aj bikeler moddhe uttor lagbe.",
            "Our review today depends on getting this sorted out. | इसे सुलझाने के बाद ही आज की समीक्षा पूरी होगी। | Ye sort ho tabhi aaj ki review poori kar payenge. | এটা না মিটলে আজকের পর্যালোচনা শেষ হবে না। | Eta na mitle ajker review shesh hobe na.",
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
        ),
        "validation": (
            "The team on duty has no way to continue at this moment. | ड्यूटी पर मौजूद टीम के पास इस समय आगे बढ़ने का रास्ता नहीं है। | Duty wali team abhi kuch bhi aage nahi kar pa rahi. | দায়িত্বে থাকা দলটি এই মুহূর্তে কোনোভাবেই এগোতে পারছে না। | Duty te thaka team ekhon konobhabei agate parche na.",
            "People are lining up and we need a response before we can serve the next person. | लोग कतार में हैं और अगले व्यक्ति की मदद करने से पहले आपके जवाब की जरूरत है। | Line lag gayi hai, aapke jawab ke bina agle customer ka kaam nahi hoga. | মানুষ সারিতে দাঁড়িয়ে আছেন। উত্তর না পেলে পরের জনের কাজ শুরু করতে পারব না। | Lokjon line e daray, uttor chara porer joner kaj shuru hobe na.",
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
                options = split_contexts[split]
                prompt = options[(category_index + family_index) % len(options)]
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


def main():
    records = list(generate_samples())
    if len(records) != 600:
        raise ValueError(f"Expected 600 tickets, got {len(records)}")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
