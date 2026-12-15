class NotFound(Exception):
    """The record does not exist, or the person may not know that it exists."""


class Forbidden(Exception):
    """The person may see the record but may not take this action."""
