import base64
import json
import unittest

import support
import kd_deploy
from oep_plugin_testing import BrokerError, FakeHost

FAKE_CREDENTIAL = "fake-credential-value-for-tests"
FAKE_ACCOUNT = "0123456789abcdef0123456789abcdef"
ENVIRON = {"OEP_CREDENTIAL_CLOUDFLARE_PAGES_TOKEN": FAKE_CREDENTIAL, "OEP_CREDENTIAL_CLOUDFLARE_ACCOUNT_ID": FAKE_ACCOUNT}


def site():
    return support.compile_sample()["site"]


class Recorder:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, params):
        method, url, headers = (params[key] for key in ("method", "url", "headers"))
        body = base64.b64decode(params["bodyBase64"]) if "bodyBase64" in params else None
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        path = url.split("/client/v4", 1)[1]
        if self.fail_on and self.fail_on in path:
            status, data = 403, {"success": False, "errors": [{"message": f"denied for {headers['Authorization']}"}]}
        else:
            status = 200
            if path.endswith("/upload-token"):
                result = {"jwt": "upload-jwt-value"}
            elif path == "/pages/assets/check-missing":
                result = json.loads(body)["hashes"][1:]
            elif path.endswith("/deployments"):
                result = {"id": "dep-1", "url": "https://example.invalid/deployment"}
            else:
                result = None
            data = {"success": True, "result": result}
        return {"status": status, "contentType": "application/json",
                "bodyBase64": base64.b64encode(json.dumps(data).encode("utf-8")).decode("ascii")}


def broker(recorder):
    return FakeHost.from_manifest(support.ROOT / "manifest.json", network_reply=recorder).call


class DeployTest(unittest.TestCase):
    def test_dry_run_sends_nothing_and_holds_no_secret(self):
        def transport(*args):
            raise AssertionError("dry run must not send requests")

        summary = kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=True, environ=ENVIRON, call=transport)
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
                                   call=broker(recorder))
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
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ=ENVIRON, call=broker(Recorder("upload-token")))
        message = str(caught.exception)
        self.assertIn("403", message)
        self.assertNotIn(FAKE_CREDENTIAL, message)
        self.assertNotIn(FAKE_ACCOUNT, message)
        self.assertIn("<redacted>", message)

    def test_credentials_come_only_from_the_environment(self):
        import kd_host

        with self.assertRaises(kd_host.HostContractError):
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ={}, call=broker(Recorder()))
        bad = dict(ENVIRON, OEP_CREDENTIAL_CLOUDFLARE_ACCOUNT_ID="not-an-account")
        with self.assertRaises(kd_deploy.DeployError):
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ=bad, call=broker(Recorder()))

    def test_config_and_hosts_are_checked(self):
        for config in ({"project": "Bad Name"}, {"project": "ok", "branch": "-x"}, {"project": "ok", "tokenCredential": "UPPER"}):
            with self.subTest(config=config), self.assertRaises((kd_deploy.DeployError, ValueError)):
                kd_deploy.plan(site(), config)
        call = broker(Recorder())
        with self.assertRaisesRegex(BrokerError, "^runtime-forbidden$"):
            call("network.request", url="https://example.invalid/x", method="GET")
        with self.assertRaisesRegex(BrokerError, "^runtime-input$"):
            call("network.request", url="http://api.cloudflare.com/client/v4", method="GET")
        with self.assertRaisesRegex(BrokerError, "^runtime-input$"):
            call("network.request", url="https://api.cloudflare.com/client/v4", method="GET", bodyBase64="")
        with self.assertRaisesRegex(kd_deploy.DeployError, "requires the OEP worker network broker"):
            kd_deploy.deploy(site(), {"project": "kd-demo"}, dry_run=False, environ=ENVIRON)



if __name__ == "__main__":
    unittest.main()
