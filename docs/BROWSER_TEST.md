# Browser test record

On 16 December 2026 the app was tested in Chromium through Playwright, clicking the real pages on a fresh database (`HELPDESK_DATABASE` pointed at an empty file, 600 sample tickets seeded). Drafts used `qwen3:4b-instruct` on Ollama on the same laptop.

## What was tested

1. A customer submitted one ticket in each writing form through **Request support**: English, Hindi in Devanagari, Hinglish, Bangla in Bengali script, and Banglish. Each got a ticket number and a private link, and the Hindi and Bangla pages showed in the customer's language.
2. Staff signed in as `agent` and found the five tickets in the queue. Every language was detected correctly, and each ticket went to the expected team.

   | Form | Message | Team | Urgency |
   | --- | --- | --- | --- |
   | English | Charged twice, wants a refund | Billing | Normal |
   | Hindi | Account locked, no reset email | Account | Urgent |
   | Hinglish | Account hacked, someone else is signed in | Security, by the compromise rule | Urgent |
   | Bangla | App closes after yesterday's update | Triage, urgency confidence 39% | Normal |
   | Banglish | Money taken but the order is not confirmed | Billing | Normal |

3. The Hinglish security ticket was shared with the Account team by the default share rule and had a 15-minute first-response target. Staff took the ticket, sent a reply, and set **Waiting for customer**. The panel showed "Replied on time".
4. The customer opened the private link, saw the reply under "सहायता टीम", and answered. The ticket moved back to **In progress** and staff got a "customer replied" notification.
5. **Generate draft** was pressed on all five tickets. Every draft arrived in the reply box in 6–23 seconds (Bangla native script was slowest).

## Problems found and fixed

1. Sending a reply showed no confirmation. It now shows "Reply sent to the customer." and internal notes show "Internal note added."
2. When the laptop ran out of memory, Ollama could not load the model and the page said only "The draft provider returned HTTP 500". It now says the model does not have enough memory and to close other programs or write the reply manually.
3. A Banglish draft began by repeating the customer's message with one word respelled (`geche` as `gese`), which the exact-match trimming missed. Trimming now compares each opening phrase with the customer's message and cuts a near-copy at the phrase boundary. Two later Banglish drafts had no repeat.

## Still open

1. Hinglish and Banglish drafts are sometimes in English, and one Bangla draft called the crash "a common problem for many users", which the thread did not say. Agents edit every draft before sending. The drafts were reviewed by bilingual AI agents, not by a human native speaker (`docs/LANGUAGE_REVIEW.md`).
2. The draft model needs about 3.5 GB of memory. With many other programs open, Windows grew its page file until the disk was full, and the model could not load until memory was freed.

## Second and third passes (17 December 2026)

Both passes ran on a fresh database with the 600 samples, through Playwright in Chromium, as `admin`, `security_lead`, `account_agent` and a customer on a phone-sized screen. The first pass ran on the morning build and the second on the evening build that contains the Day 3 changes.

| Check | Result |
| --- | --- |
| Admin sign-in, queues and the routing page | The new default gate of 0.55 is in place. 115 of the 600 samples sat in Triage on the morning build, down from 180 on Day 2. On the final model, after the tester tickets joined training, the 1.0.0 release puts 92 there, matching ACCURACY.md |
| "bhai account hack ho gya … plz turant help kro" (Hinglish slang) | Security, urgent, shared with Account by rule, 15-minute SLA, "Replied on time" after the reply |
| "Files encrypted … note asking for bitcoin" (no word "ransomware") | Security, urgent |
| "keu amar account er control niye nise, password o change kore dise" (Banglish, sent from the default page) | Security, urgent by the incident rule. The receipt opened in Bangla with the "ticket received" line, and the time showed in Dhaka time with Bengali digits |
| "kisi ne mera account le liya, password badal diya" (a takeover without the word "hack") | Security, urgent by the incident rule |
| "ransomware se kaise bache? … abhi koi problem nahi hai" | General, not urgent: no false escalation |
| Banglish app crash and English GST invoice | Technical and Billing |
| Hindi double charge and Bangla password reset | Triage, because urgency was uncertain |
| `account_agent` on the shared Security ticket | Sees it under Shared with my teams, can only add internal notes, and gets 404 on a Billing ticket |
| Customer reply on the Hindi page | Agent reply visible, no staff-only details, and the ticket moves back to In progress |
| Unknown customer link with `?lang=hi` | Error page and page title in Hindi |
| Transfer form | Starts at "Choose an answer" and is required, so no routing correction is recorded by accident |
| Same ticket open in two tabs | The second, out-of-date save is refused with "Someone changed this ticket after you opened it" |
| Reports and `/docs` | Reports say dates are in UTC. API docs return 404 |

**Problems found and fixed the same day:**

1. Staff replies were labelled "Support agent" to customers in English but "team" in Hindi and Bangla. All three now say Support team.
2. Times were in UTC on customer pages. They now show in the reader's own time zone.
