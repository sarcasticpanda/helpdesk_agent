class Invalid(ValueError):
    """A request a person can fix: shown to them as a form error. Raised by domain code only."""


class NotFound(Exception):
    """The record does not exist, or the person may not know that it exists."""


class Forbidden(Exception):
    """The person may see the record but may not take this action."""
