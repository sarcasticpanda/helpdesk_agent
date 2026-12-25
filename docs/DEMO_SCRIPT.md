# Demo video script (5:00)

The brief asks for 5–8 minutes and the portal for 2–5 minutes, so the target is exactly 5:00. Record the browser at 1280×800 with the system zoom at 100%. Prepare the tabs and the sample messages before recording so no time is spent typing them.

## Before recording

1. Start from the release zip in an empty folder and keep the terminal open: `docker compose up -d --build --wait`.
2. Pull the draft model once before recording, so the demo doesn't wait on a download.
3. Get the staff passwords: `docker compose exec helpdesk cat /runtime/staff-setup.txt`.
4. Open three browser profiles or windows: the customer (public form), `admin`, and `security_lead`.
5. Keep the five messages below in a text file to paste.

| Form | Subject | Message |
| --- | --- | --- |
| Hinglish, urgent security | Account hack ho gaya | Mera account hack ho gaya hai, koi aur login karke password badal raha hai. Turant help karo. |
| Hindi, billing | एक ही ऑर्डर के दो बार पैसे कटे | मैंने एक ही ऑर्डर किया था लेकिन कार्ड से दो बार पैसे कट गए। कृपया अतिरिक्त राशि लौटाएँ। |
| Bangla, technical | অ্যাপ খুলছে না | আজ সকাল থেকে অ্যাপ খুললেই বন্ধ হয়ে যাচ্ছে। আমাদের দলের কাজ আটকে আছে। |
| Banglish, account | Password reset hocche na | Password reset link e click korle error dekhay, account e dhukte parchi na. |
| English, ambiguous | Question | Can someone call me back about this? |

## Shot list

| Time | Screen | What to show | What to say |
| --- | --- | --- | --- |
| 0:00–0:30 | Terminal and README | One command starts the app, then `/health` returns ok | "A helpdesk for Hindi, Bangla and English, including Hinglish and Banglish. It installs with one Docker command from the README, with 600 labelled sample tickets loaded." |
| 0:30–1:15 | Public form | Switch the form to Hindi, submit the Hinglish security message, then open the private customer link | "Customers write in any of the five forms. The ticket gets a number and a private link, with no account needed." |
| 1:15–2:00 | Staff queues as `security_lead` | The cards at the top count overdue and due-soon replies. Select **Take next ticket**: it opens the urgent hack ticket with its 15-minute timer. Point at the fact bar (Hinglish, Security incident, Urgent, model confidence) and the note that it is shared with Account by a rule | "Hacked accounts and ransomware go straight to Security as urgent, in every language. Take next ticket always picks the reply that is due first. Account is informed automatically." |
| 2:00–2:45 | Submit the Hindi, Bangla and Banglish tickets, then the admin queues | Hindi goes to Billing and Bangla to Technical. The Banglish password ticket and the vague English one go to Triage | "When the model isn't sure, or the message doesn't say what the problem is, the ticket goes to Triage, not to a wrong team." |
| 2:45–3:30 | Ticket page as `admin` | Open the Banglish ticket in Triage. **Transfer to another team** is already open: send it to Account with a reason, then open Reports: tickets by writing form and category, the team table, first reply times, routing accuracy, and **Download CSV** | "Agents correct mistakes with a reason. Every correction is kept in history and counted in the routing accuracy report." |
| 3:30–4:30 | Bangla ticket | Select **Show in English** under the message. Pick the Bangla saved reply "App keeps crashing" and select **Insert**, or **Generate draft**. Edit one sentence, choose "wait for the customer" next to **Send reply**, send, then open the customer link: the edited reply is there and the status is Waiting for customer | "Agents can read every message in English, and start from a saved reply or a draft in the customer's own language and script. The agent always edits and sends it. Nothing is sent automatically." |
| 4:30–5:00 | `docs/ACCURACY.md`, then the README | Language 100% on the sample set and on 150 fresh tickets written without seeing the training data. Then category and urgency, shown as they are | "Accuracy is measured on held-out and fresh tickets and published per language, with romanised writing shown separately. Thank you." |

## Rehearsal notes (18 December, release 1.0.0)

1. Every step was run on the installed 1.0.0 release. The Hinglish hack report reached Security as urgent with a 15-minute timer and was shared with Account. Hindi went to Billing, Bangla to Technical, and the Banglish password ticket to Triage, from where the transfer counted in Reports.
2. The rehearsal found that the vague English message went to Security. That was fixed the same night, and such messages now go to Triage.
3. With the local model, a Bangla draft takes 15–45 seconds, so start **Generate draft** and talk over the wait. With a hosted model configured (see the README), it takes a few seconds. If no model is reachable, the page says so and the reply can still be written and sent by hand, which is worth showing.

## Changes for release 1.1.0

The shot list above uses the 1.1.0 screens: the queue counts and **Take next ticket**, **Show in English**, saved replies, sending with a status, and the new Reports page. These steps have not been rehearsed on a recording yet. **Show in English** and **Generate draft** need the local model pulled or a hosted model configured; a saved reply works without any model.

## After recording

Check that the video plays in a private window from the Google Drive link, that it runs between 4:50 and 5:10, and that no password or personal email is visible in any frame.
