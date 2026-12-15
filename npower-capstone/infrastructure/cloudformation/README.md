# Personal AWS deployment guide

Complete the [team setup](../../README.md#start-here) first. Run the commands below from the same capstone folder in Git Bash. The presenter uses a personal AWS account for the demo. CloudFormation creates the network, ECR repositories, DynamoDB tables, Fargate services, ALB, CloudFront distribution, and CI/CD resources.

## Prepare a new deployment

Install AWS CLI v2 and Docker Desktop, and start Docker Desktop with Linux containers. Set up an AWS CLI profile for your personal account. In your chosen AWS region, authorize a GitHub CodeConnections connection for the repository and wait for its status to show **Available**.

Create the local config file.

```bash
bash capstone.sh configure
```

Open `infrastructure/cloudformation/parameters/personal.env` in a text editor and fill in the settings below. Keep the file local. For an existing deployment, reuse its config and deployment settings.

## Configuration

| Setting | Value |
| --- | --- |
| `AWS_PROFILE`, `EXPECTED_ACCOUNT_ID`, `AWS_REGION` | Personal AWS CLI profile, its 12-digit account ID, and deployment region |
| `STACK_PREFIX` | Unique for a new deployment. Keep the deployed prefix when operating an existing environment |
| `SOURCE_PROVIDER` | `Connection` for the GitHub demo |
| `CONNECTION_ARN` | An available GitHub CodeConnections connection in your account and region |
| `FULL_REPOSITORY_ID`, `BRANCH` | GitHub repository and pipeline source branch |
| `USE_CLOUDFRONT`, `REQUIRE_HTTPS` | Both `yes` for the CloudFront-generated HTTPS URL |
| `ALLOWED_CIDR` | `AUTO` detects your current public IPv4 and restricts access to it. Set a fixed IPv4 CIDR if needed |
| `CERTIFICATE_ARN`, `DOMAIN_NAME`, `HOSTED_ZONE_ID` | Leave blank for the demo's CloudFront-generated hostname |

CloudFront forwards uncached quiz and API requests to the ALB using an origin header. The ALB accepts traffic from CloudFront's managed origin prefix list. Confirm the account can provision VPC resources, public IPs, IAM roles, Fargate, ALB, CloudFront, Secrets Manager, ECR, DynamoDB, S3, CodeBuild, and CodePipeline. Peak blue/green capacity with one task per service is six tasks.

Setup validates the quiz bank before seeding DynamoDB. It uses `private-data/quiz-data.js` when present and otherwise uses the tracked `data/quiz-data.js`.

Set `PUBLIC_CLOUDFRONT_ACCESS=yes` in your local environment file to let anyone open the CloudFront URL and use the quiz API. In restricted mode, set `ADDITIONAL_VIEWER_CIDR` to a second visitor's public IPv4 address followed by `/32`.

For an existing deployment, run `bash infrastructure/cloudformation/scripts/deploy.sh <env-file> application <existing-image-tag>` from the capstone directory. When running this phase directly, set `ALLOWED_CIDR` to the current primary IPv4 /32.

## Deploy and verify

Run each command separately. Wait for each step to finish before continuing.

**1. Deploy the application and supporting resources.**

```bash
bash capstone.sh setup
```

**2. Record the running application before the first pipeline release.**

```bash
bash capstone.sh snapshot
```

**3. Create the pipeline after confirming the source branch is on GitHub.**

```bash
bash capstone.sh pipeline
```

**4. Approve and verify the release.** In CodePipeline, wait for **Source** and **BuildAndTest** to succeed, then approve **ApproveRelease**. After **Deploy** finishes for all three services, run this from the allowed network.

```bash
bash capstone.sh verify
```

## Demo operations

Verification compares the deployed task definitions and production target groups with the baseline and runs application checks. The snapshot saves `evidence/production-baseline.json`, and verification saves `evidence/blue-green-verification.json`. Archive both before starting another release. Verification can also read an existing `evidence/before.json` if the new baseline is absent.

Pause and resume use the existing three ECS services and require a completed CI/CD stack. Finish or stop any active pipeline execution before pausing or resuming. While paused, avoid starting a new execution or pushing commits to the pipeline branch. Pause disables the inbound Deploy transition and scales the services to zero. Resume restores the recorded counts, checks the application, and restores the Deploy transition if it was enabled before pause. If a command fails after saving state, retry with the same state file. The default personal config uses `evidence/personal/paused-capacity.json`. The ALB, CloudFront, and other resources stay provisioned and can still incur charges.

**Pause the demo**

```bash
bash capstone.sh pause
```

**Resume the demo**

```bash
bash capstone.sh resume
```

### Resume a previously paused deployment

Keep the original config and the exact pause-state file from the checkout that paused the deployment. The state is tied to the original AWS account, region, and CloudFormation stacks.

On a fresh checkout, pause and resume automatically create the local Python environment and install dependencies when needed.

In Git Bash, set each override separately using your actual paths. This example uses files from another checkout. Git Bash paths such as `/c/Users/…` work for both overrides.

```bash
prior="/c/Users/Your Name/Documents/capstonePractice/capstone-practice-latest/npower-capstone"
```

```bash
export CAPSTONE_CONFIG="$prior/infrastructure/cloudformation/parameters/github-personal.env"
```

```bash
export CAPSTONE_PAUSE_STATE="$prior/evidence/github-rehearsal/paused-capacity.json"
```

```bash
bash capstone.sh resume
```

The overrides apply to commands run in that shell. Clear them when returning to the default config and state.

```bash
unset CAPSTONE_CONFIG CAPSTONE_PAUSE_STATE
```

## Decommission

Export data you want to keep and finish or stop any pending pipeline runs. Cleanup permanently deletes the capstone stacks, their ECR images and DynamoDB tables, and the dedicated build artifact bucket and its versions. The external GitHub repository and CodeConnections connection remain available.

```bash
bash capstone.sh cleanup
```

Check the target account before confirming. If teardown fails partway through, use the same command so it can reuse `evidence/cleanup.json`. Check CloudFormation and billing after deletion.
