# AWS environment

Everything here was checked against the live workshop account on 2026-12-09.

## Account

| Item | Value |
| - | - |
| Account | `739233121267` |
| Role | `WSParticipantRole/Participant` (temporary workshop session credentials) |
| Region | `us-west-2` |
| CloudFormation stacks already deployed | `SharedFoundationStack`, `CDKToolkit`, `AllTracksStack` |

## Connecting from an Emirates laptop

Two things break the AWS CLI out of the box.

### 1. The credentials file format

The workshop console gives you shell `export` lines. If you paste them into `~/.aws/credentials` under a `[profile]` header, the CLI ignores them and reports `Unable to locate credentials`. For this session we load them into the shell instead:

```zsh
eval "$(grep '^export AWS_' ~/.aws/credentials)"
```

The session token expires. When it does, paste the new values from the workshop console into the same file and run the line above again.

For a permanent setup, use the CLI's own format instead:

```ini
[AWSAIHack]
aws_access_key_id = ...
aws_secret_access_key = ...
aws_session_token = ...
region = us-west-2
```

### 2. TLS interception by Zscaler

The Emirates network routes HTTPS through Zscaler (`zscaler.emirates.com`), which re-signs certificates with the corporate `Emirates ROOT-CA`. The AWS CLI doesn't trust that CA, so every call fails with `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain`.

The fix is a CA bundle that contains the macOS system roots plus the Emirates root:

```zsh
B=/tmp/aws-ca-bundle.pem
security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain > "$B"
echo | openssl s_client -connect sts.us-west-2.amazonaws.com:443 -servername sts.us-west-2.amazonaws.com -showcerts 2>/dev/null \
  | awk '/BEGIN CERT/{n++} n==3,/END CERT/' >> "$B"
export AWS_CA_BUNDLE="$B"
```

The `awk` step keeps the third certificate in the chain Zscaler presents, which is `Emirates ROOT-CA`. Python tools such as boto3, Strands and Streamlit may need the same bundle through `REQUESTS_CA_BUNDLE` or `SSL_CERT_FILE`.

### Check the connection

```zsh
aws sts get-caller-identity --region us-west-2 --no-cli-pager
```

## Parameter Store

All resource names live under `/app/workshop/trippilot`:

| Parameter | Value |
| - | - |
| `/app/workshop/trippilot/flights-table` | `workshop-trippilot-flights` |
| `/app/workshop/trippilot/hotels-table` | `workshop-trippilot-hotels` |
| `/app/workshop/trippilot/travelers-table` | `workshop-trippilot-travelers` |
| `/app/workshop/trippilot/bookings-table` | `workshop-trippilot-bookings` |
| `/app/workshop/trippilot/knowledge-base-id` | `WZIL6GVE09` |
| `/app/workshop/trippilot/data-source-id` | `E61JL4GAR2` |

## DynamoDB tables

Each table has a single partition key and no secondary indexes, so every lookup other than by ID is a `scan` with a filter.

| Table | Partition key | Items |
| - | - | - |
| `workshop-trippilot-flights` | `flight_id` | 45 |
| `workshop-trippilot-hotels` | `hotel_id` | 44 |
| `workshop-trippilot-travelers` | `traveler_id` | 4 |
| `workshop-trippilot-bookings` | `booking_id` | 0 (empty) |

The fields and the data itself are described in [data-and-policies.md](data-and-policies.md).

## Bedrock Knowledge Base

| Item | Value |
| - | - |
| Name | `workshop-trippilot-kb` (`WZIL6GVE09`), status ACTIVE |
| Data source | `workshop-trippilot-kb-datasource` (`E61JL4GAR2`), status AVAILABLE |
| Embedding model | `amazon.titan-embed-text-v2:0` |
| Vector store | S3 Vectors |
| Source bucket | `s3://workshop-trippilot-kb-739233121267-us-west-2/` |

Documents in the bucket:

- `corporate-travel-policy.md`
- `fare-rules-and-baggage.md`
- `hotel-cancellation-policies.md`
- `disruption-and-rebooking.md`
- `travel-documents-and-entry.md` (not read yet)

