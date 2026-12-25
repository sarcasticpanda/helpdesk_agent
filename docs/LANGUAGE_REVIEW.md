# Language review

**Who reviewed.** On 17 December 2026, three AI reviewer agents reviewed the work. Each was briefed as a bilingual speaker: English–Hindi (Delhi, types Hinglish daily), Hindi–Bangla (Kolkata, Hindi-speaking family), and Bangla–English (Dhaka, writes Banglish). They are not human native speakers. The brief asks for a human Hindi or Bangla speaker to check 20 drafts. No such reviewer was available for release 1.0.0, so every finding below comes from AI reviewers and should be read that way.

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

## 2. Reply drafts

**What was reviewed.** 20 drafts from the local model (`qwen3:4b-instruct` through Ollama, on the development laptop), 5 in each of Hindi (Devanagari), Hinglish, Bangla (Bengali script) and Banglish. Within each form they cover all five categories. The customer messages come from the bilingual testers' realistic tickets. The English–Hindi reviewer read the 10 Hindi drafts, the Bangla–English reviewer read the 10 Bangla drafts, and the Hindi–Bangla reviewer read all 20 as a second opinion. Each draft was judged on language and script, meaning, invented facts, tone and the next step it asks for, and each reviewer wrote the reply they would send.

### Round 1: the original prompt

No draft could be sent as is. The main problems were:

1. Drafts spoke as the customer ("amar password…") or used "tumi" with a customer.
2. Drafts claimed work never done ("मैंने … जांच की है") and invented features, guides, phone lines and deadlines.
3. Drafts reversed the facts: a name correction went the wrong way, and a double charge was called a cancellation.
4. Two Latin-script drafts came back in English, and the Banglish drafts looped into word salad.
5. Bookish or wrong words: "निर्धारित", "প্রতিক্রিয়া" for response, "পরিত্রাণ".
6. No empathy, and the customer's deadlines were ignored.

### What changed

The drafting prompt (`app/drafts.py`) now follows the reviewers' rules:

1. Write as the support team, using aap or apni, never as the customer, and without copying slang such as bhai.
2. Use everyday words, with common English terms such as payment and OTP.
3. Believe the customer, start with empathy, and mention their deadline.
4. Ask for at most two or three things they haven't already given, with a hint per category, for example the UTR or transaction ID for payments.
5. Never claim a check, fix or lock was done, and never promise a time, feature or service. Use [AGENT: …] for facts the agent must supply.

Each writing form has two worked examples, on scenarios unlike any reviewed ticket so that nothing could be copied. A check now retries once and then reports a draft that loops, uses the wrong script, answers Hinglish or Banglish in English, or mixes Hindi and Bangla words.

### Round 2: the same 20 tickets, regenerated

| Reviewer | Round 1 verdicts | Round 2 verdicts | Round 2 against round 1 |
| --- | --- | --- | --- |
| English–Hindi, 10 Hindi drafts | 9 major edits, 1 unusable | 3 small edits, 7 major edits | 7 better, 3 same |
| Bangla–English, 10 Bangla drafts | 2 major edits, 8 unusable | 3 small edits, 3 major edits, 4 unusable | 6 better, 3 same, 1 worse |
| Hindi–Bangla, all 20 | 11 major edits, 9 unusable | 8 small edits, 9 major edits, 3 unusable | 15 better, 3 same, 2 worse |

**What improved.** Every Hindi and Hinglish draft is now in the customer's language and script. The fake "we checked" claims and the slang mirroring are mostly gone, and most drafts ask for the right identifier. Three of the five Bangla-script drafts need only small edits.

**What is still wrong:**

1. No draft can be sent without editing.
2. Requests often use "आपका" where "अपना" is needed.
3. "Sorry for the hack" calques make it sound as if the company caused the problem.
4. Some promises remain ("block kar denge", "kal tak theek"), and some resources are offered without a placeholder.
5. One Bangla draft used প্রতিশোধ (revenge) where review was meant.
6. Banglish is still not a usable starting point. Hindi words leak in ("Aap", "lekin"), verbs break, and one draft still loops. The new check blocks 3 of the 5 round-2 Banglish drafts for mixing Hindi words, so for those tickets the agent sees "write the reply manually" instead of a broken draft.

**Conclusion.** With this 4B local model, drafts are a starting point that an agent must read and edit, and the app never sends one without the agent. Bangla, and especially Banglish, needs a stronger model for reliable drafts. The same settings (`HELPDESK_MODEL_ENDPOINT`, `HELPDESK_MODEL`, `HELPDESK_MODEL_API_KEY`) accept any OpenAI-compatible hosted model, and the same review should be repeated with it.

**Not done in this release.** No human Hindi or Bangla speaker reviewed the drafts. The app never sends a draft without the agent, so an agent who reads the customer's language checks every reply before it goes out.

## 3. Saved replies, new customer text and translation (25 December, release 1.1.0)

**Who reviewed.** Two more AI reviewer agents, each briefed as a native-level reviewer of Hindi, Hinglish, Bangla and Banglish support writing for customers in India and Bangladesh. As before, no human Hindi or Bangla speaker reviewed this work.

**Saved replies.** The reviewer read the 20 Hindi, Hinglish, Bangla and Banglish replies in `migrations/005_saved_replies.sql` against the English ones. Meaning, safety advice (never share the OTP or password, hide the card number), the polite aap and apni forms, spelling and script were all correct. Eight changes were made:

1. Four Hinglish replies said "...ke liye sorry", which reads like a chat between friends. They now say "...ke liye hum maafi chahte hain", like the Hindi.
2. The crash reply asked "aapka phone kaun sa hai", which gets a brand name. Hindi and Hinglish now ask for the phone model, like Bangla and Banglish.
3. The Bangla and Banglish crash replies gain the verb they were missing ("কোন ভার্সন চলছে", "kon version cholche").

The reviewer kept "UTR" next to "transaction ID" in Bangla, Bengali digits in Bangla lists, and Latin digits in Hindi. A test now runs every saved reply through the same checks as model drafts (no loops, the right script, no Hindi words in Banglish or Bangla words in Hinglish). That test also found a bug: ordinary Hindi and Bangla drafts were rejected as repetitive because words were split at vowel signs. It is fixed.

**New customer text.** The reviewer read the new "What happens next" steps and every other Hindi and Bangla string. Three changes were made: the first step now says the private link is on the next page (finding 5 above had removed the "you'll get a link" wording once already), and two Bangla error lines now say what the English says ("হয়তো নতুন লিংক পাঠানো হয়েছে", "ঠিক আছে কি না দেখে আবার চেষ্টা করুন").

**Show in English.** The reviewer checked the translation prompt for a small local model. It now says that Latin letters can still be Hindi or Bangla, keeps IDs, amounts and names, writes Indic digits as 0 to 9, keeps taka as taka, follows the verb tense for kal and parso (which can mean yesterday or tomorrow), and keeps unclear words in [brackets] instead of guessing. Three worked examples come first, and the model runs at temperature 0. A translation that is still Hinglish or Banglish is refused. No live model was running when these changes were made, so the prompt is covered by tests with a simulated model only and should be checked on real messages with the model used in production.

