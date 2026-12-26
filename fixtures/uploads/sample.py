def retry(attempt: int) -> int:
    return min(attempt + 1, 3)


def connect() -> str:
    return "retry-ready"
