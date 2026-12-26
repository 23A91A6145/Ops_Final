def group_by_parity(values):
    result = {'even': [], 'odd': []}
    for value in values:
        result['even' if value % 2 == 0 else 'odd'].append(value)
    return result
