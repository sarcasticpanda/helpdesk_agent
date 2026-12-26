# Teams, people, and cross-team work

Deskline organises staff the way a support department works. One owner runs the installation. Admins manage people and rules and can work every ticket. Each queue belongs to the team with the same name, and each team has leads and members. A ticket belongs to one team at a time. Other teams can have it **shared with** them or be asked to **approve** something before it is resolved.

This extends the assessment brief, which asks for agent logins, roles, and a reroute audit. Live email delivery stays out of scope, so every alert in this document is an in-app notification.

## Hierarchy

```mermaid
flowchart TD
    O[Owner<br/>the first admin, always an active admin] --> A[Admins<br/>people, rules, and every ticket]
    A --> T[Six teams<br/>Triage, Security, Billing, Technical, Account, General]
    T --> L[Team leads<br/>assign tickets and manage members]
    L --> M[Team members<br/>work the team queue]
```

- **Owner.** The first admin account. The owner can't be demoted or deactivated and is the only person who can add, change, or reset admins.
- **Admin.** Works every ticket without joining a team. Admins add agents, reset their passwords, deactivate them, change any team membership, appoint leads, and edit routing and share rules.
- **Team lead.** A role inside one team. A lead assigns that team's tickets to any member and adds or removes plain members of the team.
- **Team member.** Works tickets in the team's queue. A member can take an unassigned ticket or release their own.

A person can belong to several teams with a different role in each. The six teams match the six queues and are fixed in this release.

