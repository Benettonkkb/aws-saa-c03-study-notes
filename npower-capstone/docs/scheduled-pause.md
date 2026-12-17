# Scheduled pause

A Lambda function stops the quiz's ECS services every night, so a forgotten demo environment doesn't run up a bill. It can start them again on a schedule or on request.

## How it works

```text
EventBridge Scheduler (10 PM, America/Chicago) ──► Lambda {"action":"stop"}  ──► ECS: desired count 0
EventBridge Scheduler (optional morning)       ──► Lambda {"action":"start"} ──► ECS: restore count
```

| Piece | Why we used it |
| --- | --- |
| **AWS Lambda** | A few lines of Python that run for about a second a day. No server to keep running for a job this small. |
| **Amazon EventBridge Scheduler** | Cron schedules with a real time zone, so "10 PM Central" stays 10 PM after daylight saving changes. |
| **ECS service tag** | Before stopping, the function writes each service's running count to a `capstone:resume-count` tag, and start restores it. The state lives on the resource itself, so no database is needed. |
| **Least-privilege roles** | The function may only describe, scale, and tag these three services and write to its own log group. The scheduler may only invoke this one function. |

**Safety check:** if a deployment is in progress, the function skips the stop, so it never interrupts a blue/green cutover.

Everything is in `infrastructure/cloudformation/scheduler.json`. It is a separate, optional stack that reads the application stack's exports. `capstone.sh cleanup` deletes it first, before the stacks it depends on.

## Turn it on

Optional settings in your env file (`parameters/personal.env`):

```bash
PAUSE_SCHEDULE="cron(0 22 * * ? *)"          # default: 10 PM daily
RESUME_SCHEDULE="cron(0 8 ? * MON-FRI *)"   # default: empty, meaning start by hand
SCHEDULE_TIMEZONE=America/Chicago           # default
```

Deploy:

```bash
bash infrastructure/cloudformation/scripts/deploy.sh infrastructure/cloudformation/parameters/personal.env scheduler
```

## Demo

Run it by hand instead of waiting for 10 PM. The function name is the stack's `PauseFunction` output:

```bash
FN=$(aws cloudformation describe-stacks --stack-name quiz-personal-scheduler --query "Stacks[0].Outputs[?OutputKey=='PauseFunction'].OutputValue" --output text)

aws lambda invoke --function-name "$FN" --cli-binary-format raw-in-base64-out --payload '{"action":"stop"}' /dev/stdout
# {"action": "stop", "services": {"quiz-personal-application-FrontendService": "1 -> 0", ...}}

aws lambda invoke --function-name "$FN" --cli-binary-format raw-in-base64-out --payload '{"action":"start"}' /dev/stdout
# {"action": "start", "services": {"quiz-personal-application-FrontendService": "0 -> 1", ...}}
```

1. Run **stop**. In the ECS console, the three services drop to 0 running tasks.
2. Load the quiz. The ALB returns **503**, because no targets are healthy.
3. Run **start**. Within about a minute the tasks are back and the quiz loads.
4. Show the function's log group and the schedule in **EventBridge → Scheduler**.

The handler logic has offline tests that make no AWS calls:

```bash
python infrastructure/cloudformation/tests/test_scheduled_pause.py
```

## How this relates to `capstone.sh pause`

| | `capstone.sh pause` | Scheduled pause |
| --- | --- | --- |
| Runs | From a laptop, by hand | In AWS, on a schedule |
| Also blocks the pipeline's Deploy stage | Yes | No. A release during the pause deploys at 0 tasks, and start brings it up |
| Resume with | `capstone.sh resume` | The `start` action or schedule |

Use one or the other for a given pause. `capstone.sh pause` refuses to run when the services are already at 0.

## Talking points

- **Cost optimization pillar.** Fargate bills per task-second. Three small tasks stopped for 10 hours a night cut compute cost by about 40%. The ALB still bills while idle, so a full teardown remains `capstone.sh cleanup`.
- **Event-driven automation.** Scheduler → Lambda → ECS API is the same pattern behind auto-remediation, nightly reports, and cleanup jobs.
- **Cost of the automation itself:** effectively free. A few Lambda invocations a day and two schedules are within the free tiers.
