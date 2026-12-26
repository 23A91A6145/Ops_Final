def dedupe_events(events):
    latest = {}
    for event in events:
        latest.pop(event['id'], None)
        latest[event['id']] = event
    return list(latest.values())
