"""Why an AI could not answer. Everything else in the app talks in these words, not in error numbers."""

from enum import StrEnum


class Reason(StrEnum):
    LIMIT = "limit"            # the free limit is over for now
    CREDIT = "credit"          # no money left on the account
    DOWN = "down"              # the provider is broken or too busy
    NETWORK = "network"        # we could not reach it
    TIMEOUT = "timeout"        # it took too long
    KEY = "key"                # the key was refused
    MODEL = "model"            # this model is not available any more
    EMPTY = "empty"            # it answered with nothing
    PAUSED = "paused"          # the user paused it
    TOO_LONG = "too_long"      # the chat is too long for this model
    OWN_LIMIT = "own_limit"    # a limit that the user set in this app
    BAD_REQUEST = "bad_request"  # the request itself is wrong


# If the message itself is the problem, asking another AI will not help.
_REQUEST_IS_WRONG = {Reason.TOO_LONG, Reason.BAD_REQUEST}


class ProviderError(Exception):
    """Holds only the reason. Never the provider's own text, because that can contain keys or messages."""

    def __init__(self, reason: Reason, retry_after: float | None = None):
        super().__init__(reason.value)
        self.reason = reason
        self.retry_after = retry_after

    @property
    def try_next_ai(self) -> bool:
        return self.reason not in _REQUEST_IS_WRONG
