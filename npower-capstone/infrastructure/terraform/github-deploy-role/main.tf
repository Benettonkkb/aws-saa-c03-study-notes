# IAM role that lets the GitHub Actions fallback workflow deploy without stored AWS keys.
# GitHub proves which repository and branch is running through OpenID Connect (OIDC),
# and AWS STS exchanges that proof for short-lived credentials for this role.
#
# The role is built from the CloudFormation stacks' outputs, so it can only touch this
# deployment's three ECR repositories, three ECS services, and task roles.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = var.stack_prefix
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

# Read the existing CloudFormation stacks instead of hard-coding names.
data "aws_cloudformation_stack" "foundation" {
  name = "${var.stack_prefix}-foundation"
}

data "aws_cloudformation_stack" "application" {
  name = "${var.stack_prefix}-application"
}

locals {
  github_owner = split("/", var.github_repository)[0]
  github_repo  = split("/", var.github_repository)[1]

  partition   = data.aws_partition.current.partition
  account_id  = data.aws_caller_identity.current.account_id
  foundation  = data.aws_cloudformation_stack.foundation.outputs
  application = data.aws_cloudformation_stack.application.outputs

  repository_arns = [
    for key in ["QuestionsRepository", "ScoringRepository", "FrontendRepository"] :
    "arn:${local.partition}:ecr:${var.region}:${local.account_id}:repository/${local.foundation[key]}"
  ]
  service_arns = [
    for key in ["QuestionsService", "ScoringService", "FrontendService"] :
    "arn:${local.partition}:ecs:${var.region}:${local.account_id}:service/${local.application["Cluster"]}/${local.application[key]}"
  ]
  task_role_arns = [
    for key in ["QuestionsTaskRole", "ScoringTaskRole", "FrontendTaskRole", "ExecutionRole"] : local.foundation[key]
  ]
  stack_arns = [
    data.aws_cloudformation_stack.foundation.id,
    data.aws_cloudformation_stack.application.id,
  ]

  oidc_provider_arn = (var.create_oidc_provider
    ? aws_iam_openid_connect_provider.github[0].arn
  : "arn:${local.partition}:iam::${local.account_id}:oidc-provider/token.actions.githubusercontent.com")
}

# An account has one GitHub OIDC provider. Set create_oidc_provider = false if it already exists.
resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_oidc_provider ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Only jobs in this repository's deployment environment may assume the role. A job that
    # uses a GitHub environment gets this subject instead of its branch ref. Limit which
    # branches can deploy in the environment's "Deployment branches" setting.
    # Newer repositories use GitHub's immutable subject format, owner@<id>/repo@<id>, so both
    # forms are allowed. Logins can't contain "@", so the pattern stays tied to this owner.
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${var.github_repository}:environment:${var.github_environment}",
        "repo:${local.github_owner}@*/${local.github_repo}@*:environment:${var.github_environment}",
      ]
    }
  }
}

data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"] # AWS doesn't support resource-level permissions for this action
  }
  statement {
    sid = "PushImages"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = local.repository_arns
  }
  statement {
    sid       = "ReadStackOutputs"
    actions   = ["cloudformation:DescribeStacks"]
    resources = local.stack_arns
  }
  statement {
    sid       = "TaskDefinitions"
    actions   = ["ecs:DescribeTaskDefinition", "ecs:RegisterTaskDefinition"]
    resources = ["*"] # these actions don't support resource-level permissions
  }
  statement {
    sid       = "DeployServices"
    actions   = ["ecs:DescribeServices", "ecs:UpdateService"]
    resources = local.service_arns
  }
  statement {
    sid       = "PassTaskRoles"
    actions   = ["iam:PassRole"]
    resources = local.task_role_arns
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name                 = "${var.stack_prefix}-github-deploy"
  description          = "GitHub Actions fallback deployment for ${var.github_repository} (${var.github_environment} environment)"
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 3600
  permissions_boundary = var.permissions_boundary_arn == "" ? null : var.permissions_boundary_arn
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy-quiz"
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}
