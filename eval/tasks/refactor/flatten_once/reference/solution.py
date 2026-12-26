def flatten_once(items):
    result = []
    for item in items:
        result.extend(item if isinstance(item, list) else [item])
    return result
