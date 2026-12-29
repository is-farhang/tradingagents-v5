
BROKER_OFFSET = 7200

def broker_utc(timestamp):
    return int(timestamp) - BROKER_OFFSET
