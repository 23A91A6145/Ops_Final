def parse_csv_line(line):
    rows = []
    current = []
    value = []
    quoted = False
    index = 0
    while index < len(line):
        char = line[index]
        if char == '"' and quoted and index + 1 < len(line) and line[index + 1] == '"':
            value.append('"')
            index += 2
            continue
        if char == '"':
            quoted = not quoted
        elif char == ',' and not quoted:
            current.append(''.join(value))
            value = []
        else:
            value.append(char)
        index += 1
    current.append(''.join(value))
    rows.append(current)
    return rows[0]
