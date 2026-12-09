#!/usr/bin/env bash
export AWS_PROFILE=aws-hackathon
export MSYS_NO_PATHCONV=1
export BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-5-5
cd /c/Users/Sehmus/Desktop/aws-hackathon
bash setup.sh > /c/Users/Sehmus/Desktop/aws-hackathon/setup.log 2>&1
echo "EXIT:$?" >> /c/Users/Sehmus/Desktop/aws-hackathon/setup.log