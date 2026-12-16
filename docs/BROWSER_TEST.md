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

1. Hinglish and Banglish drafts are sometimes in English, and one Bangla draft called the crash "a common problem for many users", which the thread did not say. Agents edit every draft before sending, and a native speaker still needs to review 20 drafts.
2. The draft model needs about 3.5 GB of memory. With many other programs open, Windows grew its page file until the disk was full, and the model could not load until memory was freed.
