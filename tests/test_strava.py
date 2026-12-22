import json
import subprocess
import sys
import tempfile
import time
import unittest
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from test_fit import decode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
import strava
from export_fit import build_fit


class StravaTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = strava.Strava(self.root, build_fit)
        self.ride = "1700000000-0123456789abcdef.jsonl"
        (self.root / "rides").mkdir()
        rows = [{"kind": "start", "utc": 1700000000},
                {"kind": "record", "utc": 1700000001, "power_w": 0, "heart_rate_bpm": 120,
                 "altitude": 370, "distance": 1.1, "speed": 0.9},
                {"kind": "finish", "utc": 1700000001, "distance": 1.1,
                 "ascent": 0, "elapsed": 1, "active": 1}]
        (self.root / "rides" / self.ride).write_text("".join(json.dumps(row)+"\n" for row in rows))
        self.tokens = dict(access_token="access-test", refresh_token="refresh-test", expires_at=int(time.time())+600)
        self.request = self.enterContext(patch("strava.request", return_value=self.tokens))
        self.encryption = self.enterContext(patch("strava.credential", side_effect=self.protect))

    @staticmethod
    def protect(action, data):
        if action == "encrypt":
            return b"mock:" + data[::-1]
        return data[5:][::-1]

    def begin(self):
        url = self.app.handle({"cmd":"begin", "client_id":"12345"})["url"]
        self.assertTrue(url.startswith("https://www.strava.com/oauth/authorize?"))
        fields = parse_qs(urlsplit(url).query)
        self.assertEqual(fields["scope"], ["activity:write"])
        self.assertNotIn("client_secret", fields)
        self.assertTrue(fields["redirect_uri"][0].startswith("http://127.0.0.1:"))
        return fields["redirect_uri"][0] + "?" + urlencode({
            "code": "test-code", "scope": "read,activity:write", "state": fields["state"][0]})

    def connect(self, remember=False):
        result = self.app.handle({"cmd":"authorize", "secret":"client-test", "redirect":self.begin(),
                                  "remember":remember})
        self.assertEqual(result["screen"], "ready")
        self.assertNotIn("client-test", str(result))
        self.assertNotIn("access-test", str(result))
        self.assertEqual(self.request.call_count, 1)
        self.assertEqual(self.request.call_args.args[:2], ("POST", "/oauth/token"))
        self.request.reset_mock()
        return result

    def test_callback_validation(self):
        first = self.begin()
        url = self.begin()
        for value in [first, url.replace("127.0.0.1", "localhost"), url.replace("state=", "state=x"),
                      url.replace("activity", "profile"), url+"&error=access_denied", url+"&code=x", "bad"]:
            with self.assertRaises(strava.StravaError):
                self.app.complete(value, "secret", False)
        self.request.assert_not_called()
        self.app.complete(url, "secret", False)
        with self.assertRaises(strava.StravaError):
            self.app.complete(url, "secret", False)
        self.assertFalse(self.app.store.path.exists())
        self.encryption.assert_not_called()

    def test_connect_before_data_folder_exists(self):
        folder = self.root / "first-run"
        self.app = strava.Strava(folder, build_fit)
        self.assertEqual(self.app.handle({"cmd": "open"})["screen"], "setup")
        self.assertFalse(folder.exists())
        self.assertTrue(self.connect(True)["remembered"])
        self.assertFalse((folder / "rides").exists())
        reopened = strava.Strava(folder, build_fit)
        self.assertTrue(reopened.handle({"cmd": "open"})["remembered"])
        self.request.assert_not_called()

    def test_remember_rotate_forget(self):
        self.connect(True)
        path = self.app.store.path
        if sys.platform != "win32":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("client-test", path.read_text())
        self.app = strava.Strava(self.root, build_fit)
        self.assertTrue(self.app.handle({"cmd":"open"})["remembered"])
        self.app.account["expires_at"] = 0
        self.request.return_value = dict(self.tokens, refresh_token="next-token")
        self.app.headers()
        self.assertIn(b"grant_type=refresh_token", self.request.call_args.args[2])
        self.assertEqual(self.app.store.read()["refresh_token"], "next-token")
        self.app.handle({"cmd":"forget"})
        self.assertFalse(path.exists())
        self.assertIsNone(self.app.account)

    def test_no_plaintext_fallback(self):
        self.encryption.side_effect = subprocess.TimeoutExpired("systemd-creds", 8)
        result = self.connect(True)
        self.assertFalse(result["remembered"])
        self.assertTrue(result["warning"])
        self.assertFalse(self.app.store.path.exists())

    def check_payload(self, include_hr):
        self.connect()
        self.request.return_value = {"id_str": "12345678901234567890", "activity_id": None}
        data = {"cmd":"upload", "ride":self.ride}
        if include_hr:
            data["include_hr"] = True
        self.assertEqual(self.app.handle(data)["screen"], "pending")
        method, path, body, headers = self.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/v3/uploads"))
        self.assertEqual(headers["Authorization"], "Bearer access-test")
        message = BytesParser().parsebytes(b"Content-Type: "+headers["Content-Type"].encode()+b"\r\n\r\n"+body)
        fields = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
                  for part in message.get_payload()}
        self.assertEqual(fields["data_type"], b"fit")
        self.assertEqual(fields["sport_type"], b"VirtualRide")
        self.assertEqual(set(fields), {"data_type", "sport_type", "trainer", "visibility", "external_id", "file"})
        self.assertEqual(fields["visibility"], b"only_me")
        self.assertEqual(fields["trainer"], b"1")
        self.assertNotIn(b"client-test", body)
        self.assertNotIn(b"test-code", body)
        fit = self.root / "out.fit"
        fit.write_bytes(fields["file"])
        messages = decode(fit)
        self.assertEqual([(row["sport"], row["sub_sport"]) for name, row in messages
                          if name in ("lap", "session")], [("cycling", "virtual_activity")] * 2)
        record = next(row for name, row in messages if name=="record")
        self.assertEqual(record["power"], 0)
        self.assertFalse(any("position" in key or "serial" in key for _, row in messages for key in row))
        self.assertEqual(record.get("heart_rate"), 120 if include_hr else None)
        self.assertEqual(self.app.handle(data)["screen"], "pending")
        self.assertEqual(self.request.call_count, 1)
        self.request.return_value = {"activity_id": 9007199254740993}
        done = self.app.handle({"cmd":"status", "ride":self.ride})
        self.assertEqual(done["screen"], "done")
        self.assertEqual(done["activity_id"], "9007199254740993")
        self.assertEqual(self.app.handle({"cmd":"open", "ride":self.ride}), done)
        self.assertEqual(self.request.call_args.args, ("GET", "/api/v3/uploads/12345678901234567890"))
        self.assertEqual(self.app.handle(data)["screen"], "done")
        self.assertEqual(self.request.call_count, 2)

    def test_private_fit(self):
        self.check_payload(False)

    def test_opt_in_heart_rate(self):
        self.check_payload(True)

    def test_no_unintended_retry(self):
        self.connect()
        for error in [strava.Offline("offline"), strava.HttpError(429)]:
            self.request.side_effect = error
            with self.assertRaises(strava.StravaError):
                self.app.upload(self.ride, False)
            self.assertNotIn(self.ride, self.app.uploads)
        self.request.side_effect = strava.StravaError("timeout")
        for _ in range(2):
            self.assertEqual(self.app.upload(self.ride, False)["screen"], "uncertain")
        self.assertEqual(self.request.call_count, 3)

    def test_reject_incomplete_and_unrelated_files(self):
        self.connect()
        (self.root / "rides" / self.ride).write_text('{"kind":"start","utc":1700000000}')
        for name in [self.ride, "../"+self.ride, "demo", ""]:
            with self.assertRaises(strava.StravaError):
                self.app.upload(name, False)
        self.request.assert_not_called()

    def test_duplicate(self):
        self.connect()
        self.request.return_value = {"id": 73, "error": "duplicate of activity"}
        for _ in range(2):
            result = self.app.upload(self.ride, False)
            self.assertEqual(result["screen"], "done")
            self.assertIn("already", result["message"])
            self.assertNotIn("activity_id", result)
        self.assertEqual(self.request.call_count, 1)

    def test_activity_id_is_separate_from_upload_id(self):
        self.connect()
        self.request.return_value = {"id": 789, "activity_id": "123/other"}
        self.assertEqual(self.app.upload(self.ride, False), {"screen": "pending", "id": "789"})
        self.request.return_value = {"id": 789, "activity_id": 123}
        self.assertEqual(self.app.status(self.ride)["activity_id"], "123")

    def test_synchronous_completion(self):
        self.connect()
        self.request.return_value = {"activity_id": 123, "activity_id_str": "123", "id": 456}
        self.assertEqual(self.app.upload(self.ride, False)["activity_id"], "123")
        self.assertEqual(self.app.status(self.ride)["activity_id"], "123")
        self.request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
