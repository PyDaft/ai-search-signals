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

    def say(self, text, thread=None):
        self.said.append((text, thread))
        return f"9.{len(self.said)}"

    def upload(self, path, comment, thread):
        self.uploads.append((path, comment, thread))


class HandleTest(unittest.TestCase):
    def message(self, text, **extra):
        """A channel message; pass thread_ts for a reply inside a thread."""
        return {"ts": "1.0", "text": text, **extra}

    def test_a_request_gets_an_acknowledgement_then_the_pdf(self):
        chat, asked = FakeSlack(), []

        def check(site, rivals):
            asked.append((site, rivals))
            return "report.pdf", "Humantic scores 64 overall."

        slack.handle(chat, self.message("health check humantic.ai vs gong.io"), check, DEMO)
        self.assertEqual(asked, [("humantic.ai", ["gong.io"])])
        self.assertIn("humantic.ai", chat.said[0][0])
        self.assertEqual(chat.uploads, [("report.pdf", "Humantic scores 64 overall.", None)])

    def test_the_bots_own_messages_do_not_start_a_run(self):
        chat = FakeSlack()
        slack.handle(chat, self.message("health check humantic.ai", bot_id="B1"), self.fail, DEMO)
        self.assertEqual((chat.said, chat.uploads), ([], []))

    def test_a_failed_run_is_reported_in_the_thread(self):
        chat = FakeSlack()

        def check(site, rivals):
            raise RuntimeError("could not reach the site")

        slack.handle(chat, self.message("health check humantic.ai vs gong.io"), check, DEMO)
        self.assertIn("could not reach the site", chat.said[-1][0])


KNOWN = {"humantic": "humantic.ai", "humanticai": "humantic.ai", "gong": "gong.io", "gongio": "gong.io",
         "regie": "regie.ai", "regieai": "regie.ai", "adaption": DEMO}


class ConversationTest(unittest.TestCase):
    def setUp(self):
        self.chat, self.ran = FakeSlack(), []
        self.memory = slack.Memory(known=KNOWN, last={"humantic.ai": ["regie.ai", "gong.io"]})

    def type(self, text, user="U1", **extra):
        def check(site, rivals):
            self.ran.append((site, rivals))
            return "report.pdf", "scores"

        slack.handle(self.chat, {"ts": "1.0", "user": user, "text": text, **extra}, check, DEMO, self.memory)
        return self.chat.said[-1][0] if self.chat.said else ""

    def test_a_company_name_is_enough_and_the_bot_asks_who_to_compare_with(self):
        asked = self.type("I want to rerun the test for Humantic AI")
        self.assertIn("compare humantic.ai", asked)
        self.assertIn("regie.ai, gong.io", asked)  # offers last time's sites
        self.assertEqual(self.ran, [])
        self.type("same")
        self.assertEqual(self.ran, [("humantic.ai", ["regie.ai", "gong.io"])])

    def test_the_answer_can_be_names_websites_or_none(self):
        self.type("run an audit on Humantic")
        self.type("Gong and apollo.io")
        self.type("check humantic.ai")
        self.type("none")
        self.assertEqual(self.ran, [("humantic.ai", ["gong.io", "apollo.io"]), ("humantic.ai", [])])

    def test_an_unknown_company_is_asked_for_its_website_not_guessed(self):
        self.assertIn("Acme Corp's website", self.type("can you analyse the SEO of Acme Corp"))
        self.assertIn("website", self.type("Acme Corporation"))
        self.assertIn("compare acme.com", self.type("acme.com"))
        self.type("no")
        self.assertEqual(self.ran, [("acme.com", [])])

    def test_a_request_without_a_company_asks_which(self):
        self.assertIn("Which website", self.type("can you run the test again?"))
        self.type("humantic")
        self.type("same as last time")
        self.assertEqual(self.ran, [("humantic.ai", ["regie.ai", "gong.io"])])

    def test_an_unclear_answer_is_asked_again_and_cancel_drops_it(self):
        self.type("check Humantic")
        self.assertIn("websites", self.type("the big ones"))
        self.assertIn("cancelled", self.type("never mind"))
        self.type("same")
        self.assertEqual(self.ran, [])

    def test_only_the_person_asked_can_answer(self):
        self.type("check Humantic")
        self.type("none", user="U2")
        self.assertEqual(self.ran, [])

    def test_a_thread_reply_is_answered_in_the_thread(self):
        self.type("check Humantic")
        self.type("none", thread_ts="9.1")
        self.assertEqual(self.chat.uploads, [("report.pdf", "scores", "9.1")])

    def test_anything_else_gets_an_apology_and_what_the_bot_can_do(self):
        for other in ("can you do a competitor analysis", "do a competitor analysis report on Gong",
                      "let me check with the team", "lunch at 1?"):
            answer = self.type(other)
            self.assertIn("Sorry, I can't do that", answer, other)
            self.assertIn("health check", answer)
        self.assertEqual(self.ran, [])

    def test_greetings_and_thanks_get_a_friendly_answer(self):
        self.assertIn("health check", self.type("hi"))
        self.assertNotIn("Sorry", self.chat.said[-1][0])
        self.assertIn("welcome", self.type("thanks!"))

    def test_another_request_while_a_question_is_open_keeps_the_question(self):
        self.type("check Humantic")
        self.assertIn("Sorry, I can't do that", self.type("can you do a competitor analysis"))
        self.type("none")
        self.assertEqual(self.ran, [("humantic.ai", [])])

    def test_known_sites_come_from_earlier_runs(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            for date, rival in (("2026-12-10", "old.com"), ("2026-12-11", "gong.io")):
                run = Path(folder) / "humantic.ai" / date
                run.mkdir(parents=True)
                (run / "aggregates.json").write_text(json.dumps({
                    "domain": "humantic.ai", "names": {"humantic.ai": "Humantic", "gong.io": "Gong"},
                    "benchmark": {"table": [{"rivals": {rival: 1}}]}}), encoding="utf-8")
            memory = slack.Memory.from_runs(Path(folder))
        self.assertEqual(memory.last, {"humantic.ai": ["gong.io"]})
        self.assertEqual((memory.known["humanticai"], memory.known["gong"]), ("humantic.ai", "gong.io"))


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
