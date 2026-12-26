def summarize_status(codes):
    ok = sum(1 for code in codes if 200 <= code < 300)
    return {'total': len(codes), 'ok': ok, 'failed': len(codes) - ok}
