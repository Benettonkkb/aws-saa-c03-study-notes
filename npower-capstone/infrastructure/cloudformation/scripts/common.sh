#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$root"
config="${1:?Supply a trusted local environment file}"
[[ -f "$config" ]] || { echo "Environment file not found" >&2; exit 1; }
set -a; source "$config"; set +a
: "${AWS_PROFILE:?}" "${AWS_REGION:?}" "${EXPECTED_ACCOUNT_ID:?}" "${STACK_PREFIX:?}"
[[ "$EXPECTED_ACCOUNT_ID" =~ ^[0-9]{12}$ && "$STACK_PREFIX" =~ ^[a-zA-Z][a-zA-Z0-9-]{0,80}$ ]] || exit 1
export AWS_DEFAULT_REGION="$AWS_REGION" AWS_PAGER="" MSYS_NO_PATHCONV=1
actual="$(aws sts get-caller-identity --query Account --output text)"
[[ "$actual" == "$EXPECTED_ACCOUNT_ID" ]] || { echo "Wrong AWS account: $actual" >&2; exit 1; }
output() { aws cloudformation describe-stacks --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" --output text; }
approve() { local answer; read -r -p "Type $EXPECTED_ACCOUNT_ID to $1: " answer; [[ "$answer" == "$EXPECTED_ACCOUNT_ID" ]]; }
