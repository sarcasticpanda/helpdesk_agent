-- Rules the database enforces on its own, under the application's checks.
-- The application validates first and shows a friendly message. These triggers
-- make sure no code path, script, or race can store a state that breaks them.

-- A ticket can't be resolved while another team's approval is pending.
CREATE TRIGGER tickets_resolve_needs_no_pending_approval
BEFORE UPDATE OF status ON tickets
WHEN NEW.status = 'resolved' AND OLD.status != 'resolved'
    AND EXISTS (SELECT 1 FROM approvals WHERE ticket_id = NEW.id AND status = 'pending')
BEGIN
    SELECT RAISE(ABORT, 'invariant: a ticket with a pending approval cannot be resolved');
END;

-- An assignee is always an active member of the team that owns the ticket.
CREATE TRIGGER tickets_assignee_in_owning_team
BEFORE UPDATE OF assignee_id, queue ON tickets
WHEN NEW.assignee_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM team_members m JOIN staff s ON s.id = m.user_id
    WHERE m.user_id = NEW.assignee_id AND m.team = NEW.queue AND s.active = 1
)
BEGIN
    SELECT RAISE(ABORT, 'invariant: the assignee must be an active member of the owning team');
END;

-- Approval requests go to another team (never Triage) on a ticket that is still open.
CREATE TRIGGER approvals_target_another_team
BEFORE INSERT ON approvals
WHEN NEW.status != 'pending' OR NEW.team = 'triage'
    OR NEW.team = (SELECT queue FROM tickets WHERE id = NEW.ticket_id)
    OR (SELECT status FROM tickets WHERE id = NEW.ticket_id) = 'resolved'
BEGIN
    SELECT RAISE(ABORT, 'invariant: approvals go to another team on an unresolved ticket');
END;

-- At most one pending request per ticket and team.
CREATE UNIQUE INDEX approvals_one_pending ON approvals(ticket_id, team) WHERE status = 'pending';

-- A request is decided once, and never by the person who asked.
CREATE TRIGGER approvals_decided_once
BEFORE UPDATE OF status ON approvals
WHEN OLD.status != 'pending'
BEGIN
    SELECT RAISE(ABORT, 'invariant: an approval request is decided only once');
END;

CREATE TRIGGER approvals_second_person
BEFORE UPDATE OF status ON approvals
WHEN NEW.status IN ('approved', 'declined') AND NEW.decided_by = OLD.requested_by
BEGIN
    SELECT RAISE(ABORT, 'invariant: the requester cannot decide their own approval');
END;

-- The owner always stays an active admin, and ownership can't be handed out by editing rows.
CREATE TRIGGER staff_owner_stays_active_admin
BEFORE UPDATE OF role, active, is_owner ON staff
WHEN OLD.is_owner = 1 AND (NEW.role != 'admin' OR NEW.active != 1 OR NEW.is_owner != 1)
BEGIN
    SELECT RAISE(ABORT, 'invariant: the owner always stays an active admin');
END;

-- Only active people join teams.
CREATE TRIGGER team_members_active_only
BEFORE INSERT ON team_members
WHEN (SELECT active FROM staff WHERE id = NEW.user_id) IS NOT 1
BEGIN
    SELECT RAISE(ABORT, 'invariant: only active staff can join a team');
END;
