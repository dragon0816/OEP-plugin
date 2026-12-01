import json
import unittest

import support
import kd_deploy

FAKE_CREDENTIAL = "fake-credential-value-for-tests"
FAKE_ACCOUNT = "0123456789abcdef0123456789abcdef"
ENVIRON = {"OEP_CREDENTIAL_CLOUDFLARE_PAGES_TOKEN": FAKE_CREDENTIAL, "OEP_CREDENTIAL_CLOUDFLARE_ACCOUNT_ID": FAKE_ACCOUNT}


def site():
    return support.compile_sample()["site"]


class Recorder:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, method, url, headers, body=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        path = url.split("/client/v4", 1)[1]
        if self.fail_on and self.fail_on in path:
            return 403, {"success": False, "errors": [{"message": f"denied for {headers['Authorization']}"}]}
        if path.endswith("/upload-token"):
            return 200, {"success": True, "result": {"jwt": "upload-jwt-value"}}
        if path == "/pages/assets/check-missing":
            hashes = json.loads(body)["hashes"]
            return 200, {"success": True, "result": hashes[1:]}
        if path.endswith("/deployments"):
            return 200, {"success": True, "result": {"id": "dep-1", "url": "https://example.invalid/deployment"}}
        return 200, {"success": True, "result": None}


class DeployTest(unittest.TestCase):
    def test_dry_run_sends_nothing_and_holds_no_secret(self):
        def transport(*args):
            raise AssertionError("dry run must not send requests")

        summary = kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=True, environ=ENVIRON, transport=transport)
        self.assertEqual(summary["mode"], "dry-run")
        self.assertEqual(summary["credentials"], {"cloudflare-pages-token": True, "cloudflare-account-id": True})
        self.assertEqual(len(summary["requests"]), 5)
        self.assertNotIn("/_headers", summary["manifest"])
        self.assertIn("/index.html", summary["manifest"])
        self.assertIn("/data/tree.json", summary["manifest"])
        text = json.dumps(summary)
        self.assertNotIn(FAKE_CREDENTIAL, text)
        self.assertNotIn(FAKE_ACCOUNT, text)
        self.assertTrue(all(request["url"].startswith("https://api.cloudflare.com/") for request in summary["requests"]))

    def test_live_upload_flow(self):
        recorder = Recorder()
        files = site()
        summary = kd_deploy.deploy(files, {"project": "kd-demo", "branch": "main"}, dry_run=False, environ=ENVIRON,
                                   transport=recorder)
        paths = [(call["method"], call["url"].split("/client/v4", 1)[1]) for call in recorder.calls]
        base = f"/accounts/{FAKE_ACCOUNT}/pages/projects/kd-demo"
        self.assertEqual(paths, [("GET", f"{base}/upload-token"), ("POST", "/pages/assets/check-missing"),
                                 ("POST", "/pages/assets/upload"), ("POST", "/pages/assets/upsert-hashes"),
                                 ("POST", f"{base}/deployments")])
        self.assertEqual(recorder.calls[0]["headers"]["Authorization"], f"Bearer {FAKE_CREDENTIAL}")
        self.assertEqual(recorder.calls[1]["headers"]["Authorization"], "Bearer upload-jwt-value")
        uploaded = json.loads(recorder.calls[2]["body"])
        self.assertEqual(len(uploaded), len(files) - 2, "one asset already uploaded, _headers sent separately")
        self.assertTrue(all(item["base64"] for item in uploaded))
        deployment = recorder.calls[4]
        self.assertTrue(deployment["headers"]["Content-Type"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="manifest"', deployment["body"])
        self.assertIn(b'filename="_headers"', deployment["body"])
        self.assertEqual(summary["url"], "https://example.invalid/deployment")
        self.assertEqual(summary["uploaded"], len(files) - 2)
        self.assertNotIn(FAKE_CREDENTIAL, json.dumps(summary))

    def test_errors_are_redacted(self):
        with self.assertRaises(kd_deploy.DeployError) as caught:
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ=ENVIRON, transport=Recorder("upload-token"))
        message = str(caught.exception)
        self.assertIn("403", message)
        self.assertNotIn(FAKE_CREDENTIAL, message)
        self.assertNotIn(FAKE_ACCOUNT, message)
        self.assertIn("<redacted>", message)

    def test_credentials_come_only_from_the_environment(self):
        import kd_host

        with self.assertRaises(kd_host.HostContractError):
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ={}, transport=Recorder())
        bad = dict(ENVIRON, OEP_CREDENTIAL_CLOUDFLARE_ACCOUNT_ID="not-an-account")
        with self.assertRaises(kd_deploy.DeployError):
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ=bad, transport=Recorder())

    def test_config_and_hosts_are_checked(self):
        for config in ({"project": "Bad Name"}, {"project": "ok", "branch": "-x"}, {"project": "ok", "tokenCredential": "UPPER"}):
            with self.subTest(config=config), self.assertRaises((kd_deploy.DeployError, ValueError)):
                kd_deploy.plan(site(), config)
        with self.assertRaises(kd_deploy.DeployError):
            kd_deploy.urllib_transport("GET", "https://example.invalid/x", {})
        with self.assertRaises(kd_deploy.DeployError):
            kd_deploy.urllib_transport("GET", "http://api.cloudflare.com/client/v4", {})


if __name__ == "__main__":
    unittest.main()
