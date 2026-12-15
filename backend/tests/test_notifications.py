import unittest
from unittest.mock import Mock, patch

import httpx

from app.services import notifications


class SendEmailTests(unittest.TestCase):
    def setUp(self):
        self.settings_patches = [
            patch.object(notifications.settings, "EMAIL_PROVIDER", "mandrill"),
            patch.object(notifications.settings, "MANDRILL_API_KEY", "test-key"),
            patch.object(notifications.settings, "NOTIFY_FROM_EMAIL", "sender@example.com"),
            patch.object(notifications.settings, "NOTIFY_FROM_NAME", "IICT"),
        ]
        for settings_patch in self.settings_patches:
            settings_patch.start()
            self.addCleanup(settings_patch.stop)

    @patch.object(notifications.httpx, "post")
    def test_posts_mandrill_payload(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [{"email": "user@example.com", "status": "sent", "_id": "abc"}]
        post.return_value = response

        self.assertTrue(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["key"], "test-key")
        self.assertEqual(kwargs["json"]["message"]["to"], [{"email": "user@example.com", "type": "to"}])
        self.assertEqual(kwargs["json"]["message"]["text"], "Hello")

    @patch.object(notifications.httpx, "post")
    def test_returns_false_when_mandrill_rejects(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [
            {"email": "user@example.com", "status": "rejected", "reject_reason": "invalid-sender"}
        ]
        post.return_value = response

        self.assertFalse(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

    @patch.object(notifications.httpx, "post", side_effect=httpx.ConnectError("offline"))
    def test_returns_false_on_http_error(self, _post):
        self.assertFalse(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

    @patch.object(notifications, "_get_graph_token", return_value="graph-token")
    @patch.object(notifications.httpx, "post")
    def test_azure_provider_posts_graph_payload(self, post, _token):
        with (
            patch.object(notifications.settings, "EMAIL_PROVIDER", "azure"),
            patch.object(notifications.settings, "GRAPH_TENANT_ID", "tenant"),
            patch.object(notifications.settings, "GRAPH_CLIENT_ID", "client"),
            patch.object(notifications.settings, "GRAPH_CLIENT_SECRET", "secret"),
            patch.object(notifications.settings, "GRAPH_SENDER_EMAIL", "sender@example.com"),
        ):
            post.return_value.raise_for_status.return_value = None
            self.assertTrue(notifications.send_email(to="user@example.com", subject="Reset", body="Password"))

        args, kwargs = post.call_args
        self.assertIn("graph.microsoft.com", args[0])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer graph-token")
        self.assertEqual(
            kwargs["json"]["message"]["toRecipients"],
            [{"emailAddress": {"address": "user@example.com"}}],
        )

    @patch.object(notifications.boto3, "client")
    def test_ses_provider_sends_email(self, client_factory):
        ses = Mock()
        client_factory.return_value = ses
        with (
            patch.object(notifications.settings, "EMAIL_PROVIDER", "ses"),
            patch.object(notifications.settings, "AWS_ACCESS_KEY_ID", "AKIATEST"),
            patch.object(notifications.settings, "AWS_SECRET_ACCESS_KEY", "secret"),
            patch.object(notifications.settings, "AWS_SESSION_TOKEN", ""),
            patch.object(notifications.settings, "AWS_SES_REGION", "ap-south-1"),
            patch.object(notifications.settings, "AWS_SES_CONFIGURATION_SET", "iict-mail"),
            patch.object(notifications.settings, "NOTIFY_FROM_EMAIL", "sender@example.com"),
            patch.object(notifications.settings, "NOTIFY_FROM_NAME", "IICT"),
        ):
            self.assertTrue(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

        client_factory.assert_called_once_with(
            "ses",
            region_name="ap-south-1",
            aws_access_key_id="AKIATEST",
            aws_secret_access_key="secret",
        )
        kwargs = ses.send_raw_email.call_args.kwargs
        self.assertEqual(kwargs["Source"], "sender@example.com")
        self.assertEqual(kwargs["Destinations"], ["user@example.com"])
        self.assertEqual(kwargs["ConfigurationSetName"], "iict-mail")
        raw = kwargs["RawMessage"]["Data"].decode()
        self.assertIn("From: IICT <sender@example.com>", raw)
        self.assertIn("To: user@example.com", raw)
        self.assertIn("Subject: Welcome", raw)
        self.assertIn("Hello", raw)

    def test_ses_returns_false_when_unconfigured(self):
        with (
            patch.object(notifications.settings, "EMAIL_PROVIDER", "ses"),
            patch.object(notifications.settings, "AWS_ACCESS_KEY_ID", ""),
            patch.object(notifications.settings, "AWS_SECRET_ACCESS_KEY", ""),
        ):
            self.assertFalse(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

    @patch.object(notifications.boto3, "client")
    def test_ses_returns_false_on_client_error(self, client_factory):
        from botocore.exceptions import ClientError

        ses = Mock()
        ses.send_raw_email.side_effect = ClientError(
            {"Error": {"Code": "MessageRejected", "Message": "Email address is not verified."}},
            "SendRawEmail",
        )
        client_factory.return_value = ses
        with (
            patch.object(notifications.settings, "EMAIL_PROVIDER", "aws_ses"),
            patch.object(notifications.settings, "AWS_ACCESS_KEY_ID", "AKIATEST"),
            patch.object(notifications.settings, "AWS_SECRET_ACCESS_KEY", "secret"),
            patch.object(notifications.settings, "AWS_SESSION_TOKEN", ""),
            patch.object(notifications.settings, "AWS_SES_CONFIGURATION_SET", ""),
            patch.object(notifications.settings, "NOTIFY_FROM_EMAIL", "sender@example.com"),
            patch.object(notifications.settings, "NOTIFY_FROM_NAME", ""),
        ):
            self.assertFalse(notifications.send_email(to="user@example.com", subject="Welcome", body="Hello"))

    def test_unknown_provider_returns_false(self):
        with patch.object(notifications.settings, "EMAIL_PROVIDER", "smtp"):
            self.assertFalse(notifications.send_email(to="user@example.com", subject="Test", body="Hello"))


if __name__ == "__main__":
    unittest.main()
