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
        self.assertEqual(chat.uploads, [("report.pdf", "Humantic scores 64 overall.", "1.0"),
                                        ("report.pdf", "Humantic scores 64 overall.", None)])
        self.assertIn("coffee", chat.said[0][0])
        self.assertEqual({thread for _, thread in chat.said}, {"1.0"})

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
        self.assertEqual(self.ran, [])
        self.type("yes")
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
        self.assertEqual(self.chat.uploads, [("report.pdf", "scores", "9.1"), ("report.pdf", "scores", None)])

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


class BackgroundTest(unittest.TestCase):
    def test_the_wait_message_comes_first_and_the_ping_when_it_is_ready(self):
        chat, later = FakeSlack(), []
        slack.handle(chat, {"ts": "1.0", "user": "U1", "text": "health check humantic.ai vs gong.io"},
                     lambda *_: ("report.pdf", "scores"), DEMO, slack.Memory(), later.append)
        self.assertIn("I'll ping you", chat.said[0][0])
        self.assertEqual(chat.uploads, [])
        later[0]()
        self.assertEqual(len(chat.uploads), 2)
        self.assertIn("<@U1>", chat.said[-1][0])
        self.assertIn('"watch it"', chat.said[-1][0])


class NamedCompaniesTest(unittest.TestCase):
    ASK = "I want to rerun the test on Adaption with micro1, turing, mercor."
    SITES = {"micro1": [("micro1.ai", "Data lab | micro1"), ("micro1.com", "Micro One <!channel> Center")],
             "turing": [("turing.com", ""), ("turing.ai", "Turing AI")],
             "mercor": [("mercor.com", "Mercor")]}

    def setUp(self):
        self.chat, self.ran = FakeSlack(), []
        self.memory = slack.Memory(known={"adaption": DEMO, "gong": "gong.io"})
        self.memory.lookup = lambda name: self.SITES.get(name, [])

    def type(self, text):
        def check(site, rivals, fresh=False):
            self.ran.append((site, rivals, fresh))
            return "report.pdf", "scores"

        slack.handle(self.chat, {"ts": "1.0", "user": "U1", "text": text}, check, DEMO, self.memory)
        return self.chat.said[-1][0]

    def test_the_websites_are_confirmed_then_run_fresh(self):
        asked = self.type(self.ASK)
        self.assertEqual((self.ran, self.chat.uploads), ([], []))
        for part in ("micro1.ai", "turing.com", "mercor.com", "turing.ai", '"yes"'):
            self.assertIn(part, asked)
        self.assertNotIn("<!channel>", asked)  # a page title cannot ping the channel
        self.type("yes")
        self.assertEqual(self.ran, [(DEMO, ["micro1.ai", "turing.com", "mercor.com"], True)])

    def test_a_site_that_cannot_be_read_is_said_before_the_run(self):
        self.memory.blocked = lambda site: "its bot protection turns automated checks away" if site == "turing.com" else None
        asked = self.type(self.ASK)
        self.assertIn("turing.com can't be compared: its bot protection", asked)
        self.assertIn("another website", asked)

    def test_the_same_warning_for_a_typed_website(self):
        self.memory.blocked = lambda site: "it did not answer" if site == "gone.com" else None
        self.type("health check adaption vs gone.com")
        self.assertIn("gone.com can't be compared: it did not answer", self.chat.said[0][0])

    def test_why_a_page_cannot_be_read(self):
        from engine.cli import why_unreadable
        wall = b'<html><body><iframe src="/_Incapsula_Resource?x"></iframe></body></html>'
        self.assertIn("bot protection", why_unreadable(200, wall))
        self.assertIn("JavaScript", why_unreadable(200, b"<html><body><div id=app></div></body></html>"))
        self.assertIn("did not answer", why_unreadable(0, b""))
        self.assertIsNone(why_unreadable(200, b"<html><body><p>" + b"word " * 40 + b"</p></body></html>"))

    def test_one_wrong_website_can_be_corrected(self):
        self.type(self.ASK)
        self.type("turing.ai")
        self.assertEqual(self.ran, [(DEMO, ["micro1.ai", "turing.ai", "mercor.com"], True)])

    def test_no_means_ask_again_not_run(self):
        self.type(self.ASK)
        self.assertIn("websites", self.type("no"))
        self.assertEqual(self.ran, [])

    def test_a_name_with_no_website_is_said_out_loud_not_dropped(self):
        asked = self.type("rerun Adaption vs mercor and zzqx")
        self.assertIn("couldn't find a website for zzqx", asked)
        self.type("zzqx.io")
        self.assertEqual(self.ran, [(DEMO, ["mercor.com", "zzqx.io"], True)])

    def test_a_rerun_of_the_demo_site_is_never_the_saved_report(self):
        self.assertIn("compare adaptionlabs.ai", self.type("rerun the test on Adaption"))
        self.type("none")
        self.assertEqual(self.ran, [(DEMO, [], True)])

    def test_the_likelier_website_is_offered_first(self):
        from engine.fetch import Response
        pages = {"https://micro1.com/": ("https://micro1.com/", "Computer Center"),
                 "https://micro1.ai/": ("https://www.micro1.ai/", "Data lab | micro1"),
                 "https://micro1.io/": ("https://www.micro1.ai/", "Data lab | micro1"),
                 "https://turing.com/": ("https://turing.com:443/", ""),
                 "https://turing.ai/": ("https://turing.ai/", "Turing AI"),
                 "https://turing.io/": ("https://turing.io/", "turing.io is for sale")}

        def get(url):
            final, title = pages.get(url, (url, None))
            return Response(0 if title is None else 200, final, {}, f"<title>{title}</title>".encode())

        self.assertEqual([d for d, _ in slack.find_sites("micro1", get)], ["micro1.ai", "micro1.com"])
        self.assertEqual([d for d, _ in slack.find_sites("turing", get)], ["turing.com", "turing.ai"])


