"""TripPilot business logic, shared by the Lambda tools and the UI's mock mode.

Nothing in this package calls AWS. Data comes in as plain dicts or through the small interfaces in
store.py, so the same code runs in Lambda, in tests and on a laptop. Python 3.12 compatible (the Lambda
runtime).
"""
