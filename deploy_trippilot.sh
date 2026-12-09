#!/usr/bin/env bash
set -euo pipefail
export AWS_PROFILE=aws-hackathon
export MSYS_NO_PATHCONV=1
export AWS_DEFAULT_REGION=us-west-2

echo ">> Assuming CDK deploy role..."
CREDS_JSON=$(aws sts assume-role \
  --role-arn arn:aws:iam::779252723544:role/cdk-hnb659fds-deploy-role-779252723544-us-west-2 \
  --role-session-name TripPilotDeploy \
  --region us-west-2 --output json)

export AWS_ACCESS_KEY_ID=$(echo "$CREDS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['Credentials']['AccessKeyId'])")
export AWS_SECRET_ACCESS_KEY=$(echo "$CREDS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['Credentials']['SecretAccessKey'])")
export AWS_SESSION_TOKEN=$(echo "$CREDS_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['Credentials']['SessionToken'])")
unset AWS_PROFILE
echo "   Identity: $(aws sts get-caller-identity --query Arn --output text)"

echo ">> Uploading template to CDK assets bucket..."
aws s3 cp /c/Users/Sehmus/Desktop/aws-hackathon/future-vision-setup/TripPilotStack.json \
  s3://cdk-hnb659fds-assets-779252723544-us-west-2/templates/TripPilotStack.json

echo ">> Checking stack status..."
STATUS=$(aws cloudformation describe-stacks --stack-name TripPilotStack \
  --query "Stacks[0].StackStatus" --output text 2>/dev/null || echo "NOT_FOUND")
echo "   Current status: $STATUS"

if [ "$STATUS" = "NOT_FOUND" ] || [ "$STATUS" = "ROLLBACK_COMPLETE" ]; then
  [ "$STATUS" = "ROLLBACK_COMPLETE" ] && aws cloudformation delete-stack --stack-name TripPilotStack && sleep 10
  echo ">> Creating TripPilotStack..."
  aws cloudformation create-stack \
    --stack-name TripPilotStack \
    --template-url https://cdk-hnb659fds-assets-779252723544-us-west-2.s3.us-west-2.amazonaws.com/templates/TripPilotStack.json \
    --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM \
    --role-arn arn:aws:iam::779252723544:role/cdk-hnb659fds-cfn-exec-role-779252723544-us-west-2
  echo ">> Waiting for stack to complete (this takes ~2-3 mins)..."
  aws cloudformation wait stack-create-complete --stack-name TripPilotStack
  echo ">> Stack created successfully."
elif [ "$STATUS" = "CREATE_COMPLETE" ] || [ "$STATUS" = "UPDATE_COMPLETE" ]; then
  echo "   Stack already exists. Done."
else
  echo "   Stack in unexpected state: $STATUS"
  exit 1
fi

echo ">> Stack outputs:"
aws cloudformation describe-stacks --stack-name TripPilotStack \
  --query "Stacks[0].Outputs[].{Key:OutputKey,Value:OutputValue}" --output table
