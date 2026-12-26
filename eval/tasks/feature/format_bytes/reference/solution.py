def format_bytes(count):
    if count < 1024:
        return f'{count} B'
    for suffix, scale in (('GiB', 1024 ** 3), ('MiB', 1024 ** 2), ('KiB', 1024)):
        if count >= scale:
            return f'{count / scale:.1f} {suffix}'
