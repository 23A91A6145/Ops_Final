def env_dict(lines):
    if isinstance(lines, str):
        lines = lines.splitlines()
    result = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#') or '=' not in stripped:
            continue
        key, value = stripped.split('=', 1)
        result[key] = value
    return result