A new installation creates `admin`, the owner, with no team, and `agent`, a member of all six teams. When sample data loads, which is the default, it also creates `security_lead`, lead of Security, and `account_agent`, a member of Account. The [README](../README.md#staff-accounts) explains where to find their passwords. Because `agent` is in every team, it is always in the owning team and can't decide approvals. Use `security_lead` and `account_agent` to try cross-team work.

## Who can open a ticket

| Access | Who gets it | What it allows |
| --- | --- | --- |
| Work | Admins, and members of the team that owns the ticket's current queue | Everything on the ticket page: reply, draft, transfer, change status and labels, assign, share, request approval, and replace the customer link |
| Collaborate | Members of a team the ticket is shared with, or a team asked to approve it, unless that request was withdrawn | Read the whole ticket, including internal notes and history, add internal notes, and decide their team's approvals |
| None | Everyone else | The ticket page says *not found*, so the ticket's existence is not revealed |

Assignment alone does not grant access. Removing someone from a team, transferring the ticket to a team they are not in, or deactivating them clears the assignment.

## Permission matrix

On a ticket, *lead* and *member* mean a lead or member of the team that owns it. A *collaborator* has collaborate access.

| Ticket action | Admin | Lead | Member | Collaborator |
| --- | :---: | :---: | :---: | :---: |
| Read the ticket and add internal notes | ✓ | ✓ | ✓ | ✓ |
| Reply, draft, insert a saved reply, change status or labels, replace the customer link | ✓ | ✓ | ✓ | |
| Transfer, share with a team, or request an approval | ✓ | ✓ | ✓ | |
| Assign to any member of the owning team | ✓ | ✓ | Self only | |
| Approve or decline | If outside the owning team | | | Asked team only |
| Withdraw a pending approval | ✓ | Own request | Own request | |

Nobody can decide an approval they requested.

| People and settings | Owner | Admin | Team lead | Agent |
| --- | :---: | :---: | :---: | :---: |
| Read the People and teams directory | ✓ | ✓ | ✓ | ✓ |
| Add or remove plain members of a team | ✓ | ✓ | Own team | |
| Appoint or remove team leads | ✓ | ✓ | | |
| Add people, reset passwords, deactivate | ✓ | Agents only | | |
| Add, change, or reset admins | ✓ | | | |
| Edit routing rules, share rules, and the Triage threshold | ✓ | ✓ | | |
| Add, edit, or remove saved replies | ✓ | ✓ | | |
| Reports and CSV export | All tickets | All tickets | Tickets they can open | Tickets they can open |

## Cross-team work

### Assignment

Leads and admins assign a ticket to any active member of the owning team or return it to the queue. Leads can't demote or remove themselves; an admin changes leads. Removing or deactivating a team's last lead is allowed, and the People page warns that the team has no lead. Members can only take an unassigned ticket or release their own. The assignee is notified when someone else assigns them.

### Transfer

**Transfer to another team** in the ticket's Ownership box moves the ticket. The reason is required and is saved in the ticket history.

- Members of the receiving team get a notification.
- The previous team keeps read access through a share, unless it was Triage, whose job ends at routing.
- An assignee who is not in the receiving team is unassigned.
- A pending approval addressed to the receiving team is withdrawn, because a team can't approve its own ticket.
- A person who loses access by transferring is returned to their queues with a notice.

**Was the first route right?** decides whether the transfer also counts as a routing correction. People who work the ticket can also fix a wrong route without moving it, under **Correct the labels**, in its **Route review** part. See [Architecture](ARCHITECTURE.md#routing-flow).

### Sharing and share rules

Someone with work access can share a ticket with any other team and must give a reason. The team's members get collaborate access and a notification.

Admins can also add **share rules** on the Routing page. A rule matches any combination of language, category, and urgency, needs at least one condition, and names the team to share with. Rules run once at intake on the effective labels. A rule that names the owning team is skipped. The default rule shares every Security incident with the Account team, because a compromised account usually needs an access reset. Loading the sample tickets applies share rules but creates no notifications.

### Approvals

The owning team can ask another team to approve a step before the ticket is resolved, for example *Security asks Account to confirm the customer's identity was re-verified before access is restored*.

Approvals are optional. A ticket that one team can finish on its own never needs one, and most tickets never use it. Ask for an approval only when another team must confirm something it is responsible for before the case closes. For example, Billing might ask Security to confirm a large refund isn't fraud.

- Anyone with work access can ask any team except Triage and the owning team while the ticket is unresolved. Only one request per team can be pending.
- The asked team must have an active member outside the owning team, other than the requester, so that someone can decide.
- A decider must not be the requester, must not be in the owning team, and must be in the asked team or an admin.
- Approving takes an optional note. Declining requires a note.
- Only a **pending** approval blocks resolving. The Resolved status is disabled and the ticket says which team it is waiting for. A declined approval is a recorded outcome and does not block. The owning team decides what to do next and can send a new request.
- The requester or an admin can withdraw a pending request, even after the requester has left the owning team. If a team change, a transfer, or someone joining the owning team leaves nobody able to decide it, the request stays pending and the requester is notified, so nothing is approved by default.

```mermaid
stateDiagram-v2
    [*] --> Pending: Owning team requests approval
    Pending --> Approved: Asked team member approves
    Pending --> Declined: Asked team member declines with a note
    Pending --> Withdrawn: Requester or admin withdraws
    Approved --> [*]
    Declined --> [*]
    Withdrawn --> [*]
```

## Notifications

| Event | Who is notified |
| --- | --- |
| A new Urgent ticket arrives from the web form or JSON import | Members of the owning team |
| A ticket is transferred | Members of the receiving team |
| Someone assigns a ticket to another person | The assignee |
| A ticket is shared with a team, by hand or by a share rule | Members of that team |
| An approval is requested | Members of the asked team who are allowed to decide it |
| An approval is approved or declined | The requester and the assignee |
| A team change leaves nobody able to decide a pending approval | The requester |
| A customer follows up | The assignee, or the owning team's members when nobody is assigned |

The person who acted is never notified about their own action. Inactive people get none, and loading the sample tickets creates none. Notifications about a ticket the person can no longer open are hidden. Opening a ticket marks its notifications read. The navigation shows the unread count.

## Team-scoped views

- **Customer history** on the ticket page lists the customer's other tickets that the viewer can open, plus a count of the rest. Customer emails are not verified, so tickets in other teams are never listed.
- **JSON import** shows the reference and private customer link only for rows routed to a team the importer is in. Other rows show the receiving team.
- **Reports** and their CSV export cover only the tickets the viewer can open. Admins see every team; everyone else sees their own teams' tickets plus tickets shared with them. A team that appears only through shared tickets is marked "only tickets you can open", so its numbers are not read as the whole team's.

## People and passwords

Admins add people on **People**. A new account and a password reset each show a one-time temporary password, which is never stored in plain text. The person must choose a new password of at least 10 characters before they can open anything except **Account**. Changing a password signs out the person's other sessions. Deactivating someone ends their sessions, removes them from every team, and unassigns their tickets with a history entry on each. An admin re-adds teams after reactivating them. Nobody can deactivate their own account.

## Data model

```mermaid
erDiagram
    STAFF ||--o{ TEAM_MEMBER : belongs_to
    STAFF |o--o{ TICKET : assigned
    TICKET ||--o{ TICKET_SHARE : shared_with
    TICKET ||--o{ APPROVAL : needs
    STAFF ||--o{ APPROVAL : requests
    STAFF |o--o{ APPROVAL : decides
    STAFF ||--o{ NOTIFICATION : receives
    TICKET |o--o{ NOTIFICATION : about
```

| Table | Added in migration 002 |
| --- | --- |
| `staff` | `display_name`, `active`, `is_owner`, `must_change_password` |
| `team_members` | `user_id`, `team` (queue key), `role` (`lead` or `member`). One row per person per team |
| `tickets` | `assignee_id` |
| `ticket_shares` | `ticket_id`, `team`, `added_by` (empty for a share rule), `reason`, `created_at`. One row per shared team |
| `share_rules` | Optional `language`, `category`, and `urgency` conditions, the `team` to share with, and `enabled` |
| `approvals` | `ticket_id`, `team`, `requested_by`, `request`, `status` (`pending`, `approved`, `declined`, `withdrawn`), `decided_by`, `decision_note`, timestamps |
| `notifications` | `user_id`, `ticket_id`, `body`, `created_at`, `read_at` |

Migrations are numbered files in `migrations/`. They run in order on start, and SQLite's `user_version` records the last one applied. An existing 0.1.0 database upgrades on start: the first admin becomes the owner and existing agents join all six teams, so they keep the access they had. An upgraded database keeps its accounts and does not get `security_lead` or `account_agent`.

## Screens

| Screen | Path | What changed |
| --- | --- | --- |
| Queues | `/staff/queues` | The person's team queues, plus *Assigned to me*, *Unassigned*, *Shared with my teams*, and *Needs my approval* |
| Ticket | `/staff/tickets/{reference}` | Ownership, Approvals, Shared with, and Customer panels |
| Notifications | `/staff/notifications` | New. The latest 60 notifications, unread first, with **Mark all as read** |
| People and teams | `/staff/people` | New. Everyone reads the directory. Admins edit people. Leads and admins edit membership |
| Account | `/staff/account` | New. Shows the person's teams and changes their password |
| Routing | `/staff/routing` | Adds the share rules section for admins |
