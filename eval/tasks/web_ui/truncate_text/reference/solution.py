def truncate_text(text, limit):
    if len(text) <= limit:
        return text
    return text[:max(0, limit - 1)] + '…'