## Target architecture

From `trippilot-architecture.drawio`:

- **Client:** Streamlit web UI on a laptop, or `agentcore invoke`. It calls `InvokeAgentRuntime` (SigV4) with the prompt, `actor_id` and `session_id`.
- **Agent:** `TripPilotAgent`, a Strands agent on Amazon Bedrock AgentCore Runtime, using Claude Sonnet 5.5 through the Converse API.
- **Tools:** AgentCore Gateway (MCP, Custom JWT from Cognito `workshop-gateway-auth`) in front of the Lambda function `workshop-trippilot-tools`, which reads and writes the DynamoDB tables.
- **Knowledge:** Bedrock Knowledge Base retrieve, exposed as `search_travel_policies`.
- **Also used:** AgentCore Memory (user preferences), AgentCore Identity (Gateway OAuth2 credential), Bedrock Guardrails (baseline, to extend), CloudWatch and X-Ray, Parameter Store for resource names.
- **Deployment:** AgentCore CLI 1.6, using either the quick-start `setup.sh` or the do-it-yourself path.

What exists today: the DynamoDB tables, Parameter Store entries and Knowledge Base. The Lambda function `workshop-trippilot-tools` does not exist yet. We deploy it.

## CLI commands we have used

Run the credential and CA bundle setup above first.

```zsh
# List the parameters
aws ssm get-parameters-by-path --region us-west-2 --path /app/workshop/trippilot --recursive \
  --query "Parameters[].Name" --output table --no-cli-pager

# DXB → LHR flights
T=$(aws ssm get-parameter --region us-west-2 --name /app/workshop/trippilot/flights-table --query Parameter.Value --output text --no-cli-pager)
aws dynamodb scan --region us-west-2 --table-name "$T" --no-cli-pager \
  --filter-expression "origin = :o AND destination = :d" \
  --expression-attribute-values '{":o":{"S":"DXB"},":d":{"S":"LHR"}}' \
  --query "sort_by(Items, &depart_time.S)[].{Flight:flight_number.S, Depart:depart_time.S, Days:days.S, Currency:currency.S, EconomyFare:cabins.M.economy.M.fare.N, Refundable:cabins.M.economy.M.refundable.BOOL}" \
  --output table

# London hotels
H=$(aws ssm get-parameter --region us-west-2 --name /app/workshop/trippilot/hotels-table --query Parameter.Value --output text --no-cli-pager)
aws dynamodb scan --region us-west-2 --table-name "$H" --no-cli-pager \
  --filter-expression "city_code = :c" --expression-attribute-values '{":c":{"S":"LON"}}' \
  --query "sort_by(Items, &hotel_id.S)[].{Id:hotel_id.S, Name:name.S, Area:area.S, NightlyRate:nightly_rate.N, Currency:currency.S, FreeCancelDays:free_cancel_days.N}" \
  --output table

# All travellers
TR=$(aws ssm get-parameter --region us-west-2 --name /app/workshop/trippilot/travelers-table --query Parameter.Value --output text --no-cli-pager)
aws dynamodb scan --region us-west-2 --table-name "$TR" --no-cli-pager \
  --query "sort_by(Items, &traveler_id.S)[].{Id:traveler_id.S, Name:name.S, HomeAirport:home_airport.S, PreferredCurrency:preferred_currency.S, CabinPolicy:cabin_policy.S, HotelCapPerNight:hotel_cap_per_night.N}" \
  --output table

# Knowledge Base retrieve
KB=$(aws ssm get-parameter --region us-west-2 --name /app/workshop/trippilot/knowledge-base-id --query Parameter.Value --output text --no-cli-pager)
aws bedrock-agent-runtime retrieve --region us-west-2 --knowledge-base-id "$KB" --no-cli-pager \
  --retrieval-query '{"text":"What happens to a non-refundable fare when the traveler cancels?"}' \
  --retrieval-configuration '{"vectorSearchConfiguration":{"numberOfResults":4}}' \
  --query "retrievalResults[].{score:score, source:location.s3Location.uri, text:content.text}" --output json
```
