def paginate(items, page, size):
    start = (page - 1) * size
    return list(items[start:start + size])
