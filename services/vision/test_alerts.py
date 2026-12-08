import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import alerts


class EnvTest(unittest.TestCase):
    def test_reads_key_values_and_skips_comments(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env.local"
            path.write_text('# note\nVIBER_TOKEN="abc"\nVIBER_RECEIVER=xyz\nbroken line\n')
            with mock.patch.dict(alerts.os.environ, {}, clear=True):
                self.assertEqual(alerts.read_env(path), {"VIBER_TOKEN": "abc", "VIBER_RECEIVER": "xyz"})


class ViberTest(unittest.TestCase):
    def test_body_is_a_text_message_to_the_owner(self):
        body = json.loads(alerts.viber_body("owner-id", "Сэжигтэй этгээд"))
        self.assertEqual((body["receiver"], body["type"], body["text"]), ("owner-id", "text", "Сэжигтэй этгээд"))

    def test_nothing_is_sent_without_a_token(self):
        with mock.patch.object(alerts, "urlopen") as urlopen:
            alerts.send_viber("hi", {"VIBER_RECEIVER": "owner-id"})
        urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
