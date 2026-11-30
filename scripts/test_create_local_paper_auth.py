import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from create_local_paper_auth import provision


class LocalPaperSetupTest(TestCase):
    def test_creates_default_files_once_and_keeps_only_the_token_hash(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary) / "var/local-paper"
            auth, config = directory / "auth.json", directory / "config.json"
            token = provision(auth, config, directory)
            self.assertIsNotNone(token)
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            original = auth.read_text()
            operator = json.loads(original)["bearer"]["local-operator"]
            self.assertNotIn(token, original)
            self.assertEqual(operator["sha256"], sha256(token.encode()).hexdigest())
            self.assertEqual(json.loads(config.read_text())["instrument"], "BTC/EUR")
            self.assertIsNone(provision(auth, config, directory))
            self.assertEqual(auth.read_text(), original)

    def test_uses_explicit_inputs_without_creating_defaults(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            auth, config = root / "auth.json", root / "config.json"
            auth.write_text("{}")
            directory = root / "var/local-paper"
            with self.assertRaisesRegex(ValueError, "does not exist"):
                provision(auth, config, directory)
            config.write_text("{}")
            self.assertIsNone(provision(auth, config, directory))
            self.assertFalse(directory.exists())
