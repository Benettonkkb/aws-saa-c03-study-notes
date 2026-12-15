#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh" "${1:?Supply the environment file}"
mode="${2:?Expected pause or resume}"
state="${3:?Supply the pause-state filename}"
case "$mode" in pause|resume) ;; *) echo 'Expected pause or resume.' >&2; exit 1;; esac
# common.sh disables MSYS argument conversion for AWS CLI calls.
if command -v cygpath >/dev/null 2>&1; then
    state="$(cygpath -m -- "$state")"
fi
approve "$mode the ECS services in $STACK_PREFIX"
if [[ -x .venv/Scripts/python.exe ]]; then python_bin=.venv/Scripts/python.exe; else python_bin=python; fi
"$python_bin" infrastructure/cloudformation/scripts/capacity.py "$mode" "$state"
