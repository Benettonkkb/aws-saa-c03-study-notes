#!/usr/bin/env bash
set -euo pipefail
: "${QUESTIONS_URI:?}" "${SCORING_URI:?}" "${FRONTEND_URI:?}"
tag="${1:?Supply a unique immutable image tag}"
shift
if [[ "$#" -eq 0 ]]; then set -- questions scoring frontend; fi
for service in "$@"; do
  case "$service" in questions|scoring|frontend) ;; *) echo "Unknown service: $service" >&2; exit 1;; esac
  variable="${service^^}_URI"; uri="${!variable}"
  context="$(mktemp -d)"
  if [[ "$service" == frontend ]]; then
    mkdir -p "$context/frontend"
    cp frontend/{index.html,app.js,style.css,quiz-logic.js} "$context/frontend/"
    cp infrastructure/cloudformation/frontend.Dockerfile "$context/Dockerfile"
    (cd "$context" && docker build --platform linux/amd64 -t "$uri:$tag" .)
  else
    mkdir -p "$context/$service-api"
    cp "$service-api/"{app.py,requirements.txt} "$context/$service-api/"
    if [[ "$service" == questions ]]; then cp questions-api/catalog.json "$context/questions-api/"; fi
    cp Dockerfile "$context/"
    (cd "$context" && docker build --platform linux/amd64 --build-arg "SERVICE=$service-api" -t "$uri:$tag" .)
  fi
  rm -rf -- "$context"
  docker push "$uri:$tag"
  printf '[{"name":"%s","imageUri":"%s:%s"}]\n' "$service" "$uri" "$tag" > "$service-images.json"
done
