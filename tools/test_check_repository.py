import unittest

from check_repository import problems


class RepositoryChecks(unittest.TestCase):
    def test_rejects_secret_and_generated_paths(self):
        for path in ("a/.env.prod", "a/secrets/key.txt", "bundle.zip", "ca.key", "activation.json", "x/__pycache__/x.pyc"):
            with self.subTest(path=path):
                self.assertTrue(problems(path, b""))

    def test_rejects_key_material_without_echoing_it(self):
        key = b"-----BEGIN " + b"PRIVATE KEY-----\n" + b"A" * 80
        self.assertEqual(problems("notes.txt", key), ["possible credential material"])

    def test_rejects_provider_token(self):
        self.assertEqual(problems("notes.txt", b"ghp_" + b"A" * 36), ["possible credential material"])

    def test_permits_documentation_placeholders(self):
        self.assertEqual(problems("README.md", b"-----BEGIN PRIVATE KEY-----\n..."), [])
        self.assertEqual(problems(".env.example", b"TOKEN=replace-me"), [])

    def test_syntax_errors_are_redacted(self):
        self.assertEqual(problems("example.py", b"def broken("), ["invalid Python or JSON syntax"])
        self.assertEqual(problems("example.json", b'{"invalid":}'), ["invalid Python or JSON syntax"])

    def test_valid_sources_pass(self):
        self.assertEqual(problems("example.py", b"answer = 42"), [])
        self.assertEqual(problems("example.json", b'{"enabled": true}'), [])


if __name__ == "__main__":
    unittest.main()