class CaveatTest(unittest.TestCase):
    def test_a_home_page_only_comparison_is_said_so(self):
        data = {"seo": {"score": 82}, "aeo": {"score": 20}, "benchmark": {"page_types": ["home"], "failed": {}}}
        said = slack._caveat(data)
        for part in ("Only home pages", "SEO 82", "AEO 20"):
            self.assertIn(part, said)
        data["benchmark"] = {"page_types": ["home", "product"], "failed": {"turing.com": "no readable text"}}
        self.assertEqual(slack._caveat(data), " I couldn't read turing.com, so it is left out.")


class FreshnessTest(unittest.TestCase):
    def setUp(self):
        import datetime
        self.today = datetime.date(2026, 12, 12)
        self.chat, self.ran = FakeSlack(), []
        self.memory = slack.Memory(known={"humantic": "humantic.ai", "adaption": DEMO},
                                   last={"humantic.ai": ["gong.io"]})
        self.memory.ran = {"humantic.ai": {"date": "2026-12-11", "rivals": ["gong.io"], "pdf": "old.pdf",
                                           "comment": "Humantic scored 64."}}

    def type(self, text):
        def check(site, rivals, fresh=False):
            self.ran.append((site, rivals))
            return "new.pdf", "scores"

        slack.handle(self.chat, {"ts": "1.0", "user": "U1", "text": text}, check, DEMO, self.memory, today=self.today)
        return self.chat.said[-1][0]

    def test_a_recent_run_is_offered_before_running_again(self):
        asked = self.type("health check humantic.ai")
        for part in ("yesterday", "gong.io", '"rerun"', '"send it"'):
            self.assertIn(part, asked)
        self.assertEqual(self.ran, [])
        self.type("rerun")
        self.assertEqual(self.ran, [("humantic.ai", ["gong.io"])])

    def test_the_last_report_can_be_sent_again_without_a_run(self):
        self.type("check Humantic")
        self.type("send it")
        self.assertEqual((self.ran, self.chat.uploads[0]), ([], ("old.pdf", "Humantic scored 64.", "1.0")))

    def test_other_websites_in_the_answer_start_a_new_comparison(self):
        self.type("check Humantic")
        self.type("regie.ai")
        self.assertEqual(self.ran, [("humantic.ai", ["regie.ai"])])

    def test_asking_to_rerun_is_not_questioned(self):
        self.type("rerun humantic.ai vs gong.io")
        self.assertEqual(self.ran, [("humantic.ai", ["gong.io"])])

    def test_different_rivals_run_without_the_question(self):
        self.type("health check humantic.ai vs regie.ai")
        self.assertEqual(self.ran, [("humantic.ai", ["regie.ai"])])

    def test_the_demo_report_says_how_old_it_is(self):
        self.memory.ran[DEMO] = {"date": "2026-12-10", "rivals": [], "pdf": "full.pdf", "comment": "full"}
        self.assertIn("on 10 December", self.type("health check on my vitals"))
        self.type("send it")
        self.assertEqual(self.chat.uploads[0][0], "full.pdf")

    def test_what_was_typed_and_delivered_is_logged(self):
        logged = []
        self.memory.log = lambda *row: logged.append(row)
        self.type("health check humantic.ai vs regie.ai")
        self.assertEqual([row[0] for row in logged], ["asked", "delivered"])
        self.assertIn("humantic.ai vs regie.ai", logged[0][2])


