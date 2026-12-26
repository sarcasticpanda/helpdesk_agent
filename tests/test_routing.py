import pytest

from app.classification import Classification
from app.routing import is_security_incident, select_route


@pytest.mark.parametrize("message", [
    "mera acount hack ho gaya",
    "amar account hackd hoye geche",
    "আমার অ্যাকাউন্ট হ্যাক হয়েছে",
    "मेरा अकाउंट हैक हो गया",
    "Ransomware encrypted our files",
])
def test_clear_security_reports_escalate_before_low_confidence(message):
    unknown = Classification(None, "unknown", None, None, 0, 0, 0)
    result = select_route(unknown, "Help", message, [], 0.45)
    assert (result.queue, result.effective.category, result.effective.urgency) == ("security", "security", "urgent")


@pytest.mark.parametrize("message", [
    "What is ransomware?",
    "Our ransomware awareness training is tomorrow.",
    "My acount was not hacked. I forgot my password.",
    "Regular password reset needed.",
])
def test_benign_context_does_not_force_security_escalation(message):
    assert not is_security_incident("Question", message)


# Phrasings reported by the bilingual testers (English–Hindi, Hindi–Bangla, Bangla–English) on 17 Dec.
REAL_INCIDENTS = [
    "my id is hacked", "My profile has been hacked", "my gmail id got hacked", "acc hacked pls help", "my a/c is hacked",
    "my account was taken over", "Someone else is using my account and changed my password and recovery email.",
    "All files now have a .lockbit extension and a note asks for 0.5 BTC.", "Someone else is using my account right now.",
    "koi aur mere account se login kar raha hai", "অন্য কেউ আমার অ্যাকাউন্টে লগইন করছে",
    "meri id hack ho gayi", "mera acc kisi ne hack kr liya", "mera khata hack ho gaya", "mera akaunt hack ho gaya",
    "mera account hak ho gaya", "ransomwere aa gaya", "files encrypt ho gayi aur ransom maang rahe hain",
    "kisi ne mera account le liya, password badal diya",
    "मेरी आईडी हैक हो गई", "मेरा एकाउंट हेक हो गया", "किसी ने हैक कर लिया मेरा अकाउंट",
    "हैकर ने मेरे अकाउंट में घुसकर पासवर्ड बदल दिया", "किसी ने मेरी लॉगिन आईडी पर कब्जा कर लिया",
    "सारे कंप्यूटर पर रैंसमवेयर आ गया",
    "amar id hack hoye gese", "amar acc hack hoise", "amar fb id hack korse", "keu amar account er control niye nise",
    "amar account onno keu niye nise, password change kore dise", "ransomeware dhukse", "sob file encrypt kore taka chaitese",
    "আমার আইডি হ্যাক হয়েছে", "আমার এ্যাকাউন্ট হ্যাক হয়েছে", "অ্যাকাউন্ট হেক হয়েছে", "হ্যাকার আমার অ্যাকাউন্ট নিয়ে নিছে",
    "কেউ আমার অ্যাকাউন্টে ঢুকে পাসওয়ার্ড বদলে দিছে", "অ্যাকাউন্টের নিয়ন্ত্রণ অন্য কেউ নিয়ে নিয়েছে",
    "র‍্যানসমওয়ার হামলা হয়েছে", "রেনসমওয়্যার হামলা হয়েছে", "সব ফাইল এনক্রিপ্ট করে টাকা চাইছে",
    "We did ransomware training last month, but now our files are encrypted and there is a ransom note.",
    # Found by the release-polish audit on 25 Dec: email, social and device accounts, punctuation, the writer as the
    # victim, unauthorised logins, and the password named before the person who changed it.
    "My email was hacked", "my instagram got hacked", "My WhatsApp has been hacked", "mera gmail hack ho gaya",
    "amar facebook hack hoye geche", "hacked!! my email account", "Help! Hacked? My account.", "I think I have been hacked",
    "Unauthorized login to my account from another country", "mera password kisi ne badal diya",
    "My password was changed by someone", "amar password keu change kore diyeche", "मेरा पासवर्ड किसी ने बदल दिया",
    "আমার পাসওয়ার্ড কেউ বদলে দিয়েছে", "We were hacked last night, all systems down", "mujhe lagta hai main hack ho gaya",
    "ami hack hoye gechi mone hoy", "मुझे लगता है मैं हैक हो गया", "আমি হ্যাক হয়ে গেছি", "Our website was hacked",
    "My phone got hacked and someone is sending messages",
    # Found by the 1.1.0 code review on 26 Dec: an earlier question or exclamation is its own sentence.
    "What is this? My account was hacked yesterday", "kya hai ye? mera account hack ho gaya",
    "How to stop this? my account hacked, cannot log in", "hacker ne mera phone hack kar liya", "Someone hacked my laptop",
]
NOT_INCIDENTS = [
    "my account wasn't hacked, just locked", "How do I prevent ransomware?", "How can we protect our office from ransomware?",
    "Can my account get hacked if I use public wifi?", "Ransomware awareness session for staff",
    "How to prevent ransomware? I read news about ransomware attacks. Nothing happened to us, just asking.",
    "Can someone change my password? I forgot it.", "Can someone log in to my account and fix the settings for me?", "I changed my password yesterday and now the app asks for it again.",
    "mera account hack nahi hua, bas password bhul gaya", "ransomware se bachne ke liye kya karna chahiye?",
    "ransomware kya hai?", "ransomware ki training chahiye", "ransomware ki jankari chahiye",
    "staff ko sikhana chahte hai ki account hack hone se kaise bachaye, abhi koi problem nahi hai",
    "मेरा अकाउंट हैक नहीं हुआ है, बस पासवर्ड भूल गया", "अकाउंट हैक होने से कैसे बचें?", "रैनसमवेयर से कैसे बचें?",
    "मेरे बैंक खाते से पैसे कट गए, किसी ने हैक नहीं किया बस डबल चार्ज हुआ",
    "account hack hoyni, password bhule gechi", "amar account hack hoy nai", "ransomware ki?", "ransomware kivabe thekabo?",
    "staff der ransomware training dite chai", "ransomware theke kivabe bachbo? amader kichu hoy nai",
    "অ্যাকাউন্ট হ্যাক হয়নি, শুধু পাসওয়ার্ড ভুলে গেছি", "র‍্যানসমওয়্যার কী?", "র‍্যানসমওয়্যার কিভাবে ঠেকাবো?",
    "অ্যাকাউন্ট হ্যাক হওয়া থেকে কীভাবে বাঁচব?", "র‍্যানসমওয়্যার থেকে বাঁচার উপায় কী? আমাদের কিছু হয়নি",
    "How do I protect my email from being hacked?", "Can you change my email address on the account?",
    "Please update the phone number on my account", "I read in the news that a bank got hacked. Is my data safe?",
    "Unauthorized transaction on my card, please refund", "Our IT admin changed my password, please confirm",
    "Hackathon registration fee refund", "Kya mera account safe hai? Just asking", "Mobile app crashes on login",
    # Found by the 1.1.0 code review on 26 Dec: tips and learning are not incidents, and a takeover stays in one sentence.
    "Any hack for my phone battery", "Any life hack for slow laptop?", "main hack karna seekhna chahta hoon",
    "phone hack karne ka tarika batao", "मुझे हैक करना सीखना है", "আমি হ্যাক করা শিখতে চাই",
    "Can someone help? I changed my password yesterday and now the app logs me out",
]


