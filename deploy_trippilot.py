"""
Deploy TripPilotStack using the CDK deploy role.
Run: python deploy_trippilot.py
"""
import subprocess, json, os, sys, time

REGION         = "us-west-2"
ACCOUNT        = "779252723544"
DEPLOY_ROLE    = f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-deploy-role-{ACCOUNT}-{REGION}"
EXEC_ROLE      = f"arn:aws:iam::{ACCOUNT}:role/cdk-hnb659fds-cfn-exec-role-{ACCOUNT}-{REGION}"
CDK_BUCKET     = f"cdk-hnb659fds-assets-{ACCOUNT}-{REGION}"
TEMPLATE_LOCAL = r"C:\Users\Sehmus\Desktop\aws-hackathon\future-vision-setup\TripPilotStack.json"
STACK_NAME     = "TripPilotStack"

base_env = {**os.environ, "AWS_PROFILE": "aws-hackathon", "AWS_DEFAULT_REGION": REGION}

def run(cmd, env=None, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True, env=env or base_env)
    if check and r.returncode != 0:
        print(f"ERROR: {r.stderr.strip()}")
        sys.exit(1)
    return r.stdout.strip()

# 1. Assume CDK deploy role
print(">> Assuming CDK deploy role...")
raw = run(["aws", "sts", "assume-role",
           "--role-arn", DEPLOY_ROLE,
           "--role-session-name", "TripPilotDeploy",
           "--region", REGION, "--output", "json"])
creds = json.loads(raw)["Credentials"]
env = {
    **base_env,
    "AWS_ACCESS_KEY_ID":     creds["AccessKeyId"],
    "AWS_SECRET_ACCESS_KEY": creds["SecretAccessKey"],
    "AWS_SESSION_TOKEN":     creds["SessionToken"],
}
env.pop("AWS_PROFILE", None)
ident = run(["aws", "sts", "get-caller-identity", "--query", "Arn", "--output", "text"], env=env)
print(f"   Identity: {ident}")

# 2. The template is small (< 51,200 bytes), so it goes inline with --template-body.
#    The deploy role cannot read the workshop assets bucket, so --template-url fails.
TEMPLATE_BODY = "file://" + TEMPLATE_LOCAL.replace("\\", "/")

# 3. Check existing stack
print(">> Checking stack...")
status_out = run(["aws", "cloudformation", "describe-stacks",
                  "--stack-name", STACK_NAME, "--region", REGION,
                  "--query", "Stacks[0].StackStatus", "--output", "text"],
                 env=env, check=False)
# A missing stack prints its ValidationError on stderr, leaving stdout empty.
status = status_out if status_out and "ValidationError" not in status_out else "NOT_FOUND"
print(f"   Stack status: {status}")

if status in ("UPDATE_COMPLETE",):
    print("   Stack already up to date — nothing to do.")
elif status in ("NOT_FOUND", "ROLLBACK_COMPLETE", "DELETE_COMPLETE"):
    if status == "ROLLBACK_COMPLETE":
        print("   Deleting rolled-back stack first...")
        run(["aws", "cloudformation", "delete-stack",
             "--stack-name", STACK_NAME, "--region", REGION], env=env)
        time.sleep(15)
    print(">> Creating stack...")
    run(["aws", "cloudformation", "create-stack",
         "--stack-name", STACK_NAME,
         "--template-body", TEMPLATE_BODY,
         "--capabilities", "CAPABILITY_IAM", "CAPABILITY_NAMED_IAM",
         "--role-arn", EXEC_ROLE,
         "--region", REGION], env=env)
    print("   Waiting for CREATE_COMPLETE (up to 5 min)...")
    for i in range(30):
        time.sleep(10)
        s = run(["aws", "cloudformation", "describe-stacks",
                 "--stack-name", STACK_NAME, "--region", REGION,
                 "--query", "Stacks[0].StackStatus", "--output", "text"], env=env, check=False)
        print(f"   [{i*10}s] {s}")
        if s == "CREATE_COMPLETE":
            break
        if "FAILED" in s or "ROLLBACK" in s:
            # Get failure reason
            events = run(["aws", "cloudformation", "describe-stack-events",
                          "--stack-name", STACK_NAME, "--region", REGION,
                          "--query", "StackEvents[?ResourceStatus=='CREATE_FAILED'].{R:LogicalResourceId,Reason:ResourceStatusReason}",
                          "--output", "json"], env=env, check=False)
            print(f"   FAILED. Events: {events}")
            sys.exit(1)
else:
    print(f"   Stack in state {status}, skipping.")

# 4. Show outputs
print("\n>> Stack outputs:")
outputs = run(["aws", "cloudformation", "describe-stacks",
               "--stack-name", STACK_NAME, "--region", REGION,
               "--query", "Stacks[0].Outputs[].{K:OutputKey,V:OutputValue}",
               "--output", "json"], env=env)
for o in json.loads(outputs):
    print(f"   {o['K']}: {o['V']}")

print("\nDone. Next: seed the tables with seed_trippilot.py")
