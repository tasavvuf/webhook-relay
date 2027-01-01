"""Test Render decisions without credentials or a network connection."""

import subprocess
import unittest
from unittest.mock import call, patch

import deploy_render as render

SHA = "a" * 40
REPO = "example/relay"
SERVICE = {
    "repo": f"https://github.com/{REPO}",
    "branch": "master",
    "autoDeployTrigger": "off",
    "serviceDetails": {"url": "https://relay.onrender.com"},
}


def deploy(status, sha=SHA):
    return {"id": "dep-example", "status": status, "commit": {"id": sha}}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.api = self.enterContext(patch.object(render, "api"))
        self.smoke = self.enterContext(patch.object(render.subprocess, "run"))
        self.enterContext(patch.object(render.time, "sleep"))

    def test_exact_commit_and_poll_before_smoke(self):
        self.api.side_effect = [
            SERVICE,
            [],
            deploy("created"),
            deploy("queued"),
            deploy("live"),
        ]
        render.release(SHA, REPO)
        self.assertEqual(
            self.api.call_args_list[2:],
            [
                call("/deploys", {"commitId": SHA}),
                call("/deploys/dep-example"),
                call("/deploys/dep-example"),
            ],
        )
        self.smoke.assert_called_once()
        self.assertTrue(self.smoke.call_args.kwargs["check"])

    def test_reuses_matching_deploy(self):
        for status in ("live", "build_in_progress"):
            self.api.reset_mock()
            self.api.side_effect = [
                SERVICE,
                [{"deploy": deploy(status)}],
                deploy("live"),
            ]
            render.release(SHA, REPO)
            self.assertEqual(self.api.call_count, 3)
            self.assertFalse(any(len(c.args) > 1 for c in self.api.call_args_list))

    def test_conflicting_deployment(self):
        self.api.side_effect = [SERVICE, [{"deploy": deploy("queued", "other")}]]
        with self.assertRaisesRegex(SystemExit, "in progress"):
            render.release(SHA, REPO)
        self.smoke.assert_not_called()

    def test_rejects_failed_or_wrong_revision(self):
        for result in (
            deploy("build_failed"),
            deploy("live", "other"),
            deploy("canceled"),
        ):
            self.api.side_effect = [SERVICE, [], deploy("queued"), result]
            with self.assertRaises(SystemExit):
                render.release(SHA, REPO)
        self.smoke.assert_not_called()

    def test_auto_deploy_or_wrong_repo(self):
        for change in ({"autoDeployTrigger": "commit"}, {"repo": "other"}):
            self.api.return_value = SERVICE | change
            with self.assertRaises(SystemExit):
                render.release(SHA, REPO)
        self.assertEqual(self.api.call_count, 2)

    def test_deadline(self):
        self.api.side_effect = [SERVICE, [], deploy("queued")]
        with patch.object(render.time, "monotonic", side_effect=[0, 1201]):
            with self.assertRaisesRegex(SystemExit, "20 minutes"):
                render.release(SHA, REPO)
        self.smoke.assert_not_called()

    def test_smoke_failure_blocks_promotion(self):
        self.api.side_effect = [SERVICE, [], deploy("created"), deploy("live")]
        self.smoke.side_effect = subprocess.CalledProcessError(1, "smoke")
        with self.assertRaises(subprocess.CalledProcessError):
            render.release(SHA, REPO)
