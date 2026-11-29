"""Tests for the application entry-point helpers."""

import io
import json
import os
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

import prawcore
from requests import Response

import reddit_stash
from tests.helpers import SettingsFileTestCase
from utils.file_operations import SaveContext, save_user_activity


class TestRedditClientCreation(unittest.TestCase):
    """Reddit client setup has one shared credential path."""

    @patch("reddit_stash.praw.Reddit")
    @patch("reddit_stash.load_reddit_credentials")
    def test_create_reddit_client_uses_loaded_credentials(self, load_credentials, reddit_class):
        load_credentials.return_value = {
            "client_id": "client-id", "client_secret": "client-secret", "username": "user", "password": "password",
        }

        client = reddit_stash.create_reddit_client()

        self.assertIs(client, reddit_class.return_value)
        reddit_class.assert_called_once_with(
            client_id="client-id",
            client_secret="client-secret",
            username="user",
            password="password",
            user_agent="Reddit Saved Saver by /u/user",
        )


class TestStartupValidation(unittest.TestCase):
    @patch("reddit_stash.get_storage_summary", return_value="Cloud storage: S3 (s3://b)")
    @patch("reddit_stash.get_feature_summary", return_value="Media downloads: DISABLED")
    @patch("reddit_stash.validate_configuration", return_value={"warnings": []})
    def test_valid_config_reports_media_and_storage(self, _validate, _feature, _storage):
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            reddit_stash.validate_config_or_exit()

        self.assertIn("Media downloads: DISABLED", out.getvalue())
        self.assertIn("Cloud storage: S3 (s3://b)", out.getvalue())


class TestRefreshTokenAuthentication(SettingsFileTestCase):
    ENV = {
        "REDDIT_CLIENT_ID": "example-id",
        "REDDIT_CLIENT_SECRET": "example-secret",
        "REDDIT_REFRESH_TOKEN": "example-token",
        "praw_check_for_updates": "false",
    }

    def test_token_without_username_or_password_creates_authorized_client(self):
        with patch.dict(os.environ, self.ENV, clear=True):
            try:
                client = reddit_stash.connect_reddit(process_api=True, process_gdpr=False)
            except reddit_stash.MissingCredentialsError:
                self.fail("Client ID, client secret and refresh token should be enough to start")
        self.assertFalse(client.read_only)
        self.assertEqual(client.config.refresh_token, "example-token")

    def test_all_listings_exchange_the_refresh_token_even_with_password_settings(self):
        self.write_settings("[Configuration]\nusername = saved-user\npassword = saved-password\n")
        environment = {**self.ENV, "praw_username": "praw-user", "praw_password": "praw-password"}
        listings = []

        def request(_requestor, method, url, **kwargs):
            path = urlsplit(url).path
            if path == "/api/v1/access_token":
                self.assertEqual(method.lower(), "post")
                self.assertEqual(dict(kwargs["data"]), {
                    "grant_type": "refresh_token",
                    "refresh_token": "example-token",
                })
                payload = {"access_token": "temporary-token", "expires_in": 3600, "scope": "identity history read"}
            else:
                self.assertEqual(kwargs["headers"]["Authorization"].lower(), "bearer temporary-token")
                if path == "/api/v1/me":
                    payload = {"name": "example_user"}
                else:
                    listings.append(path)
                    payload = {"kind": "Listing", "data": {"children": [], "after": None}}
            response = Response()
            response.status_code = 200
            response.url = url
            response._content = json.dumps(payload).encode()
            return response

        with patch.dict(os.environ, environment, clear=True), patch.object(prawcore.Requestor, "request", request):
            client = reddit_stash.create_reddit_client()
            save_user_activity(client, SaveContext(self.root, set(), {}, set()))

        self.assertCountEqual(listings, [
            "/user/example_user/submitted", "/user/example_user/comments",
            "/user/example_user/saved", "/user/example_user/upvoted",
        ])


if __name__ == "__main__":
    unittest.main()
