"""
Seeds the TripPilot DynamoDB tables from the extracted JSON files.
Run: python seed_trippilot.py
"""
import json, boto3, os
from decimal import Decimal

REGION = "us-west-2"
os.environ["AWS_PROFILE"] = "aws-hackathon"

session = boto3.Session(profile_name="aws-hackathon", region_name=REGION)
ddb = session.resource("dynamodb")
ssm = session.client("ssm")

BASE = r"C:\Users\Sehmus\Desktop\aws-hackathon\future-vision-setup\trippilot-extracted"

def _ddb_safe(obj):
    """Recursively convert floats/ints to Decimal for DynamoDB."""
    if isinstance(obj, dict):
        return {k: _ddb_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_ddb_safe(v) for v in obj]
    if isinstance(obj, bool):
        return obj  # bool before int check — bool is a subclass of int
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, int):
        return Decimal(str(obj))
    return obj

def seed_table(param_path, json_file, key_name):
    table_name = ssm.get_parameter(Name=param_path)["Parameter"]["Value"]
    table = ddb.Table(table_name)

    # Check current count
    count = table.scan(Select="COUNT")["Count"]
    print(f"  {table_name}: {count} items currently")

    with open(os.path.join(BASE, json_file)) as f:
        items = json.load(f)

    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=_ddb_safe(item))

    final = table.scan(Select="COUNT")["Count"]
    print(f"  {table_name}: {final} items after seeding ({len(items)} written)")

print(">> Seeding flights...")
seed_table("/app/workshop/trippilot/flights-table", "flights.json", "flight_id")

print(">> Seeding hotels...")
seed_table("/app/workshop/trippilot/hotels-table", "hotels.json", "hotel_id")

print(">> Seeding travelers...")
seed_table("/app/workshop/trippilot/travelers-table", "travelers.json", "traveler_id")

print(">> Bookings table (starts empty — no seeding needed)")
table_name = ssm.get_parameter(Name="/app/workshop/trippilot/bookings-table")["Parameter"]["Value"]
count = ddb.Table(table_name).scan(Select="COUNT")["Count"]
print(f"  {table_name}: {count} items (correct — bookings written by agent only)")

print("\nDone. All TripPilot tables seeded.")
