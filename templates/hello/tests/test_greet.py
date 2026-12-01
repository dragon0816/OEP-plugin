import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from oep_plugin_testing import BrokerError, FakeHost, load_worker  # noqa: E402


class GreetTest(unittest.TestCase):
    def setUp(self):
        self.host = FakeHost.from_manifest(ROOT / "manifest.json")
        self.worker = load_worker(ROOT / "payload" / "greet.py")

    def test_returns_greeting_and_posts_declared_event(self):
        with self.host.installed():
            result = self.worker["run"]({})
        self.assertEqual(result, {"message": "Hello from a synthetic OEP plugin."})
        self.assertEqual(self.host.events, [{"type": "example.hello.greeting", "payload": result}])

    def test_host_rejects_undeclared_event(self):
        with self.host.installed():
            from oep_plugin import post_event
            with self.assertRaises(BrokerError) as raised:
                post_event("example.hello.other", {"message": "x"})
        self.assertEqual(str(raised.exception), "event-undeclared")

    def test_template_requests_no_source_access(self):
        with self.host.installed():
            from oep_plugin import call
            with self.assertRaises(BrokerError):
                call("sources.list")


if __name__ == "__main__":
    unittest.main()
