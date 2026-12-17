# GitHub Actions fallback deploy

A second, independent release path. If CodePipeline or CodeBuild is unavailable, or the team has to move off the AWS Code* services, a GitHub Actions workflow can test, build, and deploy the same app to the same ECS services.

## How it compares

| Step | Main pipeline (AWS) | Fallback (GitHub Actions) |
| --- | --- | --- |
| Trigger | Push to the watched branch | **Run workflow** button, by hand |
| Tests | Contract tests in CodeBuild | The same contract tests on a GitHub runner |
| Build | `build-images.sh` in CodeBuild | The same `build-images.sh` on a GitHub runner |
| Images | ECR, tagged `<sha>-<build>` | Same ECR repositories, tagged `<sha>-gha<run>` |
| Approval | CodePipeline manual approval | Optional: required reviewers on the `capstone` GitHub environment |
| Deploy | CodePipeline ECS action | `aws ecs register-task-definition` + `update-service` |
| Cutover | ECS native blue/green + 2-minute bake | **The same.** Blue/green is configured on the ECS services, not in the pipeline |
| AWS credentials | CodeBuild and CodePipeline service roles | Short-lived OIDC credentials. **No AWS keys stored in GitHub** |

The workflow is `.github/workflows/capstone-fallback-deploy.yml`. The IAM role it uses is defined in Terraform at `infrastructure/terraform/github-deploy-role/`.

## Why Terraform for the role

- **Independent tooling.** The fallback shouldn't depend on the stack it's backing up. Terraform calls the IAM API directly.
- **It reads the CloudFormation stacks.** `data "aws_cloudformation_stack"` pulls the repository, service, and role names from the stack outputs, so nothing is hard-coded and the two tools work together.
- **Least privilege.** The role can push to three ECR repositories, update three ECS services, and pass the four task roles to ECS, and nothing else. Only jobs in one repository's `capstone` environment can assume it, and the environment decides which branches may deploy.

## Set it up (about 10 minutes, once per account)

Prerequisite: the foundation and application stacks are deployed.

1. **Create the role** (Terraform 1.6 or later, signed in to the AWS account):
   ```bash
   cd npower-capstone/infrastructure/terraform/github-deploy-role
   cp example.tfvars terraform.tfvars   # edit stack_prefix and github_repository
   terraform init
   terraform plan
   terraform apply
   ```
   If the account already has a GitHub OIDC provider, `apply` fails with `EntityAlreadyExists`. Set `create_oidc_provider = false` and run it again.
2. **Configure GitHub.** In the repository, open **Settings → Secrets and variables → Actions → Variables** and add:
   | Variable | Value |
   | --- | --- |
   | `AWS_ROLE_ARN` | `role_arn` from `terraform output` |
   | `STACK_PREFIX` | The same as in your env file, for example `quiz-personal` |
   | `AWS_REGION` | Optional. Defaults to `us-east-1` |
3. **Lock down the environment.** The role trusts jobs in the `capstone` GitHub environment, which is created on the first run. In **Settings → Environments → capstone**:
   - Under **Deployment branches and tags**, choose **Selected branches** and add the deploy branch. Other branches can't use the role.
   - Optional: add yourself as a **required reviewer**. This gives the workflow an approval step like CodePipeline's.
4. GitHub only shows **Run workflow** for workflow files on the default branch, so the workflow file must also be on `main`.

## Demo

1. Change something visible, for example the version string in `scoring-api/app.py`. Push it to the deploy branch.
2. In **Actions → Capstone fallback deploy → Run workflow**, choose the deploy branch and run it. Optionally deploy just `scoring`.
3. Show the jobs:
   - **test** runs the contract tests.
   - **deploy** signs in through OIDC (no keys), pushes images, and registers a new task definition revision.
4. In the ECS console, show the blue/green deployment: the new task set, the target-group cutover, and the bake. It's the same process as the main pipeline.
5. Reload the quiz and show the new version.

## Talking points

- **Resilience against vendor and service risk.** CodeCommit was closed to new customers in 2024 and reopened in 2025. A team that depends on one delivery service should have a tested way to ship without it.
- **Blue/green lives in the platform, not the pipeline.** Because ECS owns the deployment strategy, any tool that updates the service gets the same safe cutover.
- **No long-lived credentials.** GitHub OIDC with environment-scoped trust is AWS's recommended way to connect GitHub Actions.
- **Infrastructure as code, mixed sensibly.** CloudFormation owns the app, and Terraform owns the integration. Each reads the other through outputs.

## Limits

- **Manual trigger only,** so it never races CodePipeline on the same push. To make it the primary path, add an `on: push` trigger and disable the CodePipeline source.
- **Out-of-band changes.** Like CodePipeline's ECS action, this registers task definition revisions outside CloudFormation. The next stack update that changes a task definition puts that service back on the stack's `ImageTag`.
- **Teardown:** run `terraform destroy` **before** `capstone.sh cleanup`. The role is built from the stacks' outputs.
