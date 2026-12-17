"""Verify a release or remove the resources owned by this capstone."""

import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

import boto3
from botocore.exceptions import ClientError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["snapshot", "verify", "cleanup", "preflight"])
    parser.add_argument("evidence", nargs="?", type=Path)
    parser.add_argument("--output", type=Path, help="Where to save the verification result")
    args = parser.parse_args()
    if args.output and args.mode != "verify":
        parser.error("--output is only supported for verification")
    if args.mode != "preflight" and not args.evidence:
        parser.error("Supply a local evidence file path")

    account = os.environ["EXPECTED_ACCOUNT_ID"]
    region = os.environ["AWS_REGION"]
    prefix = os.environ["STACK_PREFIX"]
    session = boto3.Session(region_name=region)
    if session.client("sts").get_caller_identity()["Account"] != account:
        raise SystemExit("AWS account mismatch")
    scope = {"account": account, "region": region, "prefix": prefix}
    if args.mode == "preflight":
        preflight(session)
        return

    cf = session.client("cloudformation")
    if args.mode == "cleanup":
        cleanup(session, cf, scope, args.evidence)
        return

    app = cf.describe_stacks(StackName=f"{prefix}-application")["Stacks"][0]
    outputs = {entry["OutputKey"]: entry["OutputValue"] for entry in app["Outputs"]}
    current = release_state(session, outputs, require_success=args.mode == "verify")
    previous = None
    if args.mode == "verify":
        previous = json.loads(args.evidence.read_text(encoding="utf-8"))
        if previous["scope"] != scope or previous["stack"] != app["StackId"]:
            raise SystemExit("Evidence belongs to another deployment")
        for service, state in current.items():
            before = previous["services"][service]
            if state["target"] == before["target"] or state["task"] == before["task"]:
                raise SystemExit(f"{service}: expected a new task revision and target-group cutover")
            if state["deployment"] == before["deployment"] or state["status"] != "SUCCESSFUL":
                raise SystemExit(f"{service}: expected a new successful ECS deployment")
    smoke(outputs["ApplicationUrl"])
    result = {"scope": scope, "stack": app["StackId"], "services": current}
    if previous:
        result["previous"] = previous["services"]
    destination = args.evidence
    if previous is not None:
        destination = args.output or args.evidence.with_suffix(".verified.json")
    with destination.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(f"{args.mode} evidence saved to {destination}")


def preflight(session):
    arn = os.getenv("CERTIFICATE_ARN", "")
    host = os.getenv("DOMAIN_NAME", "").lower()
    zone_id = os.getenv("HOSTED_ZONE_ID", "")
    if os.getenv("USE_CLOUDFRONT") == "yes":
        if any((arn, host, zone_id)):
            raise SystemExit("Leave custom certificate and DNS settings blank for CloudFront practice mode")
        session.client("cloudfront").list_distributions(MaxItems="1")
        lists = session.client("ec2").describe_managed_prefix_lists(Filters=[{
            "Name": "prefix-list-name",
            "Values": ["com.amazonaws.global.cloudfront.origin-facing"],
        }])["PrefixLists"]
        if not lists:
            raise SystemExit("CloudFront origin prefix list is unavailable in this region")
        return
    if os.getenv("REQUIRE_HTTPS") == "yes" and not arn:
        raise SystemExit("This environment requires an ACM certificate and a public hostname")
    if bool(arn) != bool(host) or (zone_id and not arn):
        raise SystemExit("HTTPS requires both CERTIFICATE_ARN and DOMAIN_NAME")
    if not arn:
        return
    cert = session.client("acm").describe_certificate(CertificateArn=arn)["Certificate"]
    names = {name.lower() for name in cert["SubjectAlternativeNames"]}
    wildcard = "*." + host.partition(".")[2]
    if cert["Status"] != "ISSUED" or not ({host, wildcard} & names):
        raise SystemExit("Supply an issued regional ACM certificate covering DOMAIN_NAME")
    if zone_id:
        zone = session.client("route53").get_hosted_zone(Id=zone_id)["HostedZone"]
        domain = zone["Name"].rstrip(".").lower()
        if zone["Config"]["PrivateZone"] or not (host == domain or host.endswith("." + domain)):
            raise SystemExit("Use a public hosted zone containing DOMAIN_NAME")


