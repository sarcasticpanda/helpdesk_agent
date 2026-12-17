# Language review

**Who reviewed.** On 17 December 2026, three AI reviewer agents reviewed the work. Each was briefed as a bilingual speaker: English–Hindi (Delhi, types Hinglish daily), Hindi–Bangla (Kolkata, Hindi-speaking family), and Bangla–English (Dhaka, writes Banglish). They are not human native speakers. The brief's Day 5 review by a human Hindi or Bangla speaker is still required, and this record will be extended with it.

## 1. Customer pages

Each reviewer read the customer copy (`app/customer_copy.py`) and the intake, thread, picker, message and error templates in their languages. Then they submitted tickets through the public form and read the pages a customer sees.

**What they found.** They reported 53 issues, many of them found by more than one reviewer. The main themes:

1. **Status wording.** "खुला है" and "খোলা আছে" read like a shop being open. They now say the ticket was received: दर्ज हो गया, জমা হয়েছে, and "Received" in English.
2. **Literal translations.** "सहेजें", "एक संदेश जोड़ें", "পেজের ঠিকানা" and "কর্মীদের সাইন ইন" read like machine translation. They now use everyday words: सेव कर लें, नया संदेश लिखें, एड्रेस बार से लिंक, স্টাফ সাইন ইন.
3. **Grammar.** "हिंग्लिश और बांग्लिश भी चलेगी" had a singular verb for two subjects. The line now explains Hinglish and Banglish as Hindi or Bangla written in English letters.
4. **Validation messages.** "1 से 160 अक्षर" read like a programmer's message. Errors now say what to do, for example "विषय लिखें (ज़्यादा से ज़्यादा 160 अक्षर)।"
5. **Expectations.** "You'll get a private link" made customers wait for an email that never comes. All three languages now say the link is on the next page and is not emailed, and warn not to share it.
6. **English left on translated pages.** The rate-limit, not-found and server errors, the page title, the navigation label and the meta description stayed in English. All are now translated, and forms carry the page language so error pages keep it.
7. **Times.** Times showed in UTC, which looked wrong in Kolkata and Dhaka. They now show in the reader's own time zone and language, with Bengali digits on Bangla pages.
8. **Language of the receipt.** A Banglish ticket sent from the default page opened its receipt in English. A ticket sent without picking a language now opens in the language it was written in.
9. **Confirmation.** The thread page now says the ticket was received and that the team will reply there.

**Consistency choices.** "Support team" now replaces "Support agent" in English, to match Hindi (सपोर्ट टीम) and Bangla (সাপোর্ট টিম). In Bangla, লিংক and ইমেইল are used throughout. Tests in `tests/test_customer_pages.py` check that every language has every text and that errors, receipts and labels follow the customer's language.
