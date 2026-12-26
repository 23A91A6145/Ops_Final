def rotate_left(values, count):
    if not values:
        return []
    offset = count % len(values)
    return list(values[offset:]) + list(values[:offset])