@pytest.mark.parametrize("message", REAL_INCIDENTS)
def test_everyday_spellings_of_incidents_escalate(message):
    assert is_security_incident("Help", message)


@pytest.mark.parametrize("message", NOT_INCIDENTS)
def test_questions_training_and_denials_do_not_escalate(message):
    assert not is_security_incident("Question", message)


def test_a_question_in_the_subject_covers_the_body():
    assert not is_security_incident("Question about ransomware", "How do we prevent it at our office?")
    assert is_security_incident("Ransomware question", "Too late, every file is encrypted and they want bitcoin.")


@pytest.mark.parametrize(("subject", "body"), [
    ("Question", "Can someone call me back about this?"), ("Help", "Please help"), ("hello", "hello?"),
    ("problem", "kuch problem hai, call karo"), ("somossa", "ekta somossa ache, phone koren"),
    ("सवाल", "मुझे कॉल कीजिए"), ("প্রশ্ন", "আমাকে একটু ফোন করবেন?"), ("Help", "Ticket 4471, please call"),
])
def test_messages_without_problem_details_go_to_triage_even_when_scores_look_confident(subject, body):
    confident = Classification("en", "latin", "security", "urgent", 0.99, 0.99, 0.99)
    decision = select_route(confident, subject, body, [], 0.45)
    assert decision.queue == "triage" and "does not describe the problem" in decision.reason
    # The model's category and urgency are guesses here, so they are left for Triage to set.
    assert decision.effective.category is None and decision.effective.urgency is None
    assert decision.effective.language == "en"


@pytest.mark.parametrize(("subject", "body"), [
    ("Refund", "Refund still pending for order 4471"), ("Login", "Cannot log in to my account"),
    ("OTP", "OTP nahi aa raha"), ("অ্যাপ", "অ্যাপ খুলছে না"), ("बिल", "बिल दो बार कटा"),
])
def test_short_messages_that_name_the_problem_still_route(subject, body):
    confident = Classification("en", "latin", "account", "normal", 0.99, 0.99, 0.99)
    assert select_route(confident, subject, body, [], 0.45).queue == "account"


def test_first_matching_rule_and_confidence_gate():
    billing = Classification("en", "latin", "billing", "normal", 0.9, 0.85, 0.7)
    rules = [{"language": None, "script": None, "category": "billing", "urgency": None, "name": "Billing triage", "queue": "general"}]
    assert select_route(billing, "Invoice duplicated", "Please check", rules, 0.45).queue == "general"
    assert select_route(billing, "Invoice duplicated", "Please check", rules, 0.75).queue == "triage"