class RestartTest(unittest.TestCase):
    def test_a_check_cut_off_by_a_restart_is_run_again(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            memory = slack.Memory(file=Path(folder) / "watch.json")
            slack.handle(FakeSlack(), {"ts": "1.0", "user": "U1", "text": "health check nsoffice.ai vs glean.com"},
                         self.fail, DEMO, memory, lambda job: None)  # the listener stops before it runs
            chat, ran = FakeSlack(), []
            again = slack.Memory.from_runs(Path(folder))
            slack.resume(chat, lambda *a: ran.append(a) or ("report.pdf", "scores"), again)
            self.assertEqual(ran, [("nsoffice.ai", ["glean.com"])])
            self.assertIn("restarted", chat.said[0][0])
            self.assertEqual(chat.uploads[0], ("report.pdf", "scores", "1.0"))
            self.assertIn("<@U1>", chat.said[-1][0])
            self.assertEqual(slack.Memory.from_runs(Path(folder)).jobs, [])  # not run a third time


class WatchTest(unittest.TestCase):
    def setUp(self):
        import datetime
        self.today = datetime.date(2026, 12, 12)
        self.chat, self.ran = FakeSlack(), []
        self.memory = slack.Memory(known=KNOWN, last={"humantic.ai": ["gong.io"]})

    def check(self, site, rivals, fresh=False):
        self.ran.append((site, rivals, fresh))
        return "report.pdf", "scores"

    def type(self, text):
        slack.handle(self.chat, {"ts": "1.0", "user": "U1", "text": text}, self.check, DEMO, self.memory,
                     today=self.today)
        return self.chat.said[-1][0]

    def test_watching_a_site_reruns_it_every_15_days(self):
        said = self.type("watch humantic.ai")
        self.assertIn("every 15 days", said)
        self.assertIn("2026-12-27", said)
        slack.run_due(self.chat, self.check, self.memory, self.today)
        self.assertEqual(self.ran, [])
        import datetime
        later = datetime.date(2026, 12, 28)
        slack.run_due(self.chat, self.check, self.memory, later)
        slack.run_due(self.chat, self.check, self.memory, later)  # once, not every few seconds
        self.assertEqual(self.ran, [("humantic.ai", ["gong.io"], True)])
        self.assertEqual(self.memory.watches["humantic.ai"]["next"], "2027-01-12")

    def test_the_interval_and_rivals_can_be_said(self):
        self.type("keep an eye on Humantic vs regie.ai every 2 weeks")
        self.assertEqual(self.memory.watches["humantic.ai"],
                         {"rivals": ["regie.ai"], "days": 14, "next": "2026-12-26"})

    def test_watch_it_means_the_site_just_checked(self):
        self.type("health check humantic.ai vs gong.io")
        self.type("watch it")
        self.assertIn("humantic.ai", self.memory.watches)

    def test_the_list_can_be_read_and_a_watch_stopped(self):
        self.type("monitor humantic every month")
        self.assertIn("humantic.ai every 30 days", self.type("what are you watching?"))
        self.assertIn("stopped watching", self.type("stop watching humantic"))
        self.assertIn("not watching", self.type("what are you watching"))

    def test_a_failed_scheduled_run_tries_again_the_next_day(self):
        import datetime
        self.type("watch humantic.ai")
        later = datetime.date(2026, 12, 27)

        def broken(*_, **__):
            raise RuntimeError("could not reach the site")

        slack.run_due(self.chat, broken, self.memory, later)
        self.assertEqual(self.memory.watches["humantic.ai"]["next"], "2026-12-28")

    def test_watches_survive_a_restart(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            self.memory.file = Path(folder) / "watch.json"
            self.type("watch humantic.ai")
            again = slack.Memory.from_runs(Path(folder))
        self.assertEqual(again.watches["humantic.ai"]["next"], "2026-12-27")

    def test_unrelated_watching_is_refused(self):
        self.assertIn("Sorry", self.type("did you watch the match"))
        self.assertIn("Sorry", self.type("monitor competitor pricing"))
        self.assertEqual(self.memory.watches, {})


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

    def test_a_thread_reply_is_also_shown_in_the_channel(self):
        sent = []
        chat = slack.Slack("tok", "C1", lambda url, data, headers: sent.append(json.loads(data)) or {"ok": True})
        chat.say("hi", "1.0")
        chat.say("hello")
        self.assertEqual((sent[0]["thread_ts"], sent[0]["reply_broadcast"]), ("1.0", True))
        self.assertNotIn("reply_broadcast", sent[1])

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
