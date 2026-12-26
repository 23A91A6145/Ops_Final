def parse_duration(text):
    units = {'s': 1, 'm': 60, 'h': 3600}
    return int(text[:-1]) * units[text[-1]]
