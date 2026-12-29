
POSITION_ACTIONS = (
    "HOLD",
    "OVERWEIGHT",
    "UNDERWEIGHT",
    "PARTIAL_PROFIT",
    "CLOSE"
)

def validate_position_decision(d, positions):
    if not isinstance(d, dict):
        raise ValueError("Invalid decision")

    if set(d) != {"action", "tickets", "reason"}:
        raise ValueError("Invalid decision schema")

    action = d["action"]

    if action not in POSITION_ACTIONS:
        raise ValueError("Invalid action")

    if not isinstance(d["reason"], str) or not d["reason"].strip():
        raise ValueError("Missing reasoning")

    tickets = d["tickets"]

    if not isinstance(tickets, list):
        raise ValueError("Invalid tickets")

    if any(type(t) is not int for t in tickets):
        raise ValueError("Invalid ticket type")

    if len(tickets) != len(set(tickets)):
        raise ValueError("Duplicate tickets")

    owned = {
        p["ticket"]: p for p in positions
        if p.get("magic") == 260529
    }

    if any(t not in owned for t in tickets):
        raise ValueError("Unknown position")

    if action == "HOLD" and tickets:
        raise ValueError("HOLD cannot close positions")

    if action != "HOLD" and not tickets:
        raise ValueError("Missing target positions")

    if action == "PARTIAL_PROFIT":
        if any(owned[t]["profit"] <= 0 for t in tickets):
            raise ValueError("Position is not profitable")

    return d
