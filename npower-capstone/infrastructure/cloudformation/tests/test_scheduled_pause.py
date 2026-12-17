"""Offline tests for the scheduled-pause Lambda code embedded in scheduler.json. No AWS calls."""
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.dont_write_bytecode = True
TEMPLATE = Path(__file__).resolve().parents[1] / "scheduler.json"
SERVICES = ["quiz-FrontendService", "quiz-QuestionsService", "quiz-ScoringService"]


def load(ecs):
    code = json.loads(TEMPLATE.read_text(encoding="utf-8"))["Resources"]["PauseFunction"]["Properties"]["Code"]["ZipFile"]
    module = types.ModuleType("index")
    env = {"CLUSTER": "quiz-Cluster", "SERVICES": ",".join(SERVICES)}
    with patch.dict(os.environ, env), patch.dict(sys.modules, boto3=MagicMock(client=MagicMock(return_value=ecs))):
        exec(compile(code, "index.py", "exec"), module.__dict__)
    return module


def service(name, desired, tags=None, rollout="COMPLETED"):
    return {"serviceName": name, "serviceArn": f"arn:aws:ecs:us-east-1:111111111111:service/quiz-Cluster/{name}",
            "desiredCount": desired, "tags": tags or [], "deployments": [{"rolloutState": rollout}]}


class ScheduledPause(unittest.TestCase):
    def test_stop_records_count_and_scales_to_zero(self):
        ecs = MagicMock()
        ecs.describe_services.return_value = {"services": [service(n, 2) for n in SERVICES]}
        result = load(ecs).handler({"action": "stop"}, None)
        self.assertEqual(ecs.update_service.call_count, 3)
        for call in ecs.update_service.call_args_list:
            self.assertEqual(call.kwargs["desiredCount"], 0)
        for call in ecs.tag_resource.call_args_list:
            self.assertEqual(call.kwargs["tags"], [{"key": "capstone:resume-count", "value": "2"}])
        self.assertEqual(result["services"][SERVICES[0]], "2 -> 0")

    def test_scheduled_event_defaults_to_stop(self):
        ecs = MagicMock()
        ecs.describe_services.return_value = {"services": [service(n, 1) for n in SERVICES]}
        self.assertEqual(load(ecs).handler({}, None)["action"], "stop")

    def test_stop_skips_during_deployment(self):
        ecs = MagicMock()
        ecs.describe_services.return_value = {"services": [service(SERVICES[0], 1, rollout="IN_PROGRESS")] +
                                              [service(n, 1) for n in SERVICES[1:]]}
        result = load(ecs).handler({"action": "stop"}, None)
        self.assertIn("skipped", result)
        ecs.update_service.assert_not_called()

    def test_start_restores_recorded_count(self):
        ecs = MagicMock()
        tag = [{"key": "capstone:resume-count", "value": "2"}]
        ecs.describe_services.return_value = {"services": [service(n, 0, tag) for n in SERVICES]}
        load(ecs).handler({"action": "start"}, None)
        for call in ecs.update_service.call_args_list:
            self.assertEqual(call.kwargs["desiredCount"], 2)

    def test_start_leaves_running_services_alone(self):
        ecs = MagicMock()
        ecs.describe_services.return_value = {"services": [service(n, 1) for n in SERVICES]}
        result = load(ecs).handler({"action": "start"}, None)
        ecs.update_service.assert_not_called()
        self.assertEqual(result["services"][SERVICES[0]], "already running")

    def test_rejects_unknown_action(self):
        with self.assertRaises(ValueError):
            load(MagicMock()).handler({"action": "delete"}, None)


if __name__ == "__main__":
    unittest.main()
