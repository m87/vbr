import http.client
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import time
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlencode, urlsplit

ORIGIN = "www.strava.com"
UPLOADS = "/api/v3/uploads"


class StravaError(Exception):
    pass


class Offline(StravaError):
    pass


class HttpError(StravaError):
    def __init__(self, status):
        self.status = status
        messages = {
            400: "Strava rejected the request. Check the details and try again.",
            401: "Strava needs a new authorization. Reconnect your account.",
            403: "Strava denied access. Check your upload permission.",
            429: "Strava's request limit was reached. Try again later.",
        }
        super().__init__(messages.get(status, "Strava is unavailable. Try again later."))


def request(method, path, body=None, headers=None):
    context = ssl.create_default_context()
    if sys.platform == "darwin":
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    connection = http.client.HTTPSConnection(ORIGIN, timeout=15, context=context)
    try:
        try:
            connection.connect()
        except (OSError, http.client.HTTPException) as exc:
            raise Offline("Cannot connect to Strava. Check your internet connection and try again.") from exc
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        if response.status not in (200, 201):
            raise HttpError(response.status)
        result = json.loads(response.read(65536))
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise StravaError("Could not reach Strava or read its response. Check your connection.") from exc
    finally:
        connection.close()


def credential(action, data):
    if sys.platform != "linux":
        raise OSError("Encrypted credential storage requires Linux.")
    return subprocess.run(
        ["/usr/bin/systemd-creds", action, "--user", "--name=vbr.strava", "-", "-"],
        input=data, capture_output=True, check=True, timeout=8,
    ).stdout


class Store:
    def __init__(self, folder):
        self.path = folder / "strava.cred"

    def read(self):
        if not self.path.exists():
            return None
        try:
            return json.loads(credential("decrypt", self.path.read_bytes()))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise StravaError("Cannot unlock the saved connection. Forget it to sign in again.") from exc

    def write(self, data):
        temporary = None
        try:
            encrypted = credential("encrypt", json.dumps(data).encode())
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                temporary = out.name
                out.write(encrypted)
            os.replace(temporary, self.path)
        except (OSError, subprocess.SubprocessError) as exc:
            raise StravaError("Could not save credentials. This connection will last until you quit.") from exc
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def clear(self):
        self.path.unlink(missing_ok=True)


