"""Pause capstone ECS capacity and restore the previous desired counts."""

import argparse
import json
import os
from pathlib import Path

import boto3

from lifecycle import smoke


def stack_outputs(cf, name):
    stack = cf.describe_stacks(StackName=name)["Stacks"][0]
    if stack["StackStatus"] not in {"CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE"}:
        raise SystemExit(f"Wait for {name} to finish: {stack['StackStatus']}")
    return stack["StackId"], {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}


def ensure_idle(pipeline_client, pipeline):
    pages = pipeline_client.get_paginator("list_pipeline_executions").paginate(pipelineName=pipeline)
    active = {"InProgress", "Stopping"}
    if any(run["status"] in active for page in pages for run in page["pipelineExecutionSummaries"]):
        raise SystemExit("Finish or stop the active CodePipeline execution, then retry this command.")


def manage_capacity(mode, path, session, account, region, prefix):
    cf = session.client("cloudformation")
    ecs = session.client("ecs")
    cp = session.client("codepipeline")
    stack_id, app = stack_outputs(cf, prefix + "-application")
    cicd_id, cicd = stack_outputs(cf, prefix + "-cicd")
    pipeline = cicd["Pipeline"]
    cluster = app["Cluster"]
    services = [app[key] for key in ("FrontendService", "QuestionsService", "ScoringService")]
    identity = {"account": account, "region": region, "app": stack_id, "cicd": cicd_id}
    transition = {"pipelineName": pipeline, "stageName": "Deploy", "transitionType": "Inbound"}

    ensure_idle(cp, pipeline)
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["identity"] != identity or set(saved["counts"]) != set(services):
            raise SystemExit("This pause state belongs to a different deployment.")
    elif mode == "resume":
        raise SystemExit("No saved pause state. Supply the filename used by pause.")
    else:
        response = ecs.describe_services(cluster=cluster, services=services)
        counts = {item["serviceName"]: item["desiredCount"] for item in response["services"]}
        if set(counts) != set(services) or not any(counts.values()):
            raise SystemExit("Expected three ECS services with desired capacity. Check the stack before pausing.")
        deploy_stage = next(item for item in cp.get_pipeline_state(name=pipeline)["stageStates"]
                            if item["stageName"] == "Deploy")
        saved = {"identity": identity, "counts": counts,
                 "deploy_was_enabled": deploy_stage["inboundTransitionState"]["enabled"]}
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            json.dump(saved, handle, indent=2)

    if mode == "pause":
        cp.disable_stage_transition(**transition, reason="Capstone rehearsal paused")
        ensure_idle(cp, pipeline)

    for name, count in saved["counts"].items():
        ecs.update_service(cluster=cluster, service=name, desiredCount=0 if mode == "pause" else count)
    ecs.get_waiter("services_stable").wait(cluster=cluster, services=services)
    if mode == "pause":
        print(f"Paused: all three ECS services are stable at zero tasks. Keep {path} for resume.")
        return

    smoke(app["ApplicationUrl"])
    if saved["deploy_was_enabled"]:
        ensure_idle(cp, pipeline)
        cp.enable_stage_transition(**transition)
    path.unlink()
    print(f"Resumed: original task counts restored and quiz checks passed at {app['ApplicationUrl']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pause", "resume"])
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    account = os.environ["EXPECTED_ACCOUNT_ID"]
    region = os.environ["AWS_REGION"]
    prefix = os.environ["STACK_PREFIX"]
    session = boto3.Session(region_name=region)
    if session.client("sts").get_caller_identity()["Account"] != account:
        raise SystemExit("AWS account mismatch.")
    manage_capacity(args.mode, args.state, session, account, region, prefix)


if __name__ == "__main__":
    main()
