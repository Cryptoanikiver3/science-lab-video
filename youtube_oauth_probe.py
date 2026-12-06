"""Local OAuth bootstrap and read-only YouTube connection probe."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from unittest.mock import patch
import unittest

CHANNEL = "UCinr8S7D1m0nYoUAnCxj13A"
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
BASE = "https://youtube.googleapis.com/youtube/v3/"
TOKEN_URL = "https://oauth2.googleapis.com/token"

def request_json(url, data=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urlencode(data).encode()
    try:
        with urlopen(Request(url, data=data, headers=headers), timeout=30) as r:
            return json.load(r)
    except HTTPError as e:
        # Never print request bodies, tokens, or raw response contents.
        raise RuntimeError("Google HTTP status " + str(e.code)) from None

def api(token, endpoint, **params):
    return request_json(BASE + endpoint + "?" + urlencode(params), token=token)

def check_channel(token):
    result = api(token, "channels", part="id", mine="true", maxResults=50)
    ids = [item.get("id") for item in result.get("items", [])]
    if ids != [CHANNEL] or result.get("nextPageToken"):
        raise RuntimeError("Unexpected channel; no further operations allowed")

def probe(secret):
    required = ("client_id", "client_secret", "refresh_token")
    if not isinstance(secret, dict) or not all(isinstance(secret.get(k), str) and secret[k] for k in required):
        raise RuntimeError("OAuth secret missing or invalid")
    response = request_json(TOKEN_URL, data={
        "client_id": secret["client_id"], "client_secret": secret["client_secret"],
        "refresh_token": secret["refresh_token"], "grant_type": "refresh_token"})
    token = response["access_token"]
    check_channel(token)
    threads = api(token, "commentThreads", part="id",
                  allThreadsRelatedToChannelId=CHANNEL, maxResults=100,
                  moderationStatus="published")
    return {"channel_verified": True, "oauth_refresh_verified": True,
            "comment_list_verified": True, "first_page_count": len(threads.get("items", [])),
            "more_pages": bool(threads.get("nextPageToken")),
            "upload_verified": False, "reply_write_verified": False}

def bootstrap(client_file, output_file):
    # Run only on the owner's own computer, outside the cloned repository.
    from google_auth_oauthlib.flow import InstalledAppFlow
    target = Path(output_file).expanduser().resolve()
    if target.exists():
        raise RuntimeError("Output already exists; refusing overwrite")
    if any((parent / ".git").exists() for parent in target.parents):
        raise RuntimeError("Choose an output outside a Git repository")
    flow = InstalledAppFlow.from_client_secrets_file(client_file, [SCOPE],
                                                       autogenerate_code_verifier=True)
    credentials = flow.run_local_server(host="127.0.0.1", port=0,
                                        access_type="offline", prompt="consent")
    check_channel(credentials.token)
    if not credentials.refresh_token:
        raise RuntimeError("No refresh token returned")
    payload = {"client_id": credentials.client_id, "client_secret": credentials.client_secret,
               "refresh_token": credentials.refresh_token}
    fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(payload, f)
    print("Channel verified. Secret file saved locally. Never commit or share it.")

class ProbeTests(unittest.TestCase):
    def test_success(self):
        with patch(__name__ + ".request_json", side_effect=[
            {"access_token": "fake"}, {"items": [{"id": CHANNEL}]},
            {"items": [{"id": "test"}], "nextPageToken": "next"}]) as req:
            result = probe({"client_id": "fake", "client_secret": "fake", "refresh_token": "fake"})
            self.assertEqual(req.call_count, 3)
            self.assertTrue(result["channel_verified"])
            self.assertTrue(result["more_pages"])
            self.assertFalse(result["reply_write_verified"])
            self.assertFalse(result["upload_verified"])
    def test_wrong_channel(self):
        with patch(__name__ + ".request_json", side_effect=[
            {"access_token": "fake"}, {"items": [{"id": "wrong"}]}]) as req:
            with self.assertRaises(RuntimeError):
                probe({"client_id": "fake", "client_secret": "fake", "refresh_token": "fake"})
            self.assertEqual(req.call_count, 2)
    def test_missing_secret(self):
        with patch(__name__ + ".request_json") as req:
            with self.assertRaises(RuntimeError):
                probe({})
            req.assert_not_called()
    def test_ambiguous_channel(self):
        with patch(__name__ + ".api", return_value={"items": [{"id": CHANNEL}, {"id": "other"}]}):
            with self.assertRaises(RuntimeError):
                check_channel("fake")

def main():
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="mode", required=True)
    b = subs.add_parser("bootstrap")
    b.add_argument("client_json")
    b.add_argument("output_json")
    subs.add_parser("probe")
    subs.add_parser("selftest")
    args = parser.parse_args()
    if args.mode == "selftest":
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProbeTests)
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
    elif args.mode == "bootstrap":
        bootstrap(args.client_json, args.output_json)
    else:
        raw = os.environ.get("YOUTUBE_OAUTH_JSON")
        if not raw:
            raise RuntimeError("YOUTUBE_OAUTH_JSON secret not configured")
        print(json.dumps(probe(json.loads(raw)), ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Only explicitly sanitized RuntimeError messages are printed.
        print(str(exc) if type(exc) is RuntimeError and str(exc) in [
            "Unexpected channel; no further operations allowed",
            "OAuth secret missing or invalid",
            "YOUTUBE_OAUTH_JSON secret not configured",
            "Output already exists; refusing overwrite",
            "Choose an output outside a Git repository",
            "No refresh token returned"] else
            "Operation failed; inspect local configuration or Google API status.")
        if type(exc) is RuntimeError and str(exc).startswith("Google HTTP status "):
            print(str(exc))
        raise SystemExit(1)
