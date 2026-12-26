from urllib.parse import urlencode

def build_query(params):
    return urlencode(sorted(params.items()))