def multipart(payload, ride_id):
    boundary = secrets.token_hex(24)
    parts = []
    fields = {"data_type": "fit", "sport_type": "VirtualRide", "trainer": "1",
              "visibility": "only_me", "external_id": ride_id}
    for key, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="vbr.fit"\r\n'
                  'Content-Type: application/octet-stream\r\n\r\n').encode())
    parts.extend((payload, f"\r\n--{boundary}--\r\n".encode()))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class Strava:
    def __init__(self, folder, build_fit):
        self.rides = folder / "rides"
        self.build_fit = build_fit
        self.store = Store(folder)
        self.account = None
        self.auth = None
        self.remember = False
        self.warning = ""
        self.uploads = {}

    def begin(self, client_id):
        if not re.fullmatch(r"[1-9][0-9]{0,11}", client_id):
            raise StravaError("Enter the numeric Client ID from Strava.")
        self.auth = {
            "client_id": client_id,
            "state": secrets.token_hex(24),
            "redirect_uri": f"http://127.0.0.1:{49152 + secrets.randbelow(16384)}/strava/callback",
            "response_type": "code", "approval_prompt": "force", "scope": "activity:write",
        }
        return {"screen": "authorize", "url": f"https://{ORIGIN}/oauth/authorize?{urlencode(self.auth)}"}

    def complete(self, redirect, secret, remember):
        if not self.auth:
            raise StravaError("Make a new authorization link first.")
        if not secret or not secret.isascii() or any(c.isspace() for c in secret):
            raise StravaError("Enter the Client Secret from your Strava API settings.")
        try:
            url = urlsplit(redirect)
            query = parse_qs(url.query, max_num_fields=16)
        except ValueError as exc:
            raise StravaError("Paste the full redirect URL from the address bar.") from exc
        if (url._replace(query="").geturl() != self.auth["redirect_uri"] or
                query.get("state") != [self.auth["state"]]):
            raise StravaError("This URL does not match the sign-in link. Copy the full redirect URL.")
        if "error" in query:
            raise StravaError("Access declined. Copy a new link to try again.")
        if len(query.get("code", [])) != 1 or "activity:write" not in query.get("scope", [""])[0].split(","):
            raise StravaError("Allow activity uploads and paste the full return URL.")
        data = {"client_id": self.auth["client_id"], "client_secret": secret}
        tokens = self.exchange(dict(data, code=query["code"][0], grant_type="authorization_code"))
        self.auth = None
        self.remember = remember
        self.account = data
        self.set_tokens(tokens)
        return self.ready()

    def exchange(self, fields):
        try:
            tokens = request("POST", "/oauth/token", urlencode(fields).encode(),
                             {"Content-Type": "application/x-www-form-urlencoded"})
        except HttpError as exc:
            if exc.status in (400, 401):
                if "refresh_token" in fields:
                    self.account = None
                    self.store.clear()
                    raise StravaError("Your connection expired. Authorize again.") from exc
                raise StravaError("Check your Client Secret and make a new sign-in link.") from exc
            raise
        if not (tokens.get("access_token") and tokens.get("refresh_token") and isinstance(tokens.get("expires_at"), int)):
            raise StravaError("Strava did not return valid credentials.")
        return tokens

    def set_tokens(self, tokens):
        for key in ("access_token", "refresh_token", "expires_at"):
            self.account[key] = tokens[key]
        if self.remember:
            try:
                self.store.write(self.account)
            except StravaError as exc:
                self.warning = str(exc)
                self.remember = False

    def ready(self):
        return {"screen": "ready", "remembered": self.remember, "warning": self.warning}

    def headers(self):
        if not self.account:
            raise StravaError("Connect your Strava account first.")
        if self.account["expires_at"] <= time.time()+60:
            fields = {k: self.account[k] for k in ("client_id", "client_secret", "refresh_token")}
            self.set_tokens(self.exchange(dict(fields, grant_type="refresh_token")))
        return {"Authorization": "Bearer " + self.account["access_token"]}

    def status(self, ride_id):
        entry = self.uploads[ride_id]
        if entry["screen"] == "done":
            return entry
        if entry["screen"] == "uncertain":
            return entry
        result = request("GET", UPLOADS + "/" + entry["id"], headers=self.headers())
        return self.result(ride_id, result)

    def result(self, ride_id, result):
        error = str(result.get("error") or "")
        duplicate = "duplicate" in error.lower()
        if error and not duplicate:
            del self.uploads[ride_id]
            raise StravaError("Strava could not process this ride. Your local file is still available.")
        activity_id = str(result.get("activity_id_str") or result.get("activity_id") or "")
        valid_id = re.fullmatch(r"[1-9][0-9]{0,19}", activity_id)
        if duplicate or valid_id:
            entry = {"screen": "done", "message": "Strava already has this ride." if duplicate
                     else "Strava processed your ride."}
            if valid_id:
                entry["activity_id"] = activity_id
            self.uploads[ride_id] = entry
        else:
            upload_id = str(result.get("id_str") or result.get("id") or "")
            if not upload_id.isdigit():
                return self.uploads[ride_id]
            self.uploads[ride_id] = {"screen": "pending", "id": upload_id}
        return self.uploads[ride_id]

    def upload(self, ride_id, include_hr):
        if ride_id in self.uploads:
            return self.uploads[ride_id]
        if not re.fullmatch(r"[0-9]+-[0-9a-f]{16}\.jsonl", ride_id):
            raise StravaError("Choose a completed trainer ride.")
        log = self.rides / ride_id
        if log.is_symlink() or not log.is_file():
            raise StravaError("The ride log is no longer available.")
        try:
            with log.open(encoding="utf-8") as source:
                payload = self.build_fit(source, include_hr)
        except Exception as exc:
            raise StravaError("Cannot create the FIT file. Check the ride log.") from exc
        body, encoding = multipart(payload, "vbr-" + log.stem.split("-")[-1])
        headers = self.headers()
        headers["Content-Type"] = encoding
        self.uploads[ride_id] = {"screen": "uncertain"}
        try:
            result = request("POST", UPLOADS, body, headers)
        except Offline:
            del self.uploads[ride_id]
            raise
        except HttpError as exc:
            if exc.status >= 500:
                return self.uploads[ride_id]
            del self.uploads[ride_id]
            raise
        except StravaError:
            return self.uploads[ride_id]
        return self.result(ride_id, result)

    def handle(self, command):
        action = command["cmd"]
        if action == "open":
            self.auth = None
            if not self.account:
                self.account = self.store.read()
                self.remember = bool(self.account)
            if not self.account:
                return {"screen": "setup"}
            return self.uploads.get(command.get("ride"), self.ready())
        if action == "begin":
            return self.begin(command["client_id"].strip())
        if action == "authorize":
            return self.complete(command["redirect"].strip(), command["secret"].strip(), command.get("remember") is True)
        if action == "forget":
            self.store.clear()
            self.account = self.auth = None
            self.remember = False
            self.warning = ""
            return {"screen": "setup", "message": "Saved access removed from this computer."}
        if action == "upload":
            return self.upload(command["ride"], command.get("include_hr") is True)
        if action == "status" and command["ride"] in self.uploads:
            return self.status(command["ride"])
        raise StravaError("Unknown request. Close this panel and try again.")


def serve(folder, build_fit):
    service = Strava(folder, build_fit)
    for line in sys.stdin.buffer:
        try:
            command = json.loads(line)
            if command.get("cmd") == "stop":
                return
            response = service.handle(command)
        except StravaError as exc:
            response = {"error": str(exc)}
            if command.get("cmd") in ("upload", "status"):
                if not service.account:
                    response["screen"] = "setup"
                elif command.get("ride") not in service.uploads:
                    response["screen"] = "ready"
        except Exception:
            response = {"error": "Could not complete the request. Your ride is stored locally."}
        print(json.dumps(response), flush=True)
        command = line = None
