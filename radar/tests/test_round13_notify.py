"""Round 13 (handover, Dec 2026): the operator chooses where the daily message goes (RADAR_NOTIFY). No network: SMTP and HTTP are faked."""
import glob
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import config as C, notify  # noqa: E402

SMTP_ENV = {"RADAR_SMTP_USER": "radar@example.org", "RADAR_SMTP_PASS": "app-password", "RADAR_MAIL_TO": "boss@example.org"}


class FakeSMTP:
    sent = []
    fail = False

    def __init__(self, host, port, timeout=0, context=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        assert context is not None and context.verify_mode != 0, "TLS certificate must be checked"

    def login(self, user, pw):
        if FakeSMTP.fail:
            raise OSError("auth failed")

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


class ChosenChannels(unittest.TestCase):
    def setUp(self):
        FakeSMTP.sent, FakeSMTP.fail = [], False
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "outbox"))
        self._data = C.DATA
        C.DATA = self.tmp
        self.addCleanup(lambda: setattr(C, "DATA", self._data))
        env = dict(SMTP_ENV)
        p = mock.patch.dict(os.environ, env, clear=False)
        p.start()
        self.addCleanup(p.stop)
        for k in ("RADAR_NOTIFY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RADAR_SMTP_HOST", "RADAR_SMTP_PORT"):
            os.environ.pop(k, None)
        # never read the developer's own ~/.radar.env during tests
        q = mock.patch.object(notify, "_secret", lambda n: os.environ.get(n, ""))
        q.start()
        self.addCleanup(q.stop)
        r = mock.patch.object(notify, "mac_notify", lambda t: None)
        r.start()
        self.addCleanup(r.stop)

    def test_unset_means_the_old_default_order(self):
        self.assertIsNone(notify.channels())

    def test_parsing_ignores_unknown_names(self):
        os.environ["RADAR_NOTIFY"] = "Email, telegram ,sms"
        self.assertEqual(notify.channels(), ["email", "telegram"])
        os.environ["RADAR_NOTIFY"] = "pigeon"
        self.assertIsNone(notify.channels())

    def test_email_only_sends_one_mail_and_nothing_else(self):
        os.environ["RADAR_NOTIFY"] = "email"
        with mock.patch.object(notify.smtplib, "SMTP", FakeSMTP), \
                mock.patch.object(notify, "send_whatsapp", side_effect=AssertionError("not chosen")), \
                mock.patch.object(notify, "send_telegram", side_effect=AssertionError("not chosen")):
            where = notify.deliver("TENDER RADAR 17 Dec\nA: one lead", log=lambda *a: None)
        self.assertEqual(where, "email")
        self.assertEqual(len(FakeSMTP.sent), 1)
        m = FakeSMTP.sent[0]
        self.assertEqual(m["To"], "boss@example.org")
        self.assertIn("TENDER RADAR 17 Dec", m["Subject"])
        self.assertIn("one lead", m.get_content())

    def test_gmail_defaults(self):
        os.environ["RADAR_NOTIFY"] = "email"
        seen = {}

        class Spy(FakeSMTP):
            def __init__(self, host, port, timeout=0, context=None):
                seen.update(host=host, port=port)
                super().__init__(host, port, timeout, context)
        with mock.patch.object(notify.smtplib, "SMTP", Spy):
            self.assertTrue(notify.send_email("hello"))
        self.assertEqual(seen, {"host": "smtp.gmail.com", "port": 587})

    def test_document_is_attached_to_the_mail(self):
        os.environ["RADAR_NOTIFY"] = "email"
        pdf = os.path.join(self.tmp, "report.pdf")
        open(pdf, "wb").write(b"%PDF-1.4 test")
        with mock.patch.object(notify.smtplib, "SMTP", FakeSMTP):
            self.assertTrue(notify.send_document(pdf, "CHES radar 17 Dec: one-page report"))
        atts = list(FakeSMTP.sent[0].iter_attachments())
        self.assertEqual([a.get_filename() for a in atts], ["report.pdf"])

    def test_no_working_channel_queues_to_outbox_and_next_run_resends(self):
        os.environ["RADAR_NOTIFY"] = "email"
        FakeSMTP.fail = True
        with mock.patch.object(notify.smtplib, "SMTP", FakeSMTP):
            where = notify.deliver("first message", kind="msg", log=lambda *a: None)
        self.assertEqual(where, "outbox")
        self.assertEqual(len(glob.glob(os.path.join(self.tmp, "outbox", "*.txt"))), 1)
        FakeSMTP.fail = False
        with mock.patch.object(notify.smtplib, "SMTP", FakeSMTP):
            notify.deliver("second message", kind="msg", log=lambda *a: None)
        self.assertEqual(glob.glob(os.path.join(self.tmp, "outbox", "*.txt")), [])
        self.assertEqual(len(FakeSMTP.sent), 2, "the queued message and the new one both went")

    def test_a_failed_channel_does_not_hide_a_working_one(self):
        os.environ["RADAR_NOTIFY"] = "telegram,email"
        logs = []
        with mock.patch.object(notify.smtplib, "SMTP", FakeSMTP), mock.patch.object(notify, "send_telegram", lambda t: False):
            where = notify.deliver("x", log=logs.append)
        self.assertEqual(where, "email")
        self.assertTrue(any("telegram" in l and "did not take it" in l for l in logs))

    def test_missing_smtp_settings_fail_quietly(self):
        for k in SMTP_ENV:
            os.environ.pop(k, None)
        self.assertFalse(notify.send_email("x"))

    def test_default_mode_is_unchanged(self):
        with mock.patch.object(notify, "wa_ok", lambda: True), mock.patch.object(notify, "send_whatsapp", lambda t: True), \
                mock.patch.object(notify.smtplib, "SMTP", side_effect=AssertionError("email not chosen")):
            self.assertEqual(notify.deliver("hello", log=lambda *a: None), "whatsapp")


if __name__ == "__main__":
    unittest.main()
