#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh" "${1:?Supply the environment file}"
mode="${2:?snapshot|verify|cleanup}"
evidence="${3:?Supply an evidence filename relative to the project root}"
if [[ "$mode" == cleanup ]]; then
  approve "permanently delete the capstone stacks, quiz tables, repositories, and artifact versions"
fi
if [[ -x .venv/Scripts/python.exe ]]; then python_bin=.venv/Scripts/python.exe; else python_bin=python; fi
shift 3
"$python_bin" infrastructure/cloudformation/scripts/lifecycle.py "$mode" "$evidence" "$@"
