"""
Creates the TripPilot Knowledge Base in Bedrock and uploads the policy documents.
Run: python create_trippilot_kb.py
"""
import boto3, json, os, time, sys

REGION  = "us-west-2"
ACCOUNT = "779252723544"
KB_BUCKET = f"workshop-trippilot-kb-{ACCOUNT}-{REGION}"
DOCS_DIR  = r"C:\Users\Sehmus\Desktop\aws-hackathon\future-vision-setup\trippilot-extracted"
DOCS = [
    "corporate-travel-policy.md",
    "disruption-and-rebooking.md",
    "fare-rules-and-baggage.md",
    "hotel-cancellation-policies.md",
    "travel-documents-and-entry.md",
]

session = boto3.Session(profile_name="aws-hackathon", region_name=REGION)
s3      = session.client("s3")
bedrock = session.client("bedrock-agent")
ssm     = session.client("ssm")
iam     = session.client("iam")

# ── 1. S3 bucket ──────────────────────────────────────────────────────────────
print(f">> 1. Ensuring S3 bucket: {KB_BUCKET}")
try:
    s3.head_bucket(Bucket=KB_BUCKET)
    print("   Already exists.")
except:
    s3.create_bucket(Bucket=KB_BUCKET,
                     CreateBucketConfiguration={"LocationConstraint": REGION})
    s3.put_public_access_block(
        Bucket=KB_BUCKET,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
        }
    )
    print("   Created.")

print(">> 2. Uploading KB documents...")
for doc in DOCS:
    path = os.path.join(DOCS_DIR, doc)
    s3.upload_file(path, KB_BUCKET, f"docs/{doc}",
                   ExtraArgs={"ContentType": "text/markdown"})
    print(f"   Uploaded: {doc}")

# ── 3. IAM role for Bedrock to read the bucket ────────────────────────────────
print(">> 3. Ensuring IAM role: workshop-trippilot-kb-role")
ROLE_NAME   = "workshop-trippilot-kb-role"
BOUNDARY    = f"arn:aws:iam::{ACCOUNT}:policy/workshop-permissions-boundary"
TRUST_POLICY = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": {"Service": "bedrock.amazonaws.com"},
        "Action": "sts:AssumeRole",
        "Condition": {
            "StringEquals": {"aws:SourceAccount": ACCOUNT},
            "ArnLike": {"aws:SourceArn": f"arn:aws:bedrock:{REGION}:{ACCOUNT}:knowledge-base/*"}
        }
    }]
})
INLINE_POLICY = json.dumps({
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": ["s3:GetObject", "s3:ListBucket"],
            "Resource": [
                f"arn:aws:s3:::{KB_BUCKET}",
                f"arn:aws:s3:::{KB_BUCKET}/*"
            ]
        },
        {
            "Effect": "Allow",
            "Action": ["bedrock:InvokeModel"],
            "Resource": f"arn:aws:bedrock:{REGION}::foundation-model/amazon.titan-embed-text-v2:0"
        }
    ]
})

try:
    role = iam.get_role(RoleName=ROLE_NAME)["Role"]
    ROLE_ARN = role["Arn"]
    print(f"   Role exists: {ROLE_ARN}")
except iam.exceptions.NoSuchEntityException:
    role = iam.create_role(
        RoleName=ROLE_NAME,
        AssumeRolePolicyDocument=TRUST_POLICY,
        PermissionsBoundary=BOUNDARY,
    )
    ROLE_ARN = role["Role"]["Arn"]
    print(f"   Created role: {ROLE_ARN}")

iam.put_role_policy(
    RoleName=ROLE_NAME,
    PolicyName="trippilot-kb-access",
    PolicyDocument=INLINE_POLICY
)
print("   Inline policy updated.")
time.sleep(10)  # let IAM propagate

# ── 4. Knowledge Base ──────────────────────────────────────────────────────────
print(">> 4. Checking for existing TripPilot KB...")
existing = [kb for kb in bedrock.list_knowledge_bases()["knowledgeBaseSummaries"]
            if kb["name"] == "workshop-trippilot-kb"]

if existing:
    KB_ID = existing[0]["knowledgeBaseId"]
    print(f"   Already exists: {KB_ID}")
