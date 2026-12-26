def top_k(items, key, k):
    return sorted(items, key=key, reverse=True)[:max(0, k)]
