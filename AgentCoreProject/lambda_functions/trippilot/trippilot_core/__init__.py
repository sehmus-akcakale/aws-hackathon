"""TripPilot domain logic: pure functions over plain dicts, plus a small repository layer.

Everything except repo.DynamoRepo runs without AWS, so the rules are unit-tested locally.
"""
