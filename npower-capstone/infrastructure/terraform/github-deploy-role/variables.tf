variable "region" {
  description = "AWS Region of the CloudFormation stacks"
  type        = string
  default     = "us-east-1"
}

variable "stack_prefix" {
  description = "STACK_PREFIX from the env file, for example quiz-personal"
  type        = string
}

variable "github_repository" {
  description = "owner/repository that runs the workflow, for example fgump2065/aws-saa-c03-study-notes"
  type        = string
}

variable "github_environment" {
  description = "GitHub environment the deploy job runs in (environment: in the workflow)"
  type        = string
  default     = "capstone"
}

variable "create_oidc_provider" {
  description = "Create the account's GitHub OIDC provider. Set false if the account already has one"
  type        = bool
  default     = true
}

variable "permissions_boundary_arn" {
  description = "Optional account-approved IAM permissions boundary ARN"
  type        = string
  default     = ""
}
