from urllib.parse import unquote_plus

def parse_query(text):
    result = {}
    for part in text.lstrip('?').split('&'):
        if not part:
            continue
        key, _, value = part.partition('=')
        result[unquote_plus(key)] = unquote_plus(value)
    return result
