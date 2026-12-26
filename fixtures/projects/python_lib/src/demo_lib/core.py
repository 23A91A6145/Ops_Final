"""Retry helpers for the demo library."""

MAX_ATTEMPTS = 3


class Client:
    """A tiny client with a retry counter."""

    def __init__(self) -> None:
        self.attempts = 0

    def retry(self) -> int:
        """Increment and return the retry count."""
        self.attempts += 1
        return min(self.attempts, MAX_ATTEMPTS)


def retry() -> int:
    """Return the first retry attempt."""
    return Client().retry()
