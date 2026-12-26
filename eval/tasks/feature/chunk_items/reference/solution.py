def chunk_items(items, size):
    return [list(items[index:index + size]) for index in range(0, len(items), size)]
