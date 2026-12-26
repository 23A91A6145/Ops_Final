def parse_semver(text):
    major, minor, patch = text.split('.')
    return int(major), int(minor), int(patch)
