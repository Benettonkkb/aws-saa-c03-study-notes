#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh" "${1:?Environment file}"
phase="${2:?foundation|bootstrap|application|cicd|scheduler}"
base=infrastructure/cloudformation
case "$phase" in
 foundation)
  approve "create/update foundation resources"
  aws cloudformation deploy --stack-name "$STACK_PREFIX-foundation" --template-file "$base/foundation.json" --capabilities CAPABILITY_IAM --parameter-overrides "PermissionsBoundaryArn=${PERMISSIONS_BOUNDARY_ARN:-}"
  ;;
 bootstrap)
  tag="${3:?Unique image tag}"
  approve "build and push bootstrap images"
  for service in Questions Scoring Frontend; do export "${service^^}_URI=$(output "$STACK_PREFIX-foundation" "${service}RepositoryUri")"; done
  aws ecr get-login-password | docker login --username AWS --password-stdin "${QUESTIONS_URI%/*}"
  bash "$base/scripts/build-images.sh" "$tag" "${@:4}"
  ;;
 application)
  tag="${3:?Existing bootstrap image tag}"
  : "${ALLOWED_CIDR:?}"
  prefix_list=
  additional_viewer_cidr=
  public_cloudfront_access=no
  if [[ "${USE_CLOUDFRONT:-no}" == yes ]]; then
    [[ "$ALLOWED_CIDR" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/32$ ]] || { echo 'CloudFront practice mode requires an IPv4 /32.' >&2; exit 1; }
    public_cloudfront_access="${PUBLIC_CLOUDFRONT_ACCESS:-no}"
    additional_viewer_cidr="${ADDITIONAL_VIEWER_CIDR:-}"
    prefix_list="$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing --query 'PrefixLists[0].PrefixListId' --output text)"
    [[ "$prefix_list" == pl-* ]] || { echo 'CloudFront origin prefix list is unavailable.' >&2; exit 1; }
  fi
  for service in Questions Scoring Frontend; do
    repository="$(output "$STACK_PREFIX-foundation" "${service}Repository")"
    aws ecr describe-images --repository-name "$repository" --image-ids "imageTag=$tag" >/dev/null
  done
  approve "create/update application resources"
  aws cloudformation deploy --stack-name "$STACK_PREFIX-application" --template-file "$base/application.json" --capabilities CAPABILITY_IAM --parameter-overrides "FoundationStack=$STACK_PREFIX-foundation" "ImageTag=$tag" "AllowedCidr=$ALLOWED_CIDR" "AdditionalViewerCidr=$additional_viewer_cidr" "PublicCloudFrontAccess=$public_cloudfront_access" "CertificateArn=${CERTIFICATE_ARN:-}" "DomainName=${DOMAIN_NAME:-}" "HostedZoneId=${HOSTED_ZONE_ID:-}" "PermissionsBoundaryArn=${PERMISSIONS_BOUNDARY_ARN:-}" "CloudFrontPrefixListId=$prefix_list"
  ;;
 cicd)
  if [[ "${SOURCE_PROVIDER:-CodeCommit}" == Connection ]]; then : "${CONNECTION_ARN:?}" "${FULL_REPOSITORY_ID:?}"; fi
  create_pipeline="${3:-yes}"
  if [[ "$create_pipeline" == yes ]]; then
    if [[ "${SOURCE_PROVIDER:-CodeCommit}" == CodeCommit ]]; then
      aws codecommit get-branch --repository-name "$STACK_PREFIX-cicd-source" --branch-name "${BRANCH:-main}" --query branch.commitId --output text
    fi
    approve "create/update the CI/CD pipeline"
  else
    [[ "$create_pipeline" == no ]] || { echo 'Expected yes or no for pipeline creation.' >&2; exit 1; }
    existing_pipeline="$(output "$STACK_PREFIX-cicd" Pipeline 2>/dev/null || true)"
    [[ -z "$existing_pipeline" || "$existing_pipeline" == None ]] || { echo 'Pipeline already exists; use cicd yes to update it.' >&2; exit 1; }
    approve "create the CI/CD supporting resources before the pipeline"
  fi
  aws cloudformation deploy --stack-name "$STACK_PREFIX-cicd" --template-file "$base/cicd.json" --capabilities CAPABILITY_IAM --parameter-overrides "FoundationStack=$STACK_PREFIX-foundation" "ApplicationStack=$STACK_PREFIX-application" "PermissionsBoundaryArn=${PERMISSIONS_BOUNDARY_ARN:-}" "SourceProvider=${SOURCE_PROVIDER:-CodeCommit}" "ConnectionArn=${CONNECTION_ARN:-}" "FullRepositoryId=${FULL_REPOSITORY_ID:-}" "Branch=${BRANCH:-main}" "CreatePipeline=$create_pipeline"
  ;;
 scheduler)
  approve "create/update the scheduled pause for the ECS services"
  aws cloudformation deploy --stack-name "$STACK_PREFIX-scheduler" --template-file "$base/scheduler.json" --capabilities CAPABILITY_IAM --parameter-overrides "ApplicationStack=$STACK_PREFIX-application" "PermissionsBoundaryArn=${PERMISSIONS_BOUNDARY_ARN:-}" "StopSchedule=${PAUSE_SCHEDULE:-cron(0 22 * * ? *)}" "StartSchedule=${RESUME_SCHEDULE:-}" "Timezone=${SCHEDULE_TIMEZONE:-America/Chicago}"
  ;;
 *) echo 'Unknown phase' >&2; exit 1;;
esac
