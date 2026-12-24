"""Tests for outbound voice call IVR fallback (Twilio TwiML + simulated DTMF)."""

import datetime
import json
import os
import tempfile
import threading
import unittest
import urllib.error as err
import urllib.parse as url
import urllib.request as u
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

os.environ.setdefault("DB", tempfile.NamedTemporaryFile(suffix=".db", delete=False).name)

import server as s
import voice


class VoiceUnit(unittest.TestCase):
    @patch("agent.today", return_value=datetime.date(2026, 12, 26))
    def test_sunday_skipped_for_next_delivery_date(self, _):
        # 2026-12-26 is Saturday -> next day Sunday must be skipped to Monday 2026-12-28
        self.assertEqual(voice.next_delivery_date(), datetime.date(2026, 12, 28))

    def test_twiml_valid_xml_and_escapes_brand(self):
        for lang in ("en", "hinglish", "hi", "ta"):
            c = s.demo_case("missed")
            c["brand"] = 'A&B <"Goods">'
            c["lang"] = lang
            xml_text = voice.twiml(c, "/api/voice/gather/" + c["chat_token"] + "?a=1&b=2")
            root = ET.fromstring(xml_text)
            self.assertEqual(root.tag, "Response")
            gather = root.find("Gather")
            self.assertIsNotNone(gather)
            self.assertEqual(gather.attrib["numDigits"], "1")
            say = gather.find("Say")
            self.assertEqual(say.attrib["language"], voice.LOCALES[lang])
            self.assertIn('A&B <"Goods">', say.text)

    def test_policy_blocks_prepaid_option_in_voice_menu_and_dtmf(self):
        c = s.demo_case("policy")  # Demo Essentials disallows prepaid
        digits = [opt["digit"] for opt in voice.menu_options(c)]
        self.assertNotIn("3", digits)
        self.assertIn("1", digits)
        self.assertIn("9", digits)
        turns, label, spoken = voice.digit_to_turns(c, "3")
        self.assertIsNone(turns)
        self.assertIn("restricted", label.lower())
        self.assertTrue(spoken)

    def test_twilio_outbound_call_uses_basic_auth_and_e164(self):
        c = s.demo_case("missed")
        opener = MagicMock()
        opener.return_value.__enter__.return_value.read.return_value = json.dumps(
            {"sid": "CA1234567890"}
        ).encode()
        env = {
            "TWILIO_ACCOUNT_SID": "ACtest123",
            "TWILIO_AUTH_TOKEN": "tok_secret",
            "TWILIO_FROM_NUMBER": "+15005550006",
            "PUBLIC_URL": "https://relay.example.test",
        }
        with patch.dict(os.environ, env, clear=False):
            out = voice.place_call(c, phone="9876543210", opener=opener)
        self.assertEqual(out["mode"], "twilio")
        self.assertEqual(out["sid"], "CA1234567890")
        req = opener.call_args.args[0]
        self.assertIn("api.twilio.com/2010-04-01/Accounts/ACtest123/Calls.json", req.full_url)
        self.assertTrue(req.get_header("Authorization").startswith("Basic "))
        body = url.parse_qs(req.data.decode())
        self.assertEqual(body["To"], ["+919876543210"])
        self.assertEqual(
            body["Url"],
            ["https://relay.example.test/api/voice/twiml/" + c["chat_token"]],
        )


class VoiceEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.root = f"http://127.0.0.1:{cls.http.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def post_json(self, path, data):
        with u.urlopen(
            u.Request(
                self.root + path,
                json.dumps(data).encode(),
                {"Content-Type": "application/json"},
            )
        ) as r:
            return json.load(r)

    def test_place_call_and_dtmf_reattempt_in_hindi_and_tamil(self):
        for scenario, digit, expect_state, expect_lang in [
            ("missed", "1", "resolved", "en"),
            ("address", "2", "resolved", "hi"),
            ("payment", "3", "payment_pending", "ta"),
        ]:
            c = s.demo_case(scenario)
            call = self.post_json(f"/api/conversations/{c['id']}/voice", {})
            self.assertEqual(call["mode"], "simulated")
            self.assertIn("<Response>", call["twiml"])

            # Verify TwiML endpoint serves valid XML
            with u.urlopen(self.root + call["twiml_url"]) as res:
                self.assertIn("application/xml", res.headers["Content-Type"])
                ET.fromstring(res.read())

            # Simulate DTMF selection via JSON
            out = self.post_json(call["gather_url"], {"digit": digit})
            self.assertTrue(out["ok"])
            self.assertEqual(out["state"], expect_state)
            saved = s.read("id=?", (c["id"],))[0]
            self.assertEqual(saved["lang"], expect_lang)
            self.assertTrue(saved.get("voice_called"))
            self.assertTrue(
                any(
                    e[1] == "system" and e[2].startswith("Acknowledged ")
                    for e in saved["events"]
                )
            )

    def test_twilio_form_gather_opt_out_and_subsequent_voice_blocked(self):
        c = s.demo_case("later")
        # Simulate Twilio form-encoded Digits=9 (STOP)
        req = u.Request(
            self.root + "/api/voice/gather/" + c["chat_token"],
            url.urlencode({"Digits": "9"}).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        with u.urlopen(req) as res:
            self.assertIn("application/xml", res.headers["Content-Type"])
            root = ET.fromstring(res.read())
            self.assertIsNotNone(root.find("Hangup"))
        saved = s.read("id=?", (c["id"],))[0]
        self.assertEqual(saved["state"], "blocked")
        self.assertEqual(saved["action"], "opt_out")

        # Subsequent voice call attempt on opted-out shipment must be refused (409)
        with self.assertRaises(err.HTTPError) as ex:
            self.post_json(f"/api/conversations/{c['id']}/voice", {})
        ex.exception.close()
        self.assertEqual(ex.exception.code, 409)

        # TwiML endpoint also refuses opted-out shipment (404)
        with self.assertRaises(err.HTTPError) as ex:
            u.urlopen(self.root + "/api/voice/twiml/" + c["chat_token"])
        ex.exception.close()
        self.assertEqual(ex.exception.code, 404)

    def test_voice_rescue_from_no_reply_ops_state(self):
        c = s.demo_case("missed")
        s.tick(c, 1800)
        s.tick(c, 3600)
        self.assertEqual(c["state"], "ops")
        self.assertEqual(c["action"], "no_reply")
        s.save(c)
        call = self.post_json(f"/api/conversations/{c['id']}/voice", {})
        out = self.post_json(call["gather_url"], {"digit": "1"})
        self.assertTrue(out["ok"])
        self.assertEqual(out["state"], "resolved")
        self.assertEqual(out["action"], "reattempt")


if __name__ == "__main__":
    unittest.main()