def release_state(session, outputs, require_success):
    ecs = session.client("ecs")
    elb = session.client("elbv2")
    cluster = outputs["Cluster"]
    states = {}
    for name in ("Questions", "Scoring", "Frontend"):
        service_name = outputs[f"{name}Service"]
        service = ecs.describe_services(cluster=cluster, services=[service_name])["services"][0]
        if service["deploymentConfiguration"].get("strategy") != "BLUE_GREEN":
            raise SystemExit(f"{name}: ECS strategy is not BLUE_GREEN")
        deployments = ecs.list_service_deployments(cluster=cluster, service=service_name)["serviceDeployments"]
        latest = max(deployments, key=lambda item: item.get("createdAt") or item["startedAt"], default={})
        if require_success and latest.get("status") != "SUCCESSFUL":
            raise SystemExit(f"{name}: latest deployment status is {latest.get('status', 'unavailable')}")
        rule = elb.describe_rules(RuleArns=[outputs[f"{name}ProductionRule"]])["Rules"][0]
        forward = next(action for action in rule["Actions"] if action["Type"] == "forward")
        groups = forward["ForwardConfig"]["TargetGroups"]
        active = [group["TargetGroupArn"] for group in groups if group.get("Weight", 0) > 0]
        if len(groups) != 2 or len(active) != 1:
            raise SystemExit(f"{name}: wait for production to settle on one of two target groups")
        health = elb.describe_target_health(TargetGroupArn=active[0])["TargetHealthDescriptions"]
        healthy = sum(entry["TargetHealth"]["State"] == "healthy" for entry in health)
        if service["desiredCount"] < 1 or healthy < service["desiredCount"]:
            raise SystemExit(f"{name}: production targets are not healthy")
        states[name] = {
            "task": service["taskDefinition"],
            "target": active[0],
            "deployment": latest.get("serviceDeploymentArn"),
            "status": latest.get("status"),
        }
    return states


