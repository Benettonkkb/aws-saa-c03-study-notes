#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh" "${1:?Environment file}"
[[ "${SOURCE_PROVIDER:-CodeCommit}" == CodeCommit ]] || { echo 'For Connection source, commit the reviewed public files to your chosen repository.'; exit 1; }
command -v git >/dev/null
url="$(output "$STACK_PREFIX-cicd" CloneUrl)"
[[ "$url" == https://git-codecommit.*.amazonaws.com/* ]] || { echo 'Unexpected CodeCommit clone URL' >&2; exit 1; }
echo "Publishes public frontend, API code/catalog, Dockerfile and infrastructure to $url"
echo 'Excludes private-data, .venv, .env, credentials and generated image files.'
approve "publish the allowlisted project source to the NEW CodeCommit repository"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
(cd "$stage" && git -c credential.helper= -c 'credential.helper=!aws codecommit credential-helper $@' -c credential.UseHttpPath=true clone "$url" .)
if (cd "$stage" && git rev-parse --verify HEAD >/dev/null 2>&1); then
  echo 'Repository already has commits. Update through your normal Git review process.' >&2; exit 1
fi
(cd "$stage" && git checkout -b "${BRANCH:-main}")
for service in questions scoring; do
  mkdir -p "$stage/$service-api"
  cp "$service-api/"{app.py,requirements.txt} "$stage/$service-api/"
done
cp questions-api/catalog.json "$stage/questions-api/"
mkdir -p "$stage/frontend" "$stage/infrastructure/cloudformation"
cp frontend/{index.html,app.js,style.css,quiz-logic.js} "$stage/frontend/"
cp Dockerfile .dockerignore "$stage/"
cp infrastructure/cloudformation/{foundation.json,application.json,cicd.json,frontend.Dockerfile,buildspec.yml,README.md,.gitignore} "$stage/infrastructure/cloudformation/"
cp -R infrastructure/cloudformation/{scripts,tests} "$stage/infrastructure/cloudformation/"
cp infrastructure/cloudformation/scheduler.json "$stage/infrastructure/cloudformation/"
mkdir -p "$stage/infrastructure/cloudformation/parameters"
cp infrastructure/cloudformation/parameters/*.env.example "$stage/infrastructure/cloudformation/parameters/"
printf '.venv/\nprivate-data/\n**/__pycache__/\n*.env\n*-images.json\n' > "$stage/.gitignore"
(
  cd "$stage"
  git add .
  git -c user.name='Capstone Setup' -c user.email='capstone-setup@example.invalid' commit -m 'Add portable CloudFormation quiz deployment'
  git -c credential.helper= -c 'credential.helper=!aws codecommit credential-helper $@' -c credential.UseHttpPath=true push origin "${BRANCH:-main}"
)
echo 'Source seeded. If the pipeline is deferred, create it with deploy.sh CONFIG cicd yes.'
