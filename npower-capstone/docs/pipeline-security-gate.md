# Pipeline security gate

CodeBuild scans the code and templates on every push. It fails the build on any new HIGH or CRITICAL security problem, before images are built or anything is deployed. This is "shift-left" security: problems are caught when they are cheapest to fix.

## What runs

In `infrastructure/cloudformation/buildspec.yml`, right after the contract tests:

```bash
docker run --rm -v "$PWD:/src:ro" -w /src public.ecr.aws/aquasecurity/trivy:0.76.2 \
  fs --quiet --scanners misconfig,secret --severity HIGH,CRITICAL \
  --ignorefile .trivyignore --exit-code 1 .
```

| Choice | Why |
| --- | --- |
| **Trivy** | One open-source scanner covers CloudFormation templates, Dockerfiles, and leaked secrets. |
| **Run as a container** | CodeBuild already runs Docker to build our images, so nothing needs installing. |
| **Pinned version, from ECR Public** | The same version every run, so the gate can't change under us. ECR Public avoids Docker Hub's pull limits on shared CodeBuild IPs. |
| **HIGH and CRITICAL only** | Lower severities are reported by our manual scans but don't block releases. |
| **`.trivyignore`** | Accepted risks are written down with a reason. Anything not on the list blocks the build. |

## What it already caught

The first runs flagged seven issues. One was fixed, and six were reviewed and accepted:

| Finding | Decision |
| --- | --- |
| AWS-0052: ALB doesn't drop invalid HTTP headers | **Fixed.** One ALB attribute in `application.json` (`routing.http.drop_invalid_header_fields.enabled`) |
| AWS-0013 / 0053 / 0054: CloudFront → ALB over HTTP, public ALB | Accepted. The ALB only accepts CloudFront's IP range plus a secret header. The full fix (CloudFront VPC origin to an internal ALB) is future work |
| AWS-0104: tasks allow outbound traffic to the internet | Accepted. Tasks need HTTPS to ECR, CloudWatch Logs, and DynamoDB. VPC endpoints would remove this at about $7 per endpoint per AZ per month |
| AWS-0132: artifact bucket not encrypted with a customer-managed KMS key | Accepted. AWS-managed encryption is enough for build artifacts |
| AWS-0095: pipeline alert topic not KMS-encrypted (found by the gate in our own [pipeline alerts](pipeline-alerts.md) on its first live run) | Accepted. EventBridge can't publish with the AWS-managed SNS key, and alerts hold only a pipeline name and execution ID |

## Demo

1. In `Dockerfile`, delete the line `USER 10001`. The container would run as root again.
2. Commit and push to the branch the pipeline watches.
3. **BuildAndTest** fails. The log shows:
   ```text
   Dockerfile (dockerfile)
   Failures: 1 (HIGH: 1, CRITICAL: 0)
   DS-0002 (HIGH): Specify at least 1 USER command in Dockerfile with non-root user as argument
   ```
4. **ApproveRelease** and **Deploy** never run. Revert with `git revert --no-edit HEAD` and push.

To try it without AWS, run the same scan locally from `npower-capstone/` with Docker installed:

```bash
docker run --rm -v "$PWD:/src:ro" -w /src public.ecr.aws/aquasecurity/trivy:0.76.2 fs --scanners misconfig,secret --severity HIGH,CRITICAL --ignorefile .trivyignore --exit-code 1 .
```

## Talking points

- **The security review found issues once. The gate keeps them from coming back.** The non-root container from the security review is now enforced on every build.
- **Accepted risk is a decision, not an oversight.** `.trivyignore` records each one with its reason. Removing a line makes the gate enforce it again.
- **Next steps:** scan the built images for vulnerable packages (`trivy image`), and add Checkov as a second opinion on the templates.