else:
    print("   Creating Knowledge Base...")
    kb = bedrock.create_knowledge_base(
        name="workshop-trippilot-kb",
        description="TripPilot: fare rules, hotel cancellation, travel policy, travel documents, disruption",
        roleArn=ROLE_ARN,
        knowledgeBaseConfiguration={
            "type": "VECTOR",
            "vectorKnowledgeBaseConfiguration": {
                "embeddingModelArn": f"arn:aws:bedrock:{REGION}::foundation-model/amazon.titan-embed-text-v2:0"
            }
        },
        storageConfiguration={
            "type": "OPENSEARCH_SERVERLESS",
            "opensearchServerlessConfiguration": {
                "collectionArn": f"arn:aws:aoss:{REGION}:{ACCOUNT}:collection/workshop-trippilot-kb",
                "vectorIndexName": "workshop-trippilot-kb-index",
                "fieldMapping": {
                    "vectorField": "embedding",
                    "textField": "text",
                    "metadataField": "metadata"
                }
            }
        }
    )
    KB_ID = kb["knowledgeBase"]["knowledgeBaseId"]
    print(f"   Created KB: {KB_ID}")
    # wait for ACTIVE
    for _ in range(20):
        time.sleep(10)
        status = bedrock.get_knowledge_base(knowledgeBaseId=KB_ID)["knowledgeBase"]["status"]
        print(f"   Status: {status}")
        if status == "ACTIVE":
            break

# ── 5. Data Source ─────────────────────────────────────────────────────────────
print(">> 5. Checking data source...")
ds_list = bedrock.list_data_sources(knowledgeBaseId=KB_ID)["dataSourceSummaries"]
if ds_list:
    DS_ID = ds_list[0]["dataSourceId"]
    print(f"   Already exists: {DS_ID}")
else:
    print("   Creating data source...")
    ds = bedrock.create_data_source(
        knowledgeBaseId=KB_ID,
        name="trippilot-docs",
        dataSourceConfiguration={
            "type": "S3",
            "s3Configuration": {
                "bucketArn": f"arn:aws:s3:::{KB_BUCKET}",
                "inclusionPrefixes": ["docs/"]
            }
        },
        vectorIngestionConfiguration={
            "chunkingConfiguration": {
                "chunkingStrategy": "FIXED_SIZE",
                "fixedSizeChunkingConfiguration": {
                    "maxTokens": 300,
                    "overlapPercentage": 20
                }
            }
        }
    )
    DS_ID = ds["dataSource"]["dataSourceId"]
    print(f"   Created data source: {DS_ID}")

# ── 6. Start ingestion job ─────────────────────────────────────────────────────
print(">> 6. Starting ingestion job...")
job = bedrock.start_ingestion_job(knowledgeBaseId=KB_ID, dataSourceId=DS_ID)
JOB_ID = job["ingestionJob"]["ingestionJobId"]
print(f"   Job ID: {JOB_ID}")
for _ in range(30):
    time.sleep(10)
    j = bedrock.get_ingestion_job(knowledgeBaseId=KB_ID, dataSourceId=DS_ID, ingestionJobId=JOB_ID)
    jstatus = j["ingestionJob"]["status"]
    stats   = j["ingestionJob"].get("statistics", {})
    print(f"   Status: {jstatus}  {stats}")
    if jstatus in ("COMPLETE", "FAILED"):
        break

# ── 7. Write SSM parameters ────────────────────────────────────────────────────
print(">> 7. Writing SSM parameters...")
# Note: participant role doesn't have ssm:PutParameter — check if they already exist
# They were added by TripPilotStack CFN — just verify
for name, value in [
    ("/app/workshop/trippilot/knowledge-base-id", KB_ID),
    ("/app/workshop/trippilot/data-source-id", DS_ID),
]:
    try:
        existing_val = ssm.get_parameter(Name=name)["Parameter"]["Value"]
        if existing_val == value:
            print(f"   {name} = {value}  (already set)")
        else:
            print(f"   WARNING: {name} = {existing_val} (expected {value})")
    except ssm.exceptions.ParameterNotFound:
        print(f"   MISSING: {name} = {value}")
        print(f"   NOTE: Run this in AWS Console SSM or via admin:")
        print(f"         aws ssm put-parameter --name '{name}' --value '{value}' --type String --overwrite")

print(f"\nSummary:")
print(f"  KB ID:          {KB_ID}")
print(f"  DS ID:          {DS_ID}")
print(f"  KB Bucket:      {KB_BUCKET}")
print(f"  Ingestion job:  {jstatus}")
