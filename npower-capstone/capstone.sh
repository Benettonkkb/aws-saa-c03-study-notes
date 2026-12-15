#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

base=infrastructure/cloudformation
config="${CAPSTONE_CONFIG:-$base/parameters/personal.env}"
config_name="$(basename "$config" .env)"
pause_state="${CAPSTONE_PAUSE_STATE:-evidence/$config_name/paused-capacity.json}"

usage() {
    cat <<'HELP'
Usage: bash capstone.sh COMMAND

Team commands
  prepare    Install the local Python dependencies
  check      Run the project checks without AWS

Personal AWS commands
  configure  Create a local config from the example
  setup      Create the AWS resources and deploy the app
  snapshot   Record the running app before a pipeline release
  pipeline   Create the GitHub deployment pipeline
  verify     Verify a completed pipeline release
  pause      Scale the three ECS services to zero
  resume     Restore the saved ECS capacity
  cleanup    Permanently delete the capstone AWS resources
HELP
}

ensure_python() {
    local_python=.venv/bin/python
    if [[ -x .venv/Scripts/python.exe ]]; then
        local_python=.venv/Scripts/python.exe
    fi

    if [[ ! -x "$local_python" ]]; then
        echo 'Creating the local Python environment...'
        if command -v py >/dev/null 2>&1; then
            py -3.12 -m venv .venv
            local_python=.venv/Scripts/python.exe
        elif command -v python3 >/dev/null 2>&1; then
            python3 -m venv .venv
            if [[ -x .venv/Scripts/python.exe ]]; then
                local_python=.venv/Scripts/python.exe
            fi
        else
            echo 'Install Python 3.12, reopen Git Bash, and retry.' >&2
            exit 1
        fi
    fi

    if ! "$local_python" -c 'import boto3, flask' >/dev/null 2>&1; then
        echo 'Installing the project Python dependencies...'
        "$local_python" -m pip install -r scoring-api/requirements.txt
        "$local_python" -c 'import boto3, flask'
    fi
}

case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    prepare)
        ensure_python
        echo 'Setup complete. Run bash capstone.sh check next.'
        exit 0
        ;;
    check)
        ensure_python
        "$local_python" "$base/tests/validate_structure.py"
        "$local_python" "$base/tests/test_contracts.py"
        "$local_python" "$base/scripts/seed-data.py" --check-only
        echo 'All local project checks passed.'
        exit 0
        ;;
    configure)
        # Use the standard location for a new deployment. Overrides select existing configurations.
        default_config="$base/parameters/personal.env"
        if [[ -e "$default_config" ]]; then
            printf 'Using the existing config at %s\n' "$default_config"
        else
            cp -n "$default_config.example" "$default_config"
            printf 'Created %s. Fill in your personal AWS settings before setup.\n' "$default_config"
        fi
        exit 0
        ;;
    setup|snapshot|pipeline|verify|pause|resume|cleanup) ;;
    *) usage >&2; exit 2 ;;
esac

if [[ ! -f "$config" ]]; then
    printf 'Configuration file not found: %s\nSee infrastructure/cloudformation/README.md for personal AWS setup.\n' "$config" >&2
    exit 1
fi

case "$1" in
    setup|snapshot|verify|pause|resume|cleanup)
        ensure_python
        export PATH="$PWD/${local_python%/*}:$PATH"
        ;;
esac

case "$1" in
    setup) bash "$base/scripts/setup.sh" "$config" ;;
    snapshot)
        mkdir -p evidence
        bash "$base/scripts/lifecycle.sh" "$config" snapshot evidence/production-baseline.json ;;
    pipeline) bash "$base/scripts/deploy.sh" "$config" cicd yes ;;
    verify)
        baseline=evidence/production-baseline.json
        if [[ ! -f "$baseline" && -f evidence/before.json ]]; then
            baseline=evidence/before.json
        fi
        bash "$base/scripts/lifecycle.sh" "$config" verify "$baseline" --output evidence/blue-green-verification.json ;;
    pause|resume) bash "$base/scripts/capacity.sh" "$config" "$1" "$pause_state" ;;
    cleanup)
        mkdir -p evidence
        bash "$base/scripts/lifecycle.sh" "$config" cleanup evidence/cleanup.json ;;
esac
