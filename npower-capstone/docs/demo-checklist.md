# Demo checklist

Complete the initial setup in the [personal AWS deployment guide](../infrastructure/cloudformation/README.md) before the demo.

## Before the demo

If the environment is paused, restore service capacity and wait for the quiz checks to pass.

```bash
bash capstone.sh resume
```

Open the CloudFront URL from the allowed network. Load a quiz and submit an answer. Capture the baseline before pushing the demo change. Archive previous evidence first if you need to retain it.

```bash
bash capstone.sh snapshot
```

## During the demo

Show the GitHub change, the CodeBuild result, and the ECR images. Approve the release after BuildAndTest succeeds. In ECS and ALB, show the new task revisions and target-group cutovers for Frontend, Questions, and Scoring. After Deploy finishes, run verification.

```bash
bash capstone.sh verify
```

Keep `evidence/production-baseline.json` and `evidence/blue-green-verification.json` together. The verified file contains both the previous and current deployment details.

For a presentation copy, name it after the app version that was deployed. For example, after verifying v3:

```bash
cp evidence/blue-green-verification.json evidence/v3-blue-green-verification.json
```

Keep the evidence files local. Before capturing the next baseline, move the original baseline and verified files into a local archive so the next run can reuse the default filenames.

## After the demo

Once the pipeline is idle, pause if you need the environment again.

```bash
bash capstone.sh pause
```

For permanent teardown, follow the [cleanup procedure](../infrastructure/cloudformation/README.md#decommission).

The table below records troubleshooting from the original CodeCommit rehearsal.
## What failed in the first rehearsal

| Symptom | Fix or checkpoint |
| --- | --- |
| Route 53 Domains rejected the AWS Free plan account | Use CloudFront's generated HTTPS hostname. Confirm CloudFront access and origin prefix list in preflight. |
| CloudFormation rejected nested boolean operands to `Fn::Equals` | Compare each string parameter to the empty string and combine the results with boolean functions. |
| Docker could not resolve the Git Bash temporary path | Enter the build directory and pass `.` as the context. |
| Nginx image could not rewrite `app.js` | Rewrite as root at build time and restore unprivileged runtime user 101. |
| Git clone succeeded but commit reported no staged files | Run clone, checkout, add, commit, and push from inside the temporary directory. |
| Source action treated the CodeCommit UUID as its repository name | Use the repository's CloudFormation `Name` attribute. A misleading console decryption banner prompted diagnosis. The CLI confirmed the repository and branch. |
| Source ran before the repository was seeded | Create the pipeline only after the branch is present. |
| CodeBuild pre-build reported `Bad substitution` | Generate the tag with POSIX-compatible `printf` and `cut`. |
| Verifier reported no cutover while approval was pending | Compare against the original baseline after all Deploy actions succeed and ECS completes its bake period. |

If a later setup phase fails, keep the bootstrap tag printed by the launcher. ECR tags are immutable. For an incomplete build, use the bootstrap phase with the same tag and an explicit list of only missing services. For application deployment with an `AUTO` CIDR, resume with a trusted config copy that sets `ALLOWED_CIDR` to your current public IPv4 address followed by `/32`. Keep each run's evidence separate.
