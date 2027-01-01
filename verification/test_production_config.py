"""Run with python -m unittest discover -s verification -p test_production_config.py."""
from copy import deepcopy
import unittest

from production_config import fixture_env, resolve, validate


class ProductionConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.services = resolve(fixture_env(), True)

    def test_fixture(self):
        validate(self.services)

    def test_internal_proxy_bypass(self):
        for key in ("NO_PROXY", "no_proxy"):
            bypass = self.services["caddy"]["environment"][key].split(",")
            self.assertTrue({"backend", "frontend"}.issubset(bypass))

    def test_missing_key(self):
        env = fixture_env()
        del env["SECRET_KEY"]
        with self.assertRaises(SystemExit):
            resolve(env, True)

    def test_public_ports(self):
        for name in self.services:
            with self.subTest(service=name), self.assertRaises(SystemExit):
                services = deepcopy(self.services)
                services[name]["ports"] = [{"host_ip": "0.0.0.0", "published": "8080", "target": 80}]
                validate(services)

    def test_unsafe_settings(self):
        for key, value in [
            ("FRONTEND_URL", "http://localhost:3000"),
            ("FRONTEND_URL", "https://study.example.org/auth"),
            ("R2_ENDPOINT_URL", "http://storage.example.org"),
            ("GOOGLE_CLIENT_ID", "your-google-client-id"),
            ("SECRET_KEY", "short"),
            ("DEBUG", "true"),
        ]:
            with self.subTest(setting=key), self.assertRaises(SystemExit):
                services = deepcopy(self.services)
                for role in ("backend", "worker"):
                    services[role]["environment"][key] = value
                validate(services)