def smoke(url):
    with urlopen(url, timeout=20) as response:
        if response.status != 200:
            raise SystemExit("Frontend smoke test failed")
    with urlopen(url + "/api/scoring/version", timeout=20) as response:
        json.load(response)
    with urlopen(url + "/api/quiz-data", timeout=30) as response:
        quiz = json.load(response)
    if os.getenv("SEED_DATA", "yes") == "yes":
        entry = next((item for item in quiz["sets"] if item["questions"]), None)
        if not entry:
            raise SystemExit("Questions API returned no seeded questions")
        question = entry["questions"][0]
        request = Request(
            url + "/api/score",
            data=json.dumps({
                "setId": entry["id"],
                "number": question["number"],
                "selected": [question["options"][0]["letter"]],
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=20) as response:
            if not isinstance(json.load(response).get("isCorrect"), bool):
                raise SystemExit("Scoring API did not return a score for a seeded question")
    if url.startswith("https://"):
        with urlopen(url.replace("https://", "http://", 1), timeout=20) as response:
            if response.url != url + "/":
                raise SystemExit("HTTP did not redirect to the configured HTTPS hostname")


def get_stack(cf, name):
    try:
        return cf.describe_stacks(StackName=name)["Stacks"][0]
    except ClientError as error:
        details = error.response["Error"]
        if details["Code"] == "ValidationError" and "does not exist" in details["Message"]:
            return None
        raise


def cleanup(session, cf, scope, evidence):
    prefix = scope["prefix"]
    layers = ("scheduler", "cicd", "application", "foundation")
    if evidence.exists():
        inventory = json.loads(evidence.read_text(encoding="utf-8"))
        if inventory["scope"] != scope:
            raise SystemExit("Cleanup inventory belongs to another environment")
    else:
        inventory = {"scope": scope, "stacks": {}}
        for layer in layers:
            stack = get_stack(cf, f"{prefix}-{layer}")
            if stack:
                pages = cf.get_paginator("list_stack_resources").paginate(StackName=stack["StackId"])
                resources = [entry for page in pages for entry in page["StackResourceSummaries"]]
                inventory["stacks"][layer] = {"id": stack["StackId"], "resources": resources}
        with evidence.open("x", encoding="utf-8") as handle:
            json.dump(inventory, handle, indent=2, default=str)

    for layer in layers:
        saved = inventory["stacks"].get(layer, {})
        live = get_stack(cf, f"{prefix}-{layer}")
        if live and live["StackId"] != saved.get("id"):
            raise SystemExit(f"{layer}: current stack differs from saved inventory")
        if live:
            if layer == "cicd" and live["StackStatus"] != "DELETE_IN_PROGRESS":
                pipeline = physical_id(saved, "Pipeline")
                build = physical_id(saved, "Build")
                require_idle_pipeline(session, pipeline, build)
            if live["StackStatus"] != "DELETE_IN_PROGRESS":
                cf.delete_stack(StackName=live["StackId"])
            cf.get_waiter("stack_delete_complete").wait(StackName=live["StackId"])
        if layer == "cicd":
            bucket = physical_id(saved, "Artifacts")
            if bucket:
                remove_bucket(session.client("s3"), bucket, scope["account"])
    remaining = [layer for layer in layers if get_stack(cf, f"{prefix}-{layer}")]
    if remaining:
        raise SystemExit(f"CloudFormation still reports these active stacks: {', '.join(remaining)}")
    print("Verified all stack names are absent. Artifact bucket removal completed if applicable.")
    print(f"Original physical resource IDs are recorded in {evidence}.")


def physical_id(stack, logical_id):
    return next((item.get("PhysicalResourceId") for item in stack.get("resources", [])
                 if item["LogicalResourceId"] == logical_id), None)


def require_idle_pipeline(session, pipeline, build):
    if pipeline:
        cp = session.client("codepipeline")
        state = cp.get_pipeline_state(name=pipeline)["stageStates"]
        for stage in state:
            transition = stage.get("inboundTransitionState")
            if stage["stageName"] != "Source" and transition and transition["enabled"]:
                cp.disable_stage_transition(
                    pipelineName=pipeline, stageName=stage["stageName"],
                    transitionType="Inbound", reason="Capstone teardown")
        pages = cp.get_paginator("list_pipeline_executions").paginate(pipelineName=pipeline)
        if any(run["status"] in ("InProgress", "Stopping")
               for page in pages for run in page["pipelineExecutionSummaries"]):
            raise SystemExit("Stop or finish active pipeline executions, then retry cleanup")
    if build:
        client = session.client("codebuild")
        for page in client.get_paginator("list_builds_for_project").paginate(projectName=build):
            ids = page["ids"]
            if ids and any(not entry["buildComplete"]
                           for entry in client.batch_get_builds(ids=ids)["builds"]):
                raise SystemExit("Stop or finish active CodeBuild builds, then retry cleanup")


def remove_bucket(s3, bucket, account):
    owner = {"Bucket": bucket, "ExpectedBucketOwner": account}
    try:
        while True:
            page = s3.list_object_versions(**owner, MaxKeys=1000)
            entries = page.get("Versions", []) + page.get("DeleteMarkers", [])
            if not entries:
                break
            objects = [{"Key": entry["Key"], "VersionId": entry["VersionId"]} for entry in entries]
            result = s3.delete_objects(**owner, Delete={"Objects": objects, "Quiet": True})
            if result.get("Errors"):
                raise SystemExit(f"S3 version deletion failed for {bucket}")
        s3.delete_bucket(**owner)
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchBucket":
            raise


if __name__ == "__main__":
    main()
