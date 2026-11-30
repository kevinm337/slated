class PageSkipped(Exception):
    """The page must not or cannot be read; the message says why."""


class AlreadyFetched(PageSkipped):
    """One request per page per day has been used."""


class LLMError(Exception):
    """A model call gave no usable answer; the message says why."""
