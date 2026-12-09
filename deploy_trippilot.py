import subprocess, json, os, sys

# Step 1: assume CDK deploy role
result = subprocess.run(
    ['aws','sts','assume-role',
     '--role-arn','arn:aws:iam::779252723544:role/cdk-hnb659fds-deploy-role-779252723544-us-west-2',
     '--role-session-name','TripPilotDeploy',
     '--region','us-west-2','--output','json'],
    capture_output=True, text=True,
    env={**os.environ, 'AWS_PROFILE':'aws-hackathon'}
)
creds = json.loads(result.stdout)['Credentials']
env = {
    **os.environ,
    'AWS_ACCESS_KEY_ID': creds['AccessKeyId'],
    'AWS_SECRET_ACCESS_KEY': creds['SecretAccessKey'],
    'AWS_SESSION_TOKEN': creds['SessionToken'],
    'AWS_DEFAULT_REGION': 'us-west-2',
}
env.pop('AWS_PROFILE', None)
print("Assumed role:", creds['AccessKeyId'])

# Step 2: upload template
r2 = subprocess.run(
    ['aws','s3','cp',
     r'C:\Users\Sehmus\Desktop\aws-hackathon\future-vision-setup\TripPilotStack.json',
     's3://cdk-hnb659fds-assets-779252723544-us-west-2/templates/TripPilotStack.json'],
    capture_output=True, text=True, env=env
)
print("Upload:", r2.stdout.strip() or r2.stderr.strip())

# Step 3: create stack
r3 = subprocess.run(
    ['aws','cloudformation','create-stack',
     '--region','us-west-2',
     '--stack-name','TripPilotStack',
     '--template-url','https://cdk-hnb659fds-assets-779252723544-us-west-2.s3.us-west-2.amazonaws.com/templates/TripPilotStack.json',
     '--capabilities','CAPABILITY_IAM','CAPABILITY_NAMED_IAM',
     '--role-arn','arn:aws:iam::779252723544:role/cdk-hnb659fds-cfn-exec-role-779252723544-us-west-2'],
    capture_output=True, text=True, env=env
)
print("CreateStack:", r3.stdout.strip() or r3.stderr.strip())
