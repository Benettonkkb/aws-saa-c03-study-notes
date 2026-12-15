#!/usr/bin/env bash
# Run from Git Bash. Creates resources only after interactive account confirmations.
set -euo pipefail
source "$(dirname "$0")/common.sh" "${1:?Supply the environment file}"
config="$(cd "$(dirname "$config")" && pwd)/$(basename "$config")"
base=infrastructure/cloudformation
for tool in aws docker python curl; do command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }; done
[[ "$(docker info --format '{{.OSType}}')" == linux ]] || { echo 'Start Docker Desktop with Linux containers.' >&2; exit 1; }
if [[ -x .venv/Scripts/python.exe ]]; then PYTHON=.venv/Scripts/python.exe; else PYTHON=python; fi
"$PYTHON" -c 'import boto3, flask' || { echo 'Install the project Python requirements first.' >&2; exit 1; }
"$PYTHON" "$base/scripts/lifecycle.py" preflight
if [[ "${SEED_DATA:-yes}" == yes ]]; then "$PYTHON" "$base/scripts/seed-data.py" --check-only; fi
if [[ "${ALLOWED_CIDR:-}" == AUTO ]]; then
  ip="$(curl --fail --silent --show-error --max-time 15 https://checkip.amazonaws.com | tr -d '\r\n')"
  "$PYTHON" -c 'import ipaddress,sys; ipaddress.IPv4Address(sys.argv[1])' "$ip"
  export ALLOWED_CIDR="$ip/32"
  # deploy.sh reloads config; supply detected CIDR through a temporary local config.
  temporary_config="$(mktemp)"
  trap 'rm -f -- "$temporary_config"' EXIT
  cp "$config" "$temporary_config"
  printf '\nALLOWED_CIDR=%s\n' "$ALLOWED_CIDR" >> "$temporary_config"
  config="$temporary_config"
fi
echo "Target account: $actual; region: $AWS_REGION; prefix: $STACK_PREFIX; access: ${ALLOWED_CIDR:?}"
for template in foundation application cicd; do
  aws cloudformation validate-template --template-body "file://$base/$template.json" --query Description --output text
done
bash "$base/scripts/deploy.sh" "$config" foundation
export QUESTIONS_TABLE="$(output "$STACK_PREFIX-foundation" QuestionsTable)"
export ANSWER_TABLE="$(output "$STACK_PREFIX-foundation" AnswersTable)"
if [[ "${SEED_DATA:-yes}" == yes ]]; then
  approve "import local quiz data into the NEW CloudFormation DynamoDB tables"
  "$PYTHON" "$base/scripts/seed-data.py"
fi
tag="${2:-cli-$(date -u +%Y%m%d%H%M%S)}"
echo "Bootstrap image tag: $tag"
bash "$base/scripts/deploy.sh" "$config" bootstrap "$tag"
bash "$base/scripts/deploy.sh" "$config" application "$tag"
bash "$base/scripts/deploy.sh" "$config" cicd no
echo "Application: $(output "$STACK_PREFIX-application" ApplicationUrl)"
if [[ "${SOURCE_PROVIDER:-CodeCommit}" == Connection ]]; then
  echo 'Next: capture the baseline and create the pipeline after the configured branch is available in GitHub.'
else
  echo 'Next: capture the baseline, seed the source repository, then create the pipeline with deploy.sh CONFIG cicd yes.'
fi
