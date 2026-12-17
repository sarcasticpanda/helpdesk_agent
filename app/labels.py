"""The helpdesk's fixed vocabulary. Every module and template reads these from here.

Queue keys double as team keys. migrations/002_teams.sql repeats them in CHECK
constraints, and tests/test_invariants.py keeps the two in step.
"""

LANGUAGES = {"en": "English", "hi": "Hindi", "bn": "Bangla"}
SCRIPTS = {"latin": "Latin", "devanagari": "Devanagari", "bengali": "Bengali", "mixed": "Mixed", "unknown": "Uncertain"}
CATEGORIES = {"billing": "Billing", "technical": "Technical", "security": "Security incident", "account": "Account", "other": "Other"}
URGENCIES = {"normal": "Normal", "high": "High", "urgent": "Urgent"}
QUEUES = {"triage": "Triage", "security": "Security", "billing": "Billing", "technical": "Technical", "account": "Account", "general": "General"}
STATUSES = {"open": "Open", "in_progress": "In progress", "waiting": "Waiting for customer", "resolved": "Resolved"}
TEAM_ROLES = {"lead": "Lead", "member": "Member"}
APPROVAL_STATUSES = {"pending": "Pending", "approved": "Approved", "declined": "Declined", "withdrawn": "Withdrawn"}

# Editable ticket labels, in form order.
LABELS = {"language": LANGUAGES, "script": SCRIPTS, "category": CATEGORIES, "urgency": URGENCIES}
TEAMS = tuple(QUEUES)
