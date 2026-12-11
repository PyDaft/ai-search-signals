"""Ask for a health check in Slack; get the PDF back in the same thread."""
import json
import unittest

from engine import actions, cli, slack

DEMO = "adaptionlabs.ai"


class ParseTest(unittest.TestCase):
    def test_the_first_domain_is_the_site_and_the_rest_are_rivals(self):
        # Slack wraps anything that looks like a link
        text = "<@U1> health check <http://humantic.ai|humantic.ai> vs regie.ai, <http://gong.io|gong.io>"
        self.assertEqual(slack.parse(text, DEMO), ("humantic.ai", ["regie.ai", "gong.io"]))

    def test_asking_about_my_vitals_means_the_demo_site(self):
        text = "conduct a health check on my AEO, GEO, SEO vitals?"
        self.assertEqual(slack.parse(text, DEMO), (DEMO, []))

    def test_other_chatter_is_ignored(self):
        self.assertIsNone(slack.parse("lunch at 1?", DEMO))

    def test_an_ip_address_is_not_a_website_to_check(self):
        with self.assertRaises(ValueError):
            actions.config_for("192.168.0.1", "", {"domain": DEMO})


class FakeSlack:
    def __init__(self):
        self.said, self.uploads = [], []

    def say(self, text, thread):
        self.said.append((text, thread))

    def upload(self, path, comment, thread):
        self.uploads.append((path, comment, thread))


class HandleTest(unittest.TestCase):
    def message(self, text, **extra):
        return {"ts": "1.0", "text": text, **extra}

    def test_a_request_gets_an_acknowledgement_then_the_pdf(self):
        chat, asked = FakeSlack(), []

        def check(site, rivals):
            asked.append((site, rivals))
            return "report.pdf", "Humantic scores 64 overall."

        slack.handle(chat, self.message("health check humantic.ai vs gong.io"), check, DEMO)
        self.assertEqual(asked, [("humantic.ai", ["gong.io"])])
        self.assertIn("humantic.ai", chat.said[0][0])
        self.assertEqual(chat.uploads, [("report.pdf", "Humantic scores 64 overall.", "1.0")])

    def test_the_bots_own_messages_do_not_start_a_run(self):
        chat = FakeSlack()
        slack.handle(chat, self.message("health check humantic.ai", bot_id="B1"), self.fail, DEMO)
        self.assertEqual((chat.said, chat.uploads), ([], []))

    def test_a_failed_run_is_reported_in_the_thread(self):
        chat = FakeSlack()

        def check(site, rivals):
            raise RuntimeError("could not reach the site")

        slack.handle(chat, self.message("health check humantic.ai"), check, DEMO)
        self.assertIn("could not reach the site", chat.said[-1][0])


class UploadTest(unittest.TestCase):
    def test_the_file_goes_up_in_three_steps_into_the_thread(self):
        calls = []

        def send(url, data, headers):
            calls.append((url, data, headers))
            if "getUploadURLExternal" in url:
                return {"ok": True, "upload_url": "https://files.test/up", "file_id": "F1"}
            return {"ok": True}

        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            pdf = Path(folder) / "Acme_report.pdf"
            pdf.write_bytes(b"%PDF-1.4")
            slack.Slack("tok", "C1", send).upload(pdf, "scores", "1.0")
        self.assertEqual(calls[1][:2], ("https://files.test/up", b"%PDF-1.4"))
        done = json.loads(calls[2][1])
        self.assertEqual((done["channel_id"], done["thread_ts"], done["files"]),
                         ("C1", "1.0", [{"id": "F1", "title": "Acme_report.pdf"}]))
        self.assertNotIn("Authorization", calls[1][2])  # the token is not sent to the upload address

    def test_a_refusal_names_the_reason_and_not_the_token(self):
        chat = slack.Slack("secret-token", "C1", lambda *_: {"ok": False, "error": "not_in_channel"})
        with self.assertRaises(RuntimeError) as caught:
            chat.say("hi", "1.0")
        self.assertIn("not_in_channel", str(caught.exception))
        self.assertNotIn("secret-token", str(caught.exception))


class ReportsFolderTest(unittest.TestCase):
    def test_every_pdf_is_also_put_in_one_easy_folder(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            run_dir = Path(folder) / "runs" / "a.test" / "2026-12-11"
            run_dir.mkdir(parents=True)
            data = {"domain": "a.test", "date": "2026-12-11"}
            self.assertIsNone(cli.keep_report(run_dir, data, Path(folder) / "reports"))
            (run_dir / "A_AEO_GEO_SEO_report_2026-12-11.pdf").write_bytes(b"%PDF")
            kept = cli.keep_report(run_dir, data, Path(folder) / "reports")
            self.assertEqual((kept.parent.name, kept.name, kept.read_bytes()),
                             ("reports", "A_AEO_GEO_SEO_report_2026-12-11.pdf", b"%PDF"))


if __name__ == "__main__":
    unittest.main()
