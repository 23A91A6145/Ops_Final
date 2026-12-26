def bump_patch(text):
    core = text.split('-', 1)[0]
    major, minor, patch = core.split('.')
    return f'{int(major)}.{int(minor)}.{int(patch) + 1}'
