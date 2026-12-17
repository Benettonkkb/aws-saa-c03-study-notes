# Pipeline alerts

The pipeline emails the team when a release needs approval and when a run fails. Nobody has to watch the console.

## How it works

```text
Manual approval action ── NotificationArn ──┐
                                            ├──► SNS topic ──► email
CodePipeline "FAILED" event ─► EventBridge ─┘
```

| Piece | Why we used it |
| --- | --- |
| **Amazon SNS topic** | One place to send alerts. More subscribers, such as Slack via AWS Chatbot or SMS, can be added later without touching the pipeline. |
| **Approval `NotificationArn`** | CodePipeline publishes to SNS when the **ApproveRelease** stage is waiting. The email includes a link to approve or reject. |
| **Amazon EventBridge rule** | CodePipeline emits an event on every state change. The rule matches only this pipeline's `FAILED` executions and reformats the event into a readable message with a console link. |
| **Topic policy** | Only that EventBridge rule may publish to the topic (`aws:SourceArn` condition). The pipeline role gets `sns:Publish` on this one topic only, which keeps it least-privilege. |

All of it lives in `infrastructure/cloudformation/cicd.json` and is created only when `ALERT_EMAIL` is set. Without that setting the template deploys exactly as before.

## Turn it on

1. Add the address to your env file (`parameters/personal.env`):
   ```bash
   ALERT_EMAIL=you@example.com
   ```
2. Update the pipeline stack:
   ```bash
   bash capstone.sh pipeline
   ```
3. AWS sends a **"AWS Notification - Subscription Confirmation"** email. Choose **Confirm subscription**. Nothing is delivered until you do.

## Demo

- **Approval email:** push any passing change. When BuildAndTest finishes, the approval request arrives by email.
- **Failure email:** run the [failing-test demo](failing-test-demo.md). A message like this arrives about a minute after BuildAndTest fails:
  > Pipeline quiz-personal-cicd-Pipeline-… failed (execution 1a2b…). Nothing was deployed past the failed stage. Details: https://us-east-1.console.aws.amazon.com/…

## Talking points

- **Event-driven integration.** Neither the pipeline nor the email system knows about the other. EventBridge connects them through events, the same pattern used to trigger Lambda functions or Step Functions.
- **Operational excellence.** Failures are surfaced right away instead of being found later.
- **Cost:** SNS email and EventBridge rules for AWS service events cost nothing at this volume.
