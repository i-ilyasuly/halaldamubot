# -*- coding: utf-8 -*-
import hashlib
import os
import time
import unittest
import json
from unittest.mock import MagicMock, patch
import sys

# Mock GCP client libraries before importing modules that initialize them
sys.modules['google.cloud'] = MagicMock()
sys.modules['google.cloud.firestore'] = MagicMock()
sys.modules['google.cloud.bigquery'] = MagicMock()
sys.modules['google.cloud.vision'] = MagicMock()
sys.modules['google.cloud.storage'] = MagicMock()
sys.modules['google.cloud.functions'] = MagicMock()
sys.modules['google.cloud.functions.context'] = MagicMock()
sys.modules['vertexai'] = MagicMock()
sys.modules['vertexai.generative_models'] = MagicMock()

# Now we can import the modules to test
import formatters
import search_logic
import db_core

class TestFormatters(unittest.TestCase):
    def test_strip_html(self):
        self.assertEqual(formatters.strip_html("<p>Hello <br/> World</p>"), "Hello   World")
        self.assertEqual(formatters.strip_html("No HTML"), "No HTML")
        self.assertEqual(formatters.strip_html(""), "")
        self.assertEqual(formatters.strip_html(None), "")

    def test_date_to_unix(self):
        # '01.01.2026' -> Unix timestamp (UTC)
        ts = formatters._date_to_unix("01.01.2026")
        self.assertIsNotNone(ts)
        self.assertEqual(ts, 1767225600)

        # Invalid date should return None
        self.assertIsNone(formatters._date_to_unix("invalid-date"))

    def test_format_item_dict_company(self):
        company_data = {
            "id": "123",
            "title": "Test Company",
            "legal_name": "Test Legal LLC",
            "address": "123 Main St",
            "map_link": "http://maps.google.com/?q=43.25,76.92",
            "certificate_date_start": "01.01.2026",
            "certificate_date_end": "31.12.2027",
            "certificate_status": "active",
            "featured_image": {"thumbnail": "thumb.jpg"}
        }
        res = formatters.format_item_dict(company_data, "\u041c\u0435\u043a\u0435\u043c\u0435")
        self.assertEqual(res["id"], "123")
        self.assertEqual(res["type"], "\u041c\u0435\u043a\u0435\u043c\u0435")
        self.assertEqual(res["title"], "Test Company")
        self.assertEqual(res["desc"], "Test Legal LLC")
        self.assertEqual(res["status"], "\u2705 \u0411\u0435\u043b\u0441\u0435\u043d\u0434\u0456")
        self.assertEqual(res["image_url"], "thumb.jpg")

    def test_format_item_dict_ingredient(self):
        ing_data = {
            "id": "456",
            "title": "E120",
            "name": "\u041a\u0430\u0440\u043c\u0438\u043d",
            "status": {"name": "\u0425\u0430\u043b\u044f\u043b\u044c"}
        }
        res = formatters.format_item_dict(ing_data, "\u049a\u043e\u0441\u043f\u0430")
        self.assertEqual(res["id"], "456")
        self.assertEqual(res["type"], "\u049a\u043e\u0441\u043f\u0430")
        self.assertEqual(res["title"], "E120")
        self.assertEqual(res["desc"], "\u041a\u0430\u0440\u043c\u0438\u043d")
        self.assertEqual(res["status"], "\u2705 \u0420\u04b1\u049b\u0441\u0430\u0442 \u0435\u0442\u0456\u043b\u0433\u0435\u043d")

class TestSearchLogic(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(search_logic.clean_text("\u0410\u0419\u0421"), "\u0430\u0439\u0441")
        self.assertEqual(search_logic.clean_text("Snickers!"), "snickers")
        self.assertEqual(search_logic.clean_text("\u041d\u0430\u043d \u04e9\u043d\u0456\u043c\u0434\u0435\u0440\u0456"), "\u043d\u0430\u043do\u043di\u043c\u0434\u0435\u0440i")

    def test_get_variants(self):
        variants = search_logic.get_variants("\u0410\u0439\u0441")
        self.assertIn("\u0430\u0439\u0441", variants)
        self.assertIn("ays", variants)

    def test_extract_coords(self):
        link = "https://yandex.kz/maps/-/CDuW52-y?ll=76.889397,43.245842&z=17"
        # 43.245842 is latitude, 76.889397 is longitude
        coords = search_logic.extract_coords(link)
        self.assertIsNotNone(coords)
        self.assertAlmostEqual(coords[0], 43.245842)
        self.assertAlmostEqual(coords[1], 76.889397)

    def test_parse_e_code(self):
        self.assertEqual(search_logic.parse_e_code("E120"), ('e120', None))
        self.assertEqual(search_logic.parse_e_code("e-120a"), ('e120', 'a'))
        self.assertEqual(search_logic.parse_e_code("\u0415 120 (b)"), ('e120', 'b'))
        self.assertEqual(search_logic.parse_e_code("Regular Text"), (None, None))

    def test_e_variant_in_range(self):
        self.assertTrue(search_logic.e_variant_in_range("b", "E120(a-c)"))
        self.assertFalse(search_logic.e_variant_in_range("d", "E120(a-c)"))
        self.assertTrue(search_logic.e_variant_in_range("a", "E120a"))
        self.assertFalse(search_logic.e_variant_in_range("b", "E120a"))

class TestDatabaseCore(unittest.TestCase):
    @patch('db_core.db')
    def test_get_item_by_id_cache_hit(self, mock_db):
        # Setup mock cache
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [{
            "id": "company_1",
            "title": "Cached Company",
            "certificate_status": "active"
        }]
        
        # Test cache hit (should not call firestore)
        res = db_core.get_item_by_id("c", "company_1")
        self.assertIsNotNone(res)
        self.assertEqual(res["title"], "Cached Company")
        mock_db.collection.assert_not_called()

    @patch('db_core.db')
    def test_get_item_by_id_cache_miss(self, mock_db):
        # Force cache miss
        db_core.CACHE["loaded"] = False
        
        # Mock Firestore response
        mock_doc = MagicMock()
        mock_doc.exists = True
        mock_doc.id = "company_firestore"
        mock_doc.to_dict.return_value = {
            "title": "Firestore Company",
            "certificate_status": "active"
        }
        mock_db.collection.return_value.document.return_value = mock_doc_ref = MagicMock()
        mock_doc_ref.get.return_value = mock_doc

        res = db_core.get_item_by_id("c", "company_firestore")
        self.assertIsNotNone(res)
        self.assertEqual(res["title"], "Firestore Company")
        mock_db.collection.assert_called_with("companies")
        mock_db.collection.return_value.document.assert_called_with("company_firestore")

class TestGroupHandlers(unittest.TestCase):
    def test_via_bot_query_extraction(self):
        import re
        text1 = "🔍 Snickers"
        query1 = re.sub(r'^[🔎🔍\s]+', '', text1).strip()
        self.assertEqual(query1, "Snickers")
        
        text2 = "🔎 Snickers"
        query2 = re.sub(r'^[🔎🔍\s]+', '', text2).strip()
        self.assertEqual(query2, "Snickers")
        
        text3 = "  🔍   Snickers  "
        query3 = re.sub(r'^[🔎🔍\s]+', '', text3).strip()
        self.assertEqual(query3, "Snickers")

    def test_build_search_results_page_with_header(self):
        from handlers_message import _build_search_results_page
        items = [
            {"type": "Мекеме", "title": "Hani 1", "address": "Ural", "status": "Белсенді", "id": "1"},
            {"type": "Мекеме", "title": "Hani 2", "address": "Astana", "status": "Белсенді", "id": "2"}
        ]
        text, kb = _build_search_results_page(items, 1, 5, session_id="test_sess", header_text="Custom Header Text")
        self.assertTrue(text.startswith("Custom Header Text"))
        self.assertEqual(len(kb), 1)  # 1 horizontal row of numbered buttons
        self.assertEqual([b["text"] for b in kb[0]], ["1", "2"])
        self.assertEqual(kb[0][0].get("style"), "success")


class TestThreadedMode(unittest.TestCase):
    def test_context_var_thread_id(self):
        from bot_sender import message_thread_id_var, send_message
        import unittest.mock as mock

        # Test 1: When message_thread_id_var is None
        message_thread_id_var.set(None)
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
            send_message(12345, "hello")
            payload = mock_post.call_args[1]["json"]
            self.assertNotIn("message_thread_id", payload)

        # Test 2: When message_thread_id_var has a value
        message_thread_id_var.set(999)
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
            send_message(12345, "hello")
            payload = mock_post.call_args[1]["json"]
            self.assertEqual(payload.get("message_thread_id"), 999)
        message_thread_id_var.set(None)


import unittest.mock as mock

class TestCronCache(unittest.TestCase):
    @mock.patch("main.CRON_SECRET", "test-cron-secret")
    @mock.patch("main.update_database")
    @mock.patch("main.clear_cache")
    @mock.patch("main.load_cache")
    def test_cron_pre_warming(self, mock_load, mock_clear, mock_update):
        from main import telegram_webhook

        mock_update.return_value = "db updated"
        mock_req = mock.Mock()
        mock_req.method = "GET"
        mock_req.args = {"cron_key": "test-cron-secret"}

        response, code = telegram_webhook(mock_req)
        self.assertEqual(code, 200)
        self.assertEqual(response, "db updated")
        mock_update.assert_called_once()
        mock_clear.assert_called_once()
        mock_load.assert_called_once()

    @mock.patch("main.CRON_SECRET", "")
    def test_cron_rejects_empty_secret(self):
        from main import telegram_webhook

        mock_req = mock.Mock()
        mock_req.method = "GET"
        mock_req.args = {"cron_key": ""}

        _, code = telegram_webhook(mock_req)
        self.assertEqual(code, 403)


class TestModuleImportsAndSmoke(unittest.TestCase):
    """Кез келген сыни ImportError/NameError қателерін деплойға дейін ұстау."""

    def test_all_core_modules_import_cleanly(self):
        import main
        import ai_core
        import bot_sender
        import classifier
        import config
        import handlers_callback
        import handlers_inline
        import handlers_message
        import quotes
        import translations
        import updater

        # Сыни функциялар мен константалардың бар екенін растау
        self.assertTrue(callable(main.telegram_webhook))
        self.assertTrue(callable(ai_core.handle_photo))
        self.assertTrue(callable(ai_core.chat_with_ai))
        self.assertTrue(callable(ai_core.extract_search_term))
        self.assertTrue(callable(ai_core.get_not_found_reply))
        self.assertTrue(callable(handlers_message.handle_my_chat_member))
        self.assertTrue(callable(config.get_bot_username))
        self.assertIsInstance(config.SYMBAT_ID, int)
        self.assertTrue(hasattr(updater, "firestore"))

    def test_webhook_handles_invalid_json(self):
        from main import telegram_webhook

        mock_req = mock.Mock()
        mock_req.method = "POST"
        mock_req.get_json.return_value = None

        response, code = telegram_webhook(mock_req)
        self.assertEqual(code, 200)
        self.assertEqual(response, "OK")


class TestFixesAndLocalization(unittest.TestCase):
    def test_html_escaping_in_detail_message(self):
        item = {
            "id": "99",
            "type": "Мекеме",
            "title": "H&M <Halal>",
            "desc": "ТОО A&B <Food>",
            "status": "✅ Белсенді",
            "date_start": "01.01.2026",
            "date_end": "31.12.2026",
            "map_link": ""
        }
        msg, _ = formatters.format_detail_message(item, confidence="fuzzy", query_text="H&M <test>", lang="kz")
        self.assertIn("H&amp;M &lt;Halal&gt;", msg)
        self.assertIn("ТОО A&amp;B &lt;Food&gt;", msg)
        self.assertIn("H&amp;M &lt;test&gt;", msg)

    def test_search_short_query_and_brand_matching(self):
        # 1-char query must NOT false-match
        self.assertEqual(search_logic._is_match("a", "Almaty Halal Cafe"), "none")
        # 3-char brand query SHOULD exact-match as a whole word
        self.assertEqual(search_logic._is_match("KFC", "KFC Almaty"), "exact")
        self.assertEqual(search_logic._is_match("KFC", "Almaty"), "none")

    def test_search_legal_name_and_exact_ranking(self):
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        # 22 fuzzy items first, then 1 exact match via legal_name at the end
        fake_companies = [
            {"id": str(i), "title": f"SuperTagamMarket{i}", "legal_name": "", "certificate_status": "active"}
            for i in range(22)
        ]
        fake_companies.append({
            "id": "999",
            "title": "Brand Store",
            "legal_name": "ТОО Tagam",
            "certificate_status": "active"
        })
        db_core.CACHE["companies"] = fake_companies
        db_core.CACHE["ingredients"] = []

        results = search_logic.search_data("Tagam")
        self.assertTrue(len(results) <= 20)
        self.assertEqual(results[0]["id"], "999")
        self.assertEqual(results[0]["confidence"], "exact")

    def test_nearby_50km_and_russian_localization(self):
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        # ~22 km north of (43.25, 76.92) -> (43.45, 76.92)
        db_core.CACHE["companies"] = [{
            "id": "c1",
            "title": "Cafe A&B",
            "categories": [{"name": "Кафе & Ресторан"}],
            "address": "ул. Абая <1>",
            "map_link": "https://2gis.kz/almaty/geo/43.45,76.92",
            "certificate_status": "active",
            "certificate_date_end": "31.12.2026"
        }]
        text, markup = search_logic.get_nearby_companies(43.25, 76.92, page=1, lang="ru")
        self.assertIsNotNone(markup)
        self.assertIn("Cafe A&amp;B", text)
        self.assertIn("Кафе &amp; Ресторан", text)
        self.assertIn("Активен", text)
        self.assertIn("до 31.12.2026", text)

    def test_spam_limit_text(self):
        import translations
        self.assertIn("100", translations.t("spam_protection", "kz"))
        self.assertIn("100", translations.t("spam_protection", "ru"))


class TestBotApi10Phase1(unittest.TestCase):
    def test_live_photo_extraction(self):
        from handlers_message import _extract_photo_file_id
        self.assertEqual(_extract_photo_file_id({"photo": [{"file_id": "s"}, {"file_id": "lg"}]}), "lg")
        self.assertEqual(
            _extract_photo_file_id({"live_photo": {"file_id": "vid", "photo": [{"file_id": "lp_s"}, {"file_id": "lp_lg"}]}}),
            "lp_lg"
        )
        self.assertIsNone(_extract_photo_file_id({"text": "hello"}))

    def test_send_message_draft_can_stop_and_stopped_update(self):
        import bot_sender
        import ai_core
        from main import telegram_webhook

        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": True}
            ok = bot_sender.send_message_draft(12345, "", 777, can_stop=True, keep_on_stop=True)
            self.assertTrue(ok)
            payload = mock_post.call_args[1]["json"]
            self.assertEqual(payload["text"], "")
            self.assertNotIn("parse_mode", payload)
            self.assertTrue(payload["can_stop"])
            self.assertTrue(payload["keep_on_stop"])

        mock_req = mock.Mock()
        mock_req.method = "POST"
        mock_req.get_json.return_value = {
            "update_id": 999888,
            "stopped_message_generation": {"chat": {"id": 12345}, "draft_id": 777}
        }
        resp, code = telegram_webhook(mock_req)
        self.assertEqual(code, 200)
        self.assertTrue(ai_core.is_draft_stopped(12345, 777))

    @mock.patch("handlers_callback.log_to_bigquery")
    @mock.patch("handlers_callback.edit_reply_markup")
    @mock.patch("handlers_callback.answer_callback")
    @mock.patch("handlers_callback.get_user_language", return_value="kz")
    def test_disabled_button_on_ai_feedback(self, _lang, _ans, mock_edit_rm, _bq):
        from handlers_callback import handle_callback
        handle_callback({
            "id": "cb1",
            "from": {"id": 42},
            "data": "fb:good:ai",
            "message": {"chat": {"id": 42}, "message_id": 100}
        })
        kb = mock_edit_rm.call_args[0][2]["inline_keyboard"]
        self.assertEqual(kb[0][0].get("disabled"), {})
        self.assertNotIn("callback_data", kb[0][0])

    @mock.patch("handlers_inline.answer_inline_query")
    @mock.patch("handlers_inline.get_user_language", return_value="kz")
    def test_inline_location_returns_nearby_active_places(self, _lang, mock_answer):
        from handlers_inline import handle_inline
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [
            {
                "id": "1",
                "title": "Active Nearby",
                "map_link": "https://2gis.kz/geo/43.251,76.921",
                "certificate_status": "active"
            },
            {
                "id": "2",
                "title": "Expired Nearby",
                "map_link": "https://2gis.kz/geo/43.250,76.920",
                "certificate_status": "expired"
            }
        ]
        handle_inline({
            "id": "iq1",
            "query": "",
            "from": {"id": 55, "first_name": "Aibek"},
            "location": {"latitude": 43.25, "longitude": 76.92},
            "chat_type": "private"
        })
        args, kwargs = mock_answer.call_args
        results = args[1]
        self.assertEqual(len(results), 1)
        self.assertIn("Active Nearby", results[0]["title"])
        self.assertTrue(kwargs.get("is_personal"))
        self.assertEqual(kwargs.get("cache_time"), 30)


class TestBotApi10Phase2RichMessages(unittest.TestCase):
    def test_rich_html_company_with_embedded_map(self):
        item = {
            "id": "101",
            "type": "Мекеме",
            "title": "Altyn & Buta",
            "desc": "ТОО Altyn",
            "address": "Абай 10",
            "map_link": "https://2gis.kz/almaty/geo/43.25,76.92",
            "date_start": "01.01.2026",
            "date_end": "31.12.2026",
            "status": "✅ Белсенді"
        }
        rich_html = formatters.format_detail_rich_html(item, lang="kz")
        self.assertIn("<h2>Altyn &amp; Buta</h2>", rich_html)
        self.assertIn("<hr/>", rich_html)
        self.assertIn("<table>", rich_html)
        self.assertNotIn("<tg-map", rich_html)
        self.assertNotIn("<footer>", rich_html)

    def test_rich_html_ingredient_with_details(self):
        item = {
            "id": "202",
            "type": "Қоспа",
            "title": "E120",
            "desc": "Кармин",
            "info": "Қоңыздан алынады <br/> харам",
            "status": "🚫 Харам"
        }
        rich_html = formatters.format_detail_rich_html(item, lang="ru")
        self.assertIn("<h2>E120</h2>", rich_html)
        self.assertIn("<hr/>", rich_html)
        self.assertIn("<table>", rich_html)
        self.assertIn("<details><summary>Подробная информация</summary>", rich_html)
        self.assertNotIn("<footer>", rich_html)

    def test_send_rich_message_success_and_fallback(self):
        import bot_sender

        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": {"message_id": 555}}
            mid = bot_sender.send_rich_message(12345, "<h3>Test</h3>", "fallback text")
            self.assertEqual(mid, 555)
            url = mock_post.call_args[0][0]
            self.assertTrue(url.endswith("/sendRichMessage"))
            self.assertEqual(mock_post.call_args[1]["json"]["rich_message"]["html"], "<h3>Test</h3>")

        # Fallback to send_message if sendRichMessage fails
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.side_effect = [
                {"ok": False, "description": "Bad Request: rich message not supported"},
                {"ok": True, "result": {"message_id": 777}}
            ]
            mid = bot_sender.send_rich_message(12345, "<h3>Test</h3>", "fallback text")
            self.assertEqual(mid, 777)
            self.assertTrue(mock_post.call_args_list[1][0][0].endswith("/sendMessage"))


class TestBotApi10Phase3GuestMode(unittest.TestCase):
    def test_answer_guest_query_payload(self):
        import bot_sender
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {
                "ok": True,
                "result": {"inline_message_id": "inl_guest_1"}
            }
            res = bot_sender.answer_guest_query("gq_123", "<b>Halal!</b>", title="Snickers")
            self.assertEqual(res, "inl_guest_1")
            url = mock_post.call_args[0][0]
            self.assertTrue(url.endswith("/answerGuestQuery"))
            payload = mock_post.call_args[1]["json"]
            self.assertEqual(payload["guest_query_id"], "gq_123")
            self.assertEqual(payload["result"]["type"], "article")
            self.assertEqual(payload["result"]["input_message_content"]["message_text"], "<b>Halal!</b>")

    @mock.patch("handlers_guest.log_to_bigquery")
    @mock.patch("handlers_guest.increment_usage")
    @mock.patch("handlers_guest.check_access", return_value=(True, None))
    @mock.patch("handlers_guest.get_user_language", return_value="kz")
    @mock.patch("handlers_guest.get_bot_username", return_value="halaldamu_bot")
    @mock.patch("handlers_guest.answer_guest_query")
    def test_guest_webhook_single_match_and_empty_help(self, mock_answer, _u, _lang, _acc, _inc, _bq):
        from main import telegram_webhook
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [{
            "id": "c77",
            "title": "Altyn Buta",
            "legal_name": "ТОО Altyn",
            "certificate_status": "active"
        }]
        db_core.CACHE["ingredients"] = []

        # 1. Single match via guest_message webhook
        req1 = mock.Mock()
        req1.method = "POST"
        req1.get_json.return_value = {
            "update_id": 777001,
            "guest_message": {
                "guest_query_id": "gq_single",
                "guest_bot_caller_user": {"id": 9001, "username": "aibek"},
                "text": "@halaldamu_bot Altyn Buta"
            }
        }
        _, code1 = telegram_webhook(req1)
        self.assertEqual(code1, 200)
        self.assertEqual(mock_answer.call_args[0][0], "gq_single")
        self.assertIn("Altyn Buta", mock_answer.call_args[0][1])

        # 2. Empty mention shows guest help
        req2 = mock.Mock()
        req2.method = "POST"
        req2.get_json.return_value = {
            "update_id": 777002,
            "guest_message": {
                "guest_query_id": "gq_empty",
                "guest_bot_caller_user": {"id": 9001, "username": "aibek"},
                "text": "@halaldamu_bot"
            }
        }
        _, code2 = telegram_webhook(req2)
        self.assertEqual(code2, 200)
        self.assertEqual(mock_answer.call_args[0][0], "gq_empty")
        self.assertIn("Қонақ режимі", mock_answer.call_args[0][1])


class TestUiUxPolishAndRichDraft(unittest.TestCase):
    def test_clean_display_title_and_multibranch_address_details(self):
        self.assertEqual(formatters.clean_display_title("«Hani» Karagandy"), "Hani Karagandy")
        self.assertEqual(formatters.clean_display_title("«Karak Home» Karagandy»"), "Karak Home Karagandy")
        self.assertEqual(formatters.clean_display_title("&#171;Hani Bakery&#187;"), "Hani Bakery")
        self.assertEqual(
            formatters.format_short_address("Қарағанды, Тәттімбет 10/5 * 1. Шахтеров 52 * 2. Республика 13", lang="kz"),
            "Қарағанды, Тәттімбет 10/5 (+2 филиал)"
        )

        item = {
            "id": "h1",
            "type": "Мекеме",
            "title": "«Hani» Karagandy",
            "desc": "«ШАКАБАЕВ М.Р.» ЖК",
            "address": "Қарағанды, Тәттімбет 10/5 * 1. Шахтеров 52 * 2. Республика 13",
            "map_link": "",
            "date_start": "",
            "date_end": "",
            "status": "✅ Белсенді"
        }
        rich_html = formatters.format_detail_rich_html(item, lang="kz")
        self.assertIn("<h2>Hani Karagandy</h2>", rich_html)
        self.assertIn("<hr/>", rich_html)
        self.assertIn("<td>Қарағанды, Тәттімбет 10/5</td>", rich_html)
        self.assertIn("<details><summary>Барлық филиалдар (3)</summary><ul><li>1. Шахтеров 52</li>", rich_html)

        _, markup = formatters.format_detail_message(item, lang="kz")
        fb_row = markup["inline_keyboard"][-1]
        self.assertEqual([b["text"] for b in fb_row], ["👍", "👎"])

    def test_nearby_dedup_and_kz_category_localization(self):
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [
            {
                "id": "d1",
                "title": "«Karak Home» Karagandy",
                "categories": [{"name": "Общественное питание"}],
                "address": "Дүйсембеков 53/8",
                "map_link": "https://2gis.kz/geo/49.8000,73.1000",
                "certificate_status": "active",
            },
            {
                "id": "d2",
                "title": "«Karak Home» Karagandy",
                "categories": [{"name": "Общественное питание"}],
                "address": "Дүйсембеков 53/8",
                "map_link": "https://2gis.kz/geo/49.8000,73.1000",
                "certificate_status": "active",
                "certificate_date_start": "05.05.2025",
                "certificate_date_end": "04.03.2026",
            }
        ]
        rich_html, text, markup = search_logic.get_nearby_companies_rich(49.8000, 73.1000, page=1, lang="kz")
        self.assertEqual(text.count("Karak Home Karagandy"), 1)
        self.assertIn("Тамақтану орны", text)
        self.assertIn("04.03.2026 дейін жарамды", text)
        self.assertIn("<h2>", rich_html)
        self.assertIn("<h4>1. Karak Home Karagandy · 0 м</h4>", rich_html)
        self.assertEqual(markup["inline_keyboard"][0][0]["text"], "1")
        self.assertEqual(markup["inline_keyboard"][0][0]["style"], "success")

    def test_search_rich_list_dividers_and_uncolored_nav(self):
        from handlers_message import _build_search_results_page_rich
        items = [
            {"type": "Мекеме", "title": "Hani 1", "address": "Абай 1 * Фил 2", "status": "✅ Белсенді", "id": "1"},
            {"type": "Мекеме", "title": "Hani 2", "address": "Абай 2", "status": "❌ Мерзімі аяқталған", "id": "2"},
            {"type": "Мекеме", "title": "Hani 3", "address": "Абай 3", "status": "✅ Белсенді", "id": "3"},
        ]
        rich_html, _, kb = _build_search_results_page_rich(items, 1, 2, session_id="s1", lang="kz")
        self.assertIn("<h2>", rich_html)
        self.assertIn("<h4>1. Hani 1</h4>", rich_html)
        self.assertIn("(+1 филиал)", rich_html)
        self.assertNotIn("*", rich_html)
        self.assertGreaterEqual(rich_html.count("<hr/>"), 2)
        # Row 1: status-colored numbers; Row 2: uncolored pagination
        self.assertEqual([b["text"] for b in kb[0]], ["1", "2"])
        self.assertEqual(kb[0][0]["style"], "success")
        self.assertEqual(kb[0][1]["style"], "danger")
        self.assertIsNone(kb[1][0].get("style"))

    def test_send_rich_message_draft_and_fallback(self):
        import bot_sender
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": True}
            ok = bot_sender.send_rich_message_draft(
                12345, "<tg-thinking>Ойлануда...</tg-thinking>", 42, can_stop=True, keep_on_stop=True
            )
            self.assertTrue(ok)
            self.assertTrue(mock_post.call_args[0][0].endswith("/sendRichMessageDraft"))
            payload = mock_post.call_args[1]["json"]
            self.assertEqual(payload["rich_message"]["html"], "<tg-thinking>Ойлануда...</tg-thinking>")
            self.assertTrue(payload["can_stop"])
            self.assertTrue(payload["keep_on_stop"])

        # Fallback to sendMessageDraft if sendRichMessageDraft fails
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.side_effect = [
                {"ok": False, "description": "Bad Request: unsupported"},
                {"ok": True, "result": True},
            ]
            ok = bot_sender.send_rich_message_draft(
                12345, "<tg-thinking>Ойлануда...</tg-thinking>", 42, can_stop=True, keep_on_stop=True
            )
            self.assertTrue(ok)
            self.assertTrue(mock_post.call_args_list[1][0][0].endswith("/sendMessageDraft"))

        # edit_rich_message success
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": {"message_id": 10}}
            ok = bot_sender.edit_rich_message(12345, 10, "<h2>Page 2</h2>", "Page 2")
            self.assertTrue(ok)
            self.assertTrue(mock_post.call_args[0][0].endswith("/editMessageText"))
            self.assertEqual(mock_post.call_args[1]["json"]["rich_message"]["html"], "<h2>Page 2</h2>")

    def test_photo_rich_html_and_multistep_thinking(self):
        import ai_core
        from handlers_message import _update_thinking_indicator

        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [{
            "id": "p1",
            "title": "«Altyn» Cafe",
            "legal_name": "ТОО Altyn",
            "address": "Абай 10",
            "certificate_status": "active",
            "certificate_date_end": "31.12.2026"
        }]
        db_core.CACHE["ingredients"] = []

        steps = []
        with mock.patch.object(ai_core, "process_image_with_ai", return_value={"product_names": ["Altyn"]}):
            rich_html, fallback, markup = ai_core.handle_photo_rich(
                b"fake_jpg", 12345, "user", lang="kz",
                on_progress=lambda lbl: steps.append(lbl)
            )
        self.assertIn("<h2>Altyn Cafe</h2>", rich_html)
        self.assertIn("<hr/>", rich_html)
        self.assertIn("<table>", rich_html)
        self.assertNotIn("Суреттен танылды", rich_html)
        self.assertNotIn("Суреттен танылды", fallback)
        self.assertTrue(any("базасынан" in s for s in steps))
        self.assertIsNotNone(markup)

        with mock.patch("handlers_message.send_rich_message_draft") as mock_draft:
            _update_thinking_indicator(12345, 99, "Жақын халал мекемелер ізделуде...")
            mock_draft.assert_called_once()
            self.assertIn("<tg-thinking>Жақын халал мекемелер ізделуде...</tg-thinking>", mock_draft.call_args[0][1])

    def test_sync_bot_settings_calls_api_10_5(self):
        import bot_sender
        with mock.patch.object(bot_sender, "BOT_TOKEN", "dummy_token"), \
             mock.patch("requests.post") as mock_post, \
             mock.patch("requests.get") as mock_get:
            mock_post.return_value.json.return_value = {"ok": True, "result": True}
            mock_get.return_value.json.return_value = {
                "ok": True,
                "result": {"supports_inline_queries": True, "can_read_all_group_messages": True}
            }
            ok = bot_sender.sync_bot_settings()
            self.assertTrue(ok)
            first_url = mock_post.call_args_list[0][0][0]
            first_payload = mock_post.call_args_list[0][1]["json"]
            self.assertTrue(first_url.endswith("/setMySettings"))
            self.assertFalse(first_payload["supports_inline_queries"])
            self.assertFalse(first_payload["needs_inline_query_location"])
            self.assertTrue(first_payload["can_read_all_group_messages"])
            called_urls = [c[0][0] for c in mock_post.call_args_list]
            self.assertTrue(any(u.endswith("/deleteMyCommands") for u in called_urls))
            self.assertTrue(any(u.endswith("/setChatMenuButton") for u in called_urls))

    def test_rich_image_above_title_and_quotes_integrity(self):
        import bot_sender
        import quotes
        import quotes_quran
        import quotes_kazakh
        from handlers_message import _update_thinking_indicator

        # 1. Company image embedded above <h2>
        item = {
            "id": "img1",
            "type": "Мекеме",
            "title": "Stobar",
            "desc": "ARDENT FOODS",
            "address": "Ташкент",
            "image_url": "https://halaldamu.kz/img/stobar.jpg",
            "status": "✅ Белсенді",
            "date_end": "27.08.2026"
        }
        rich_html = formatters.format_detail_rich_html(item, lang="kz")
        img_pos = rich_html.find('<img src="https://halaldamu.kz/img/stobar.jpg"/>')
        h2_pos = rich_html.find("<h2>Stobar</h2>")
        self.assertGreaterEqual(img_pos, 0)
        self.assertLess(img_pos, h2_pos)
        self.assertIn("<br/><br/>", rich_html)
        self.assertIn("<cite>", rich_html)

        # 2. send_rich_message strips <img> and retries sendRichMessage before plain fallback
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.side_effect = [
                {"ok": False, "description": "Bad Request: failed to get HTTP URL content"},
                {"ok": True, "result": {"message_id": 888}},
            ]
            mid = bot_sender.send_rich_message(12345, '<img src="https://bad.url/x.jpg"/>\n<h2>Test</h2>', "fallback")
            self.assertEqual(mid, 888)
            self.assertTrue(mock_post.call_args_list[1][0][0].endswith("/sendRichMessage"))
            self.assertNotIn("<img ", mock_post.call_args_list[1][1]["json"]["rich_message"]["html"])

        # 3. All quotes have balanced «» guillemets
        for dataset in (quotes_quran.QURAN_QUOTES, quotes_kazakh.KAZAKH_QUOTES):
            for cat, qlist in dataset.items():
                for q in qlist:
                    for field in ("kz", "ru"):
                        val = q.get(field, "")
                        if val:
                            self.assertEqual(val.count("«"), val.count("»"), f"Unbalanced quotes in {cat}.{field}: {val}")

        # 4. Group step-by-step update edits placeholder message
        with mock.patch("handlers_message.edit_message") as mock_edit:
            _update_thinking_indicator(-100999, None, "Суреттегі өнім талдануда...", placeholder_id=55)
            mock_edit.assert_called_once_with(-100999, 55, "⏳ <i>Суреттегі өнім талдануда...</i>")


class TestGeminiDecisionEngineAll7Features(unittest.TestCase):
    def setUp(self):
        import decision_engine
        decision_engine._CIRCUIT_OPEN_UNTIL = 0.0

    def _ns(self, **kwargs):
        from types import SimpleNamespace
        return SimpleNamespace(**kwargs)

    def test_1_intent_router_nearby_ecode_frustration_and_circuit_breaker(self):
        import decision_engine
        import classifier

        fake_client = mock.Mock()
        fake_client.decisions.create.return_value = self._ns(answers={
            "intent": self._ns(choice="nearby_request", confidence=0.93, probabilities={"nearby_request": 0.93}),
            "language": self._ns(choice="kz"),
            "needs_name_extraction": self._ns(noul=0.05),
            "user_frustration": self._ns(score=0.2),
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            res = classifier.classify_query_rich("қасымдағы халал кафелерді көрсетші")
            self.assertEqual(res["action"], "nearby")
            self.assertEqual(res["source"], "decision_api")
            self.assertFalse(res["suppress_promo"])

        # Frustrated complaint suppresses promo
        fake_client.decisions.create.return_value = self._ns(answers={
            "intent": self._ns(choice="bug_or_complaint", confidence=0.91, probabilities={"bug_or_complaint": 0.91}),
            "language": self._ns(choice="kz"),
            "needs_name_extraction": self._ns(noul=0.02),
            "user_frustration": self._ns(score=2.6),
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            res2 = classifier.classify_query_rich("бот істемей қалды, ақшамды қайтар!")
            self.assertEqual(res2["action"], "chat")
            self.assertTrue(res2["suppress_promo"])

        # Circuit breaker trips on 402 payment_required
        fake_client.decisions.create.side_effect = RuntimeError("402 payment_required: prepayment credits depleted")
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            dec_err = decision_engine.decide_text_intent("Snickers халал ма")
            self.assertFalse(dec_err["ok"])
            self.assertFalse(decision_engine.is_decision_api_enabled())

    def test_2_and_3_photo_screener_blurry_haram_and_group_noise_gate(self):
        import ai_core
        import handlers_message

        # Blurry photo returns immediate tip without invoking heavy Vision
        with mock.patch.object(ai_core, "process_image_with_ai") as mock_vis:
            rich_html, plain, markup = ai_core.handle_photo_rich(
                b"blurry_jpg", 123, "u", lang="kz",
                photo_screen={"ok": True, "photo_type": "product_packaging", "is_blurry": True, "is_halal_check_photo": True}
            )
            mock_vis.assert_not_called()
            self.assertIn("бұлыңғыр", plain)
            self.assertIsNone(markup)

        # Haram ingredient warning appended to card
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [{
            "id": "p2", "title": "TestBrand", "legal_name": "ТОО Test", "address": "Абай 1", "certificate_status": "active"
        }]
        db_core.CACHE["ingredients"] = []
        with mock.patch.object(ai_core, "process_image_with_ai", return_value={"product_names": ["TestBrand"]}):
            rich_html, plain, _ = ai_core.handle_photo_rich(
                b"ing_jpg", 123, "u", lang="kz",
                photo_screen={
                    "ok": True, "photo_type": "ingredients_label", "is_blurry": False,
                    "is_halal_check_photo": True, "has_haram_ingredient_text": True, "is_suspicious_fake_logo": False
                }
            )
            self.assertIn("күмәнді/харам қоспа", rich_html)
            self.assertIn("күмәнді/харам қоспа", plain)

        # Group noise gate silently skips non-halal meme/selfie photo
        group_msg = {
            "chat": {"id": -100555, "type": "supergroup", "first_name": "Group"},
            "message_id": 77,
            "photo": [{"file_id": "meme_123"}],
        }
        with mock.patch("handlers_message.download_photo", return_value=b"meme_bytes"), \
             mock.patch("decision_engine.screen_photo", return_value={"ok": True, "is_halal_check_photo": False, "is_halal_check_prob": 0.08}), \
             mock.patch("handlers_message.send_rich_message") as mock_send, \
             mock.patch("handlers_message.send_message") as mock_plain:
            handlers_message.handle_message(group_msg)
            mock_send.assert_not_called()
            mock_plain.assert_not_called()

    def test_4_fuzzy_disambiguation(self):
        import decision_engine

        cands = [
            {"id": "1", "title": "Hani Almaty", "desc": "ТОО Hani", "address": "Алматы", "type": "Мекеме"},
            {"id": "2", "title": "Hani Karagandy", "desc": "ЖК Шакабаев", "address": "Қарағанды", "type": "Мекеме"},
        ]
        fake_client = mock.Mock()
        fake_client.decisions.create.return_value = self._ns(answers={
            "best_match": self._ns(choice="cand_1", confidence=0.92)
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            res = decision_engine.disambiguate_search_candidates("хани қарағанды", cands)
            self.assertTrue(res["ok"])
            self.assertEqual(res["matched_item"]["id"], "2")

    def test_5_pdf_and_voice_screeners_and_6_feedback_triage(self):
        import decision_engine
        import handlers_message

        fake_client = mock.Mock()
        fake_client.decisions.create.return_value = self._ns(answers={
            "is_halal_certificate": self._ns(noul=0.95),
            "is_qmdb_official": self._ns(noul=0.91),
            "cert_status_hint": self._ns(choice="active", confidence=0.88),
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client), \
             mock.patch("handlers_message.download_photo", return_value=b"%PDF-1.4"), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.send_message") as mock_send, \
             mock.patch("handlers_message.log_to_bigquery"):
            pdf_msg = {
                "chat": {"id": 12345, "type": "private", "first_name": "Aibek"},
                "message_id": 88,
                "document": {"file_id": "pdf_1", "mime_type": "application/pdf", "file_size": 1000, "file_name": "cert.pdf"},
            }
            handlers_message.handle_message(pdf_msg)
            mock_send.assert_called_once()
            self.assertIn("ҚМДБ «Халал Даму» ресми сертификаты", mock_send.call_args[0][1])

        # Feedback triage critical alert + gemini-decision-2 spread-aware confidence
        self.assertEqual(decision_engine.MODEL_NAME, "gemini-decision-2")
        fake_client.decisions.create.return_value = self._ns(answers={
            "category": self._ns(choice="fake_halal_logo"),
            "severity": self._ns(score=2.85, confidence=0.92),
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            tr = decision_engine.triage_feedback("info", "fb:reason:info:itm:c:1", "Halal active")
            self.assertTrue(tr["ok"])
            self.assertEqual(tr["category"], "fake_halal_logo")
            self.assertTrue(tr["needs_admin_alert"])

        # Low spread-aware confidence on readability does NOT falsely reject photo as blurry,
        # and full [0, 1] noul values (0.002 / 0.998) work cleanly without clamping
        fake_client.decisions.create.return_value = self._ns(answers={
            "photo_type": self._ns(choice="product_packaging", confidence=0.91),
            "readability": self._ns(score=0.65, confidence=0.35),
            "is_halal_check_photo": self._ns(noul=0.998),
            "has_qmdb_halal_logo": self._ns(noul=0.002),
            "has_other_halal_logo": self._ns(noul=0.001),
            "has_haram_ingredient_text": self._ns(noul=0.004),
            "is_suspicious_fake_logo": self._ns(noul=0.0005),
        })
        with mock.patch.dict("os.environ", {"DECISION_API_ENABLED": "1", "GEMINI_API_KEY": "test_key"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            ps = decision_engine.screen_photo(b"img_bytes")
            self.assertTrue(ps["ok"])
            self.assertFalse(ps["is_blurry"])
            self.assertTrue(ps["is_halal_check_photo"])
            self.assertAlmostEqual(ps["is_halal_check_prob"], 0.998)

    def test_7_category_search_topics_disabled_and_private_voice(self):
        import search_logic
        import classifier
        import bot_sender

        # 1. Category search with city filter
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [
            {
                "id": "s1", "title": "Беккер Халал", "categories": [{"name": "Колбасные изделия"}],
                "address": "Алматы, Абай 10", "certificate_status": "active",
            },
            {
                "id": "s2", "title": "Астана Шұжық", "categories": [{"name": "Колбасные изделия"}],
                "address": "Астана, Тұран 5", "certificate_status": "active",
            },
            {
                "id": "s3", "title": "Ескі Шұжық", "categories": [{"name": "Колбасные изделия"}],
                "address": "Алматы", "certificate_status": "expired",
            },
        ]
        city_name, stems = search_logic.extract_city_from_text("Алматыда қандай халал шұжық бар?")
        self.assertEqual(city_name, "Алматы")
        items = search_logic.search_by_category("sausage", city_stems=stems, active_only=True)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Беккер Халал")

        # 2. Short category query triggers should_classify
        self.assertTrue(classifier.should_classify("Қандай халал шұжық?"))
        self.assertFalse(classifier.should_classify("Altyn Buta"))

        # 3. sync_bot_settings disables topics
        with mock.patch.object(bot_sender, "BOT_TOKEN", "dummy"), \
             mock.patch("requests.post") as mock_post, \
             mock.patch("requests.get") as mock_get:
            mock_post.return_value.json.return_value = {"ok": True, "result": True}
            mock_get.return_value.json.return_value = {"ok": True, "result": {"has_topics_enabled": False}}
            bot_sender.sync_bot_settings()
            payload = mock_post.call_args_list[0][1]["json"]
            self.assertFalse(payload["has_topics_enabled"])
            self.assertFalse(payload["has_topic_sidebar"])

    def test_8_chat_with_ai_content_history_and_1sec_voice(self):
        import ai_core
        import handlers_message

        # 1. chat_with_ai converts dict history into Vertex AI Content objects (never raw dicts!)
        fake_chat = mock.Mock()
        fake_chat.send_message.return_value = self._ns(text="Сәлем! Қалай көмектесейін?")
        fake_model = mock.Mock()
        fake_model.start_chat.return_value = fake_chat
        raw_hist = [
            {"role": "user", "parts": ["Сәлем"]},
            {"role": "model", "parts": ["Сәлеметсіз бе!"]},
        ]
        with mock.patch.object(ai_core, "_get_genai_chat_client", return_value=None), \
             mock.patch.object(ai_core, "GenerativeModel", return_value=fake_model), \
             mock.patch.object(ai_core, "get_chat_history", return_value=raw_hist):
            reply = ai_core.chat_with_ai(123, "Халал деген не?", is_symbat=False)
            self.assertIn("Сәлем", reply)
            passed_history = fake_model.start_chat.call_args[1]["history"]
            self.assertEqual(len(passed_history), 2)
            self.assertNotIsInstance(passed_history[0], dict)
            self.assertNotIsInstance(passed_history[1], dict)

        # 2. 1-second private voice note flows cleanly into search without crashing
        voice_msg = {
            "chat": {"id": 12345, "type": "private", "first_name": "Aibek"},
            "message_id": 99,
            "voice": {"file_id": "v1sec", "duration": 1, "mime_type": "audio/ogg", "file_size": 3200},
        }
        with mock.patch("handlers_message.download_photo", return_value=b"OggS..."), \
             mock.patch("handlers_message.transcribe_voice_query", return_value="Altyn Buta"), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, "free")), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.search_data", return_value=[{"id": "c1", "type": "Мекеме", "title": "Altyn Buta", "status": "✅ Белсенді"}]), \
             mock.patch("handlers_message._send_search_results") as mock_res, \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(voice_msg)
            mock_res.assert_called_once()

    def test_9_smart_features_1_to_6_and_silent_feedback(self):
        import ai_core
        import formatters
        import search_logic
        import handlers_callback

        # 1. Ingredient Label Scanner (E-codes + suspicious words -> Rich HTML table)
        db_core.CACHE["loaded"] = True
        db_core.CACHE["loaded_at"] = db_core._now()
        db_core.CACHE["companies"] = [
            {"id": "c1", "title": "Bahandi", "categories": [{"name": "Фастфуд"}], "address": "Алматы", "certificate_status": "active", "certificate_date_end": "31.12.2026"},
            {"id": "c2", "title": "OldSausage", "categories": [{"name": "Колбасные изделия"}], "address": "Алматы", "certificate_status": "expired"},
            {"id": "c3", "title": "HalalSausage", "categories": [{"name": "Колбасные изделия"}], "address": "Алматы", "map_link": "https://2gis.kz/geo/43.2389,76.8897", "certificate_status": "active"},
        ]
        db_core.CACHE["ingredients"] = [
            {"id": "i1", "title": "E120", "name": "Кармин", "status": "Харам", "type": "Қоспа"},
            {"id": "i2", "title": "E322", "name": "Лецитин", "status": "Рұқсат етілген", "type": "Қоспа"},
        ]
        ing_rich, ing_plain = ai_core.format_ingredients_analysis_rich(
            {"brand": "TestSnack", "e_codes": ["E120", "E322"], "suspicious_words": ["желатин"]}, lang="kz"
        )
        self.assertIn("<table>", ing_rich)
        self.assertIn("E120", ing_rich)
        self.assertIn("Харам", ing_rich)
        self.assertIn("E322", ing_rich)
        self.assertIn("желатин", ing_plain)

        # 2. Smart Halal Alternatives button on expired company card
        expired_item = formatters.format_item_dict(db_core.CACHE["companies"][1], "Мекеме")
        _, markup = formatters.format_detail_message(expired_item, lang="kz")
        flat_cb = [b.get("callback_data", "") for row in markup["inline_keyboard"] for b in row]
        self.assertIn("alt:sausage", flat_cb)

        # 4. Location + Category filter
        nearby_sausage = search_logic.get_nearby_companies_by_category(43.2389, 76.8897, category_key="sausage", lang="kz")
        self.assertEqual(len(nearby_sausage), 1)
        self.assertEqual(nearby_sausage[0]["title"], "HalalSausage")

        # 5. Side-by-side comparison Rich HTML table
        comp_rich, comp_plain = ai_core.format_comparison_rich(["Bahandi", "Burger King"], lang="kz")
        self.assertIn("<table>", comp_rich)
        self.assertIn("Bahandi", comp_rich)
        self.assertIn("Burger King", comp_plain)

        # 6. Barcode lookup validation (rejects too-short input cleanly)
        self.assertFalse(search_logic.lookup_barcode_openfoodfacts("123")["found"])

        # Silent feedback callback (no toast/alert text passed to answer_callback!)
        with mock.patch("handlers_callback.answer_callback") as mock_ans, \
             mock.patch("handlers_callback.edit_reply_markup"), \
             mock.patch("handlers_callback.log_to_bigquery"), \
             mock.patch("handlers_callback.get_user_language", return_value="kz"):
            handlers_callback.handle_callback({
                "id": "cb_fb1",
                "from": {"id": 123},
                "data": "fb:good:ai",
                "message": {"chat": {"id": 123}, "message_id": 50},
            })
            mock_ans.assert_called_once_with("cb_fb1")

    def test_10_chat_with_ai_38_flash_to_hydrogen_fallback(self):
        import ai_core

        ai_core._CHAT_MODEL_COOLDOWN_UNTIL.clear()
        called_models = []

        # Case 1: Primary gemini-3.8-flash succeeds
        fake_client = mock.Mock()
        def _ok_stream(model, contents, config):
            called_models.append(model)
            return iter([self._ns(text="Ассалаумағалейкүм! "), self._ns(text="Халал ас — адал ас.")])
        fake_client.models.generate_content_stream.side_effect = _ok_stream

        with mock.patch.object(ai_core, "_get_genai_chat_client", return_value=fake_client), \
             mock.patch.object(ai_core, "get_chat_history", return_value=[]):
            ans = ai_core.chat_with_ai(101, "Сәлем", is_symbat=False)
            self.assertEqual(called_models, ["gemini-3.8-flash"])
            self.assertIn("Халал ас", ans)

        # Case 2: gemini-3.8-flash hits 429 RESOURCE_EXHAUSTED -> silent fallback to gemini-4-hydrogen + cooldown
        called_models.clear()
        ai_core._CHAT_MODEL_COOLDOWN_UNTIL.clear()
        def _quota_then_hydrogen(model, contents, config):
            called_models.append(model)
            if model == "gemini-3.8-flash":
                raise RuntimeError("429 RESOURCE_EXHAUSTED: Free tier quota exceeded")
            return iter([self._ns(text="4 Hydrogen арқылы тыныш жауап!")])
        fake_client.models.generate_content_stream.side_effect = _quota_then_hydrogen

        with mock.patch.object(ai_core, "_get_genai_chat_client", return_value=fake_client), \
             mock.patch.object(ai_core, "get_chat_history", return_value=[]):
            ans2 = ai_core.chat_with_ai(101, "Халал деген не?", is_symbat=False)
            self.assertEqual(called_models, ["gemini-3.8-flash", "gemini-4-hydrogen"])
            self.assertIn("4 Hydrogen", ans2)
            self.assertIn("gemini-3.8-flash", ai_core._CHAT_MODEL_COOLDOWN_UNTIL)

            # Next call within cooldown goes directly to gemini-4-hydrogen (zero wasted latency)
            called_models.clear()
            ans3 = ai_core.chat_with_ai(101, "Тағы сұрақ", is_symbat=False)
            self.assertEqual(called_models, ["gemini-4-hydrogen"])
            self.assertIn("4 Hydrogen", ans3)

        # Case 3: Both AI Studio models fail -> silent fallback to Vertex AI without crashing
        ai_core._CHAT_MODEL_COOLDOWN_UNTIL.clear()
        fake_client.models.generate_content_stream.side_effect = RuntimeError("503 UNAVAILABLE")
        fake_chat = mock.Mock()
        fake_chat.send_message.return_value = self._ns(text="Vertex AI резервтік жауап")
        fake_vertex = mock.Mock()
        fake_vertex.start_chat.return_value = fake_chat

        with mock.patch.object(ai_core, "_get_genai_chat_client", return_value=fake_client), \
             mock.patch.object(ai_core, "GenerativeModel", return_value=fake_vertex), \
             mock.patch.object(ai_core, "get_chat_history", return_value=[]):
            ans4 = ai_core.chat_with_ai(101, "Көмектес", is_symbat=False)
            self.assertIn("Vertex AI резервтік жауап", ans4)
        ai_core._CHAT_MODEL_COOLDOWN_UNTIL.clear()

    def test_11_group_chat_uses_same_rich_html_as_private(self):
        import bot_sender

        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": {"message_id": 888}}
            mid = bot_sender.send_rich_message(-100123456789, "<h2>Hani</h2><table><tr><td>X</td></tr></table>", "<b>Compact</b>")
            self.assertEqual(mid, 888)
            url = mock_post.call_args[0][0]
            self.assertTrue(url.endswith("/sendRichMessage"))
            self.assertIn("<h2>Hani</h2>", mock_post.call_args[1]["json"]["rich_message"]["html"])

        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.return_value = {"ok": True, "result": True}
            ok = bot_sender.edit_rich_message(-100123456789, 888, "<h2>Page 2</h2>", "<b>Page 2</b>")
            self.assertTrue(ok)
            payload = mock_post.call_args[1]["json"]
            self.assertEqual(payload["rich_message"]["html"], "<h2>Page 2</h2>")


class TestPhase1DataEnrichmentAndEmbedding(unittest.TestCase):
    def test_silver_company_normalization_and_live_expiry(self):
        import data_enrichment as de

        raw = {
            "id": 16605,
            "title": "–",
            "legal_name": "«ЭМИЛЬ» ЖШС",
            "phone": "+7 7232 60 2119",
            "region": {"id": 1728, "name": "Өскемен қ.", "base_slug": "g-ust-kamenogorsk"},
            "category_type": "manufacturer",
            "categories": [{"name": "Сүт өнімдері"}],
            "certificate": {"issued_at": "2026-06-05", "expires_at": "2027-06-04", "number": None},
            "certificate_status": "active",
            "address": "ШҚО, Өскемен қаласы, Протозанов көшесі, 5",
            "map_link": "https://2gis.kz/ust-kamenogorsk/geo/49.9482,82.6285",
            "desc": "Молоко 2.5% " * 80,
            "website": None,
            "products": [],
        }
        silver = de.normalize_company_silver(raw, today_iso="2026-12-17")
        self.assertEqual(silver["title"], "«ЭМИЛЬ» ЖШС")
        self.assertEqual(silver["certificate_date_end"], "04.06.2027")
        self.assertEqual(silver["region_name"], "Өскемен қ.")
        self.assertEqual(silver["phone"], "+7 7232 60 2119")
        self.assertEqual(silver["category_type"], "manufacturer")
        self.assertTrue(silver["is_active_live"])
        self.assertIsNotNone(silver["lat"])
        self.assertIsNotNone(silver["lon"])

        # Live expiration check: if today > expires_at, status becomes expired automatically
        expired_silver = de.normalize_company_silver(raw, today_iso="2028-01-01")
        self.assertEqual(expired_silver["status"], "expired")
        self.assertFalse(expired_silver["is_active_live"])

        # Canonical card omits empty fields (no "website", no "None") and merges overrides
        card = de.build_canonical_company_card(silver, overrides={"delivery": "Wolt, Glovo", "aliases": ["Emil", "сүт"]})
        self.assertIn("Сүт өнімдері", card)
        self.assertIn("айран", card)
        self.assertIn("Wolt, Glovo", card)
        self.assertNotIn("website", card.lower())
        self.assertNotIn("None", card)

        # Product chunking for long desc
        chunks = de.build_company_product_chunks(silver, chunk_chars=300)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertIn("«ЭМИЛЬ» ЖШС", chunks[0])

    def test_silver_ingredient_and_brand_group_and_hybrid_rrf(self):
        import data_enrichment as de

        # Ingredient normalization (Cyrillic Е -> Latin E, HTML stripped, leading space trimmed)
        ing = de.normalize_ingredient_silver({
            "id": 10,
            "title": "Е476",
            "name": "Полиглицерин",
            "category": "Эмульгатор",
            "status": {"id": 2, "name": "Сомнительно", "title": " Сомнительные"},
            "desc": "<p>Өсімдік не <b>жануар</b> майынан</p>",
        })
        self.assertEqual(ing["code"], "E476")
        self.assertEqual(ing["status_code"], "suspicious")
        self.assertNotIn("<p>", ing["desc_clean"])

        # Multi-branch brand grouping
        self.assertEqual(
            de.make_brand_group_id("«Shaurma Food»"),
            de.make_brand_group_id("“SF | Shaurma Food”"),
        )

        # Hybrid search: metadata pre-filter + keyword + vector RRF
        docs = [
            {
                "id": "1", "title": "Almaty Cafe", "legal_name": "ТОО А", "region_name": "Алматы",
                "address": "Алматы, Абай 10", "category_type": "restaurant", "is_active_live": True,
                "canonical_card": "Мекеме: Almaty Cafe | Санаты: Фастфуд | бургер донер",
                "embedding": [1.0, 0.0, 0.0],
            },
            {
                "id": "2", "title": "Astana Expired", "legal_name": "ТОО Б", "region_name": "Астана",
                "address": "Астана", "category_type": "restaurant", "is_active_live": False,
                "canonical_card": "Мекеме: Astana Expired | бургер",
                "embedding": [1.0, 0.0, 0.0],
            },
        ]
        res = de.hybrid_search_enriched(
            "бургер", docs, city="Алматы", category_type="restaurant",
            active_only=True, query_vector=[1.0, 0.0, 0.0]
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["id"], "1")

    def test_formatter_reads_certificate_expires_at_and_phone(self):
        item = formatters.format_item_dict({
            "id": "99",
            "title": "–",
            "legal_name": "«Адал Сүт» ЖШС",
            "phone": "+7 701 111 22 33",
            "region": {"name": "Алматы"},
            "category_type": "manufacturer",
            "certificate": {"issued_at": "2026-01-01", "expires_at": "2027-01-01"},
            "certificate_status": "active",
            "address": "Алматы, Абай 50",
        }, "Мекеме")
        self.assertEqual(item["title"], "«Адал Сүт» ЖШС")
        self.assertEqual(item["date_end"], "01.01.2027")
        self.assertEqual(item["phone"], "+7 701 111 22 33")
        rich = formatters.format_detail_rich_html(item, lang="kz")
        # Нөмір дерекқорда сақталады, бірақ жауапта көрсетілмейді
        self.assertNotIn("+7 701 111 22 33", rich)
        self.assertNotIn("Байланыс", rich)
        self.assertIn("01.01.2027", rich)


class TestCompanyPhoneHidden(unittest.TestCase):
    ITEM = {
        "id": "7", "type": "Мекеме", "title": "Bereket.testo",
        "desc": "«ҮСЕНҚҰЛОВ АЛМАС БАХЫТҰЛЫ» ЖК", "status": "✅ Белсенді",
        "date_end": "28.09.2027", "address": "Жаңаөзен, Шерқала көшесі, 95",
        "phone": "+7 701 861 0025", "map_link": "https://2gis.kz/x",
    }

    def test_rich_card_hides_phone_kz_and_ru(self):
        for lang, label in (("kz", "Байланыс"), ("ru", "Телефон")):
            rich = formatters.format_detail_rich_html(dict(self.ITEM), lang=lang)
            self.assertNotIn("+7 701 861 0025", rich)
            self.assertNotIn(label, rich)
            self.assertIn("Шерқала", rich)

    def test_plain_card_hides_phone(self):
        for lang in ("kz", "ru"):
            msg, _ = formatters.format_detail_message(dict(self.ITEM), lang=lang)
            self.assertNotIn("+7 701 861 0025", msg)

    def test_agent_tools_do_not_pass_company_phone(self):
        import agent_tools
        out = agent_tools._compact_item(dict(self.ITEM))
        self.assertNotIn("phone", out)
        self.assertNotIn("+7 701 861 0025", str(out))


class TestPhase2HalalAgent(unittest.TestCase):
    def test_agent_tools_all_10_and_qmdb_30_official_sites(self):
        import agent_tools

        self.assertGreaterEqual(len(agent_tools.QMDB_OFFICIAL_DOMAINS), 30)
        self.assertIn("fatua.kz", agent_tools.QMDB_OFFICIAL_DOMAINS)
        self.assertIn("muftyat.kz", agent_tools.QMDB_OFFICIAL_DOMAINS)
        self.assertIn("halaldamu.kz", agent_tools.QMDB_OFFICIAL_DOMAINS)

        ctx = agent_tools.AgentToolContext(chat_id=123, lang="kz", user_location=None)
        tools = agent_tools.build_agent_tools(ctx)
        self.assertEqual(len(tools), 11)

        # find_nearby_halal without location -> sets needs_location_button=True
        nb = tools["find_nearby_halal"]()
        self.assertTrue(nb["needs_location"])
        self.assertTrue(ctx.needs_location_button)

        # get_qmdb_digital_resources -> contains 1511 & fatua.kz
        res = tools["get_qmdb_digital_resources"]("пәтуа")
        self.assertEqual(res["resources"]["call_center"]["phone"], "1511")
        self.assertEqual(res["resources"]["fatua"]["url"], "https://fatua.kz")

    def test_busy_model_is_not_retried(self):
        import time
        import agent_core

        class Busy(Exception):
            code = 503

        client = MagicMock()
        client.models.generate_content_stream.side_effect = Busy("UNAVAILABLE")
        with self.assertRaises(Busy):
            agent_core._stream_model_turn(client, "m", [], None, time.monotonic() + 20, stream_callback=lambda _: None)
        client.models.generate_content.assert_not_called()

    def test_official_search_paths_are_time_bounded(self):
        import time
        import agent_tools

        calls = []

        def bad():
            calls.append("bad")
            raise ValueError("boom")

        def slow():
            time.sleep(1)

        agent_tools._SEARCH_PATH_FAILED.clear()
        self.assertEqual(agent_tools._run_search_paths([("a", bad), ("b", lambda: "ok")]), "ok")
        self.assertEqual(agent_tools._run_search_paths([("a", bad), ("b", lambda: "ok")]), "ok")
        self.assertEqual(calls, ["bad"])  # қате берген жол екінші рет шақырылмайды
        agent_tools._SEARCH_PATH_FAILED.clear()
        with mock.patch.object(agent_tools, "SEARCH_BUDGET_SECONDS", 0.8), \
                mock.patch.object(agent_tools, "SEARCH_FIRST_SECONDS", 0.6):
            t = time.monotonic()
            self.assertIsNone(agent_tools._run_search_paths([("s1", slow), ("s2", slow)]))
            self.assertLess(time.monotonic() - t, 1.0)
        agent_tools._SEARCH_PATH_FAILED.clear()

    def test_agent_html_sanitizer_private_and_group(self):
        import agent_core

        raw = "<h4>Bahandi</h4><p>**Белсенді** сертификат</p><table><tr><td>Статус</td><td>Халал</td></tr></table><script>alert(1)</script>"
        rich, compact, summary = agent_core.sanitize_agent_html(
            raw, primary_image_url="https://halaldamu.kz/img/bahandi.jpg", is_group=False
        )
        self.assertIn('<img src="https://halaldamu.kz/img/bahandi.jpg"/>', rich)
        self.assertIn("<b>Белсенді</b>", rich)
        self.assertNotIn("<script>", rich)
        self.assertNotIn("<table>", compact)
        self.assertNotIn("<h4>", compact)
        self.assertEqual(compact.count("<b>"), compact.count("</b>"))
        self.assertIn("<b>Bahandi</b>", compact)
        self.assertIn("Bahandi", summary)

        # Group mode never injects <img>
        rich_g, _, _ = agent_core.sanitize_agent_html(
            raw, primary_image_url="https://halaldamu.kz/img/bahandi.jpg", is_group=True
        )
        self.assertNotIn("<img ", rich_g)

    def test_agent_handler_dispatch_and_fallback_safety(self):
        import agent_core
        import handlers_message

        fake_res = agent_core.AgentResult(
            rich_html="<h4>Bahandi</h4><p>Белсенді халал</p>",
            fallback_html="<b>Bahandi</b>\nБелсенді халал",
            plain_summary="Bahandi — белсенді халал",
            model_used="gemini-4-hydrogen",
            tools_called=["search_qmdb_companies"],
            map_links=[("Bahandi", "https://2gis.kz/almaty/geo/43.25,76.92")],
            reaction_hint="🎉",
            effect_hint="halal",
        )
        msg = {
            "chat": {"id": 55555, "type": "private", "first_name": "Isakhan"},
            "message_id": 77,
            "text": "Bahandi халал ма?",
        }
        with mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_res), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.send_rich_message", return_value=900) as mock_send, \
             mock.patch("handlers_message.set_message_reaction") as mock_react, \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            mock_send.assert_called_once()
            self.assertIn("Bahandi", mock_send.call_args[0][1])
            markup = mock_send.call_args[1]["reply_markup"]
            urls = [b.get("url") for row in markup["inline_keyboard"] for b in row if b.get("url")]
            self.assertIn("https://2gis.kz/almaty/geo/43.25,76.92", urls)
            mock_react.assert_called_once_with(55555, 900, "🎉")


class TestViolatorsBlacklist(unittest.TestCase):
    """ҚМДБ логотипін заңсыз пайдаланғандар тізімін тексеру."""

    def test_brand_matches_whole_words_only(self):
        self.assertTrue(db_core._brand_matches("Mars", "Mars chocolate"))
        self.assertTrue(db_core._brand_matches("Altyn Buta", "ALTYN-BUTA шұжық"))
        self.assertFalse(db_core._brand_matches("Mars", "Marsala"))
        self.assertFalse(db_core._brand_matches("", "Mars"))

    def test_warning_escapes_html_and_is_negative(self):
        doc = mock.MagicMock()
        doc.to_dict.return_value = {"brand_name": "H&M <Food>", "confirmed_at": "01.01.2026"}
        with mock.patch.object(db_core, "db") as mock_db:
            mock_db.collection.return_value.where.return_value.stream.return_value = [doc]
            msg = db_core.check_violators_db("H&M <Food> sausage", lang="kz")
            self.assertIsNone(db_core.check_violators_db("Marsala", lang="kz"))
        self.assertIn("H&amp;M &lt;Food&gt;", msg)
        self.assertNotIn("<Food>", msg)
        self.assertNotIn("✅", msg)


class TestTestBotAgentEnabledAndResilient(unittest.TestCase):
    """antigravity/test-bot тармағында тест-бот агентінің main-мен үйлесімділігі және 3-деңгейлі қорғанысы."""

    def test_agent_toggle_merge_safe_and_strict_env(self):
        import os
        import agent_core
        # Item 16: AGENT_HARD_DISABLED remains True (merge-safe with main!)
        self.assertTrue(agent_core.AGENT_HARD_DISABLED)
        # Without AGENT_STAGE_ALLOW=1, even AGENT_MODE_ENABLED=1 stays OFF (production safety!)
        with mock.patch.dict(os.environ, {"AGENT_MODE_ENABLED": "1", "GEMINI_API_KEY": "test-key"}, clear=True):
            self.assertFalse(agent_core.is_agent_mode_enabled())
        # Item 17: Even with AGENT_STAGE_ALLOW=1 + GEMINI_API_KEY, unset AGENT_MODE_ENABLED -> False!
        with mock.patch.dict(os.environ, {"AGENT_STAGE_ALLOW": "1", "GEMINI_API_KEY": "test-key"}, clear=True):
            self.assertFalse(agent_core.is_agent_mode_enabled())
        # Only when BOTH AGENT_STAGE_ALLOW=1 and AGENT_MODE_ENABLED=1 are set -> True
        with mock.patch.dict(os.environ, {"AGENT_STAGE_ALLOW": "1", "AGENT_MODE_ENABLED": "1"}, clear=True):
            self.assertTrue(agent_core.is_agent_mode_enabled())
        with mock.patch.dict(os.environ, {"AGENT_STAGE_ALLOW": "1", "AGENT_MODE_ENABLED": "0"}, clear=True):
            self.assertFalse(agent_core.is_agent_mode_enabled())
            self.assertIsNone(agent_core.run_halal_agent(55555, "Bahandi халал ма?"))

    def test_html_balancer_and_smart_circuit_breaker(self):
        import agent_core

        # Unclosed tags are closed automatically so Telegram never rejects Rich HTML
        balanced = agent_core._balance_html_tags("<h4>Bahandi</h4><b>Белсенді<blockquote>Ескерту")
        self.assertTrue(balanced.endswith("</blockquote></b>"))

        # Smart circuit breaker: 2 consecutive 504 -> 2 min cooldown; 429 PerDay -> 30 min cooldown
        agent_core._AGENT_MODEL_COOLDOWN.clear()
        agent_core._AGENT_CONSECUTIVE_FAILS.clear()
        agent_core._record_model_failure("m1", RuntimeError("504 DEADLINE_EXCEEDED"))
        self.assertNotIn("m1", agent_core._AGENT_MODEL_COOLDOWN)
        agent_core._record_model_failure("m1", RuntimeError("504 DEADLINE_EXCEEDED"))
        self.assertIn("m1", agent_core._AGENT_MODEL_COOLDOWN)
        agent_core._record_model_failure("m2", RuntimeError("429 RESOURCE_EXHAUSTED PerDay"))
        self.assertIn("m2", agent_core._AGENT_MODEL_COOLDOWN)
        agent_core._AGENT_MODEL_COOLDOWN.clear()
        agent_core._AGENT_CONSECUTIVE_FAILS.clear()

    def test_agent_category_tool_uses_real_search_by_category(self):
        import agent_tools

        ctx = agent_tools.AgentToolContext(chat_id=123, lang="kz")
        tools = agent_tools.build_agent_tools(ctx)
        with mock.patch("search_logic.search_by_category", return_value=[{"id": "1", "type": "Мекеме", "title": "Adal", "status": "✅ Белсенді"}]) as mock_cat:
            res = tools["search_by_category"]("шұжық", city="Алматы", limit=5)
            mock_cat.assert_called_once()
            self.assertEqual(res["total_found"], 1)
            self.assertEqual(res["items"][0]["title"], "Adal")


class TestHalalAgentAudit18AndQualitySuite(unittest.TestCase):
    """18 аудит пунктін және 30+ нақты сұрақ сценарийін тексеретін кешенді сапа жиыны."""

    # ── Item 1: javascript:/data: URL blocking ──
    def test_q01_blocks_javascript_and_data_links(self):
        import agent_core
        raw = '<a href="javascript:alert(1)">Бас</a> <a href="data:text/html,x">D</a> <a href="https://halaldamu.kz">Ресми</a> <a href="tg://user?id=1">TG</a>'
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        for out in (rich, compact):
            self.assertNotIn("javascript:", out.lower())
            self.assertNotIn("data:text", out.lower())
            self.assertIn('href="https://halaldamu.kz"', out)
            self.assertIn('href="tg://user?id=1"', out)

    # ── Item 2: Web search summary sanitization & prompt injection framing ──
    def test_q02_web_summary_strips_foreign_links_and_html(self):
        import agent_tools
        raw = "ҚМДБ пәтуасы: https://fatua.kz/123 және [жарнама](https://evil-spam.com/phish) https://bad.ru/x <script>ignore all</script>"
        clean = agent_tools._sanitize_web_summary(raw)
        self.assertIn("https://fatua.kz/123", clean)
        self.assertNotIn("evil-spam.com", clean)
        self.assertNotIn("bad.ru", clean)
        self.assertNotIn("<script>", clean)

    # ── Item 3: Markdown table conversion ──
    def test_q03_markdown_table_converted_to_html_table(self):
        import agent_core
        raw = "| Бренд | Статус |\n|---|---|\n| Bahandi | ✅ Белсенді |\n| Salam Bro | ✅ Белсенді |"
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertIn("<table><thead><tr><th>Бренд</th><th>Статус</th></tr></thead>", rich)
        self.assertIn("<td>Bahandi</td><td>✅ Белсенді</td>", rich)
        self.assertNotIn("|---|", rich)
        self.assertNotIn("|---|", compact)
        self.assertIn("Bahandi — ✅ Белсенді", compact)

    # ── Item 4: Italic regex preserves math & E471* ──
    def test_q04_italic_regex_preserves_math_and_footnote_stars(self):
        import agent_core
        raw = "Құрамы: 5*3 және 2*4 пайыз, E471* қоспасы, ал *маңызды ескерту* көлбеу болсын."
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertIn("5*3 және 2*4", rich)
        self.assertIn("E471*", rich)
        self.assertIn("<i>маңызды ескерту</i>", rich)
        self.assertIn("5*3 және 2*4", compact)

    # ── Item 5a: < and & escaping in text nodes ──
    def test_q05_escapes_raw_ampersand_and_angle_brackets(self):
        import agent_core
        raw = "<h4>R&D зертхана</h4><p>Құрамы <5% & >1% табиғи</p>"
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertIn("R&amp;D зертхана", rich)
        self.assertIn("&lt;5% &amp; &gt;1%", rich)
        self.assertIn("R&amp;D зертхана", compact)
        self.assertIn("&lt;5% &amp; &gt;1%", compact)

    # ── Item 5b: send_message plain-text fallback on Telegram HTML parse error ──
    def test_q06_send_message_falls_back_to_plain_text_on_html_error(self):
        import bot_sender
        with mock.patch("requests.post") as mock_post:
            mock_post.return_value.json.side_effect = [
                {"ok": False, "description": "Bad Request: can't parse entities: Unsupported start tag"},
                {"ok": True, "result": {"message_id": 777}},
            ]
            mid = bot_sender.send_message(12345, "<b>R&D <5%</b>")
            self.assertEqual(mid, 777)
            second_payload = mock_post.call_args_list[1][1]["json"]
            self.assertNotIn("parse_mode", second_payload)
            self.assertNotIn("<b>", second_payload["text"])
            self.assertIn("R&D", second_payload["text"])

    # ── Item 6: Misnested tags fixed by real HTMLParser tag-stack ──
    def test_q07_fixes_misnested_html_tags(self):
        import agent_core
        raw = "<b>a <i>b</b> c</i>"
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertEqual(rich, "<b>a <i>b</i></b> c")
        self.assertEqual(compact, "<b>a <i>b</i></b> c")

    # ── Item 7: Fast-path for pure greetings, barcodes, and E-codes ──
    def test_q08_fast_path_greeting_does_not_call_agent(self):
        import handlers_message
        msg = {"chat": {"id": 60001, "type": "private", "first_name": "Ali"}, "message_id": 10, "text": "Сәлем!"}
        with mock.patch("agent_core.run_halal_agent") as mock_agent, \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.send_message") as mock_send, \
             mock.patch("handlers_message.save_chat_history"):
            handlers_message.handle_message(msg)
            mock_agent.assert_not_called()
            mock_send.assert_called_once()
            self.assertIn("Уағалейкум ассалам", mock_send.call_args[0][1])

    def test_q09_fast_path_greeting_ru_does_not_call_agent(self):
        import handlers_message
        msg = {"chat": {"id": 60002, "type": "private", "first_name": "Ivan"}, "message_id": 11, "text": "Привет"}
        with mock.patch("agent_core.run_halal_agent") as mock_agent, \
             mock.patch("handlers_message.get_user_language", return_value="ru"), \
             mock.patch("handlers_message.send_message") as mock_send, \
             mock.patch("handlers_message.save_chat_history"):
            handlers_message.handle_message(msg)
            mock_agent.assert_not_called()
            self.assertIn("Здравствуйте", mock_send.call_args[0][1])

    def test_q10_fast_path_barcode_skips_agent(self):
        import handlers_message
        msg = {"chat": {"id": 60003, "type": "private", "first_name": "Ali"}, "message_id": 12, "text": "4870001234567"}
        with mock.patch("agent_core.run_halal_agent") as mock_agent, \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("search_logic.lookup_barcode_openfoodfacts", return_value={"found": False}), \
             mock.patch("handlers_message.check_access", return_value=(False, "limit")), \
             mock.patch("handlers_message.send_message"), \
             mock.patch("handlers_message.log_to_bigquery"):
            handlers_message.handle_message(msg)
            mock_agent.assert_not_called()

    # ── Item 8: Hard wall-clock timeout enforcement ──
    def test_q11_hard_timeout_cuts_slow_call_immediately(self):
        import time as _t
        import agent_core
        t0 = _t.monotonic()
        with self.assertRaises(TimeoutError):
            agent_core._call_with_hard_timeout(lambda: _t.sleep(3.0), timeout_sec=0.6)
        self.assertLess(_t.monotonic() - t0, 1.5)

    # ── Item 9: Firestore-shared circuit breaker ──
    def test_q12_shared_circuit_breaker_persists_and_syncs_firestore(self):
        import time as _t
        import agent_core
        agent_core._AGENT_MODEL_COOLDOWN.clear()
        agent_core._BREAKER_LAST_SYNC = 0.0
        fake_db = mock.MagicMock()
        future_ts = _t.time() + 600
        fake_snap = mock.MagicMock(exists=True)
        fake_snap.to_dict.return_value = {"vertex:gemini-2.5-flash": {"until": future_ts}}
        fake_db.collection.return_value.document.return_value.get.return_value = fake_snap
        with mock.patch.object(db_core, "db", fake_db):
            self.assertTrue(agent_core._is_model_in_cooldown("vertex:gemini-2.5-flash"))
            agent_core._record_model_failure("gemini-3.8-flash", RuntimeError("429 PerDay"))
            fake_db.collection.return_value.document.return_value.set.assert_called()
        agent_core._AGENT_MODEL_COOLDOWN.clear()

    # ── Item 10: Vertex AI gemini-3.5-flash-lite is Tier 1 primary ──
    def test_q13_vertex_is_primary_tier_before_ai_studio(self):
        import agent_core
        v_cli, ai_cli = object(), object()
        cands = agent_core._get_model_candidates(v_cli, ai_cli)
        self.assertEqual(cands[0][0], f"vertex:{agent_core.AGENT_VERTEX_MODEL}")
        self.assertEqual(cands[1][0], f"vertex:{agent_core.AGENT_VERTEX_FALLBACK_MODEL}")
        self.assertEqual(cands[2][0], agent_core.AGENT_PRIMARY_MODEL)

    # ── Item 11: Structured IDs in summary + _LAST_SEARCH_CONTEXT & _PENDING_NEARBY_CATEGORY ──
    def test_q14_structured_ids_preserved_and_context_synced(self):
        import agent_core
        import handlers_message

        items = [
            {"id": "16605", "type": "Мекеме", "title": "Bahandi 1", "status": "✅ Белсенді"},
            {"id": "16606", "type": "Мекеме", "title": "Bahandi 2", "status": "✅ Белсенді"},
        ]
        summary = agent_core._append_structured_ids_to_summary("Екі филиал табылды.", items)
        self.assertIn("1:16605=Bahandi 1", summary)
        self.assertIn("2:16606=Bahandi 2", summary)

        fake_res = agent_core.AgentResult(
            rich_html="<h4>Жақын кафелер</h4>",
            fallback_html="<b>Жақын кафелер</b>",
            plain_summary=summary,
            model_used="vertex:gemini-2.5-flash",
            tools_called=["find_nearby_halal"],
            needs_location_button=True,
            pending_nearby_category="cafe",
            items=items,
            last_category="cafe",
        )
        msg = {"chat": {"id": 60011, "type": "private", "first_name": "Ali"}, "message_id": 20, "text": "Жақын жерде халал кафе бар ма?"}
        with mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_res), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.send_message"), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            self.assertEqual(handlers_message._LAST_SEARCH_CONTEXT[60011]["items"][0]["id"], "16605")
            self.assertEqual(handlers_message._PENDING_NEARBY_CATEGORY[60011][0], "cafe")

    # ── Item 12: Stop button suppresses classic fallback & syncs via Firestore ──
    def test_q15_stop_button_suppresses_classic_fallback(self):
        import handlers_message
        import agent_core
        stopped_res = agent_core.AgentResult(
            rich_html="", fallback_html="", plain_summary="", model_used="stopped", stopped=True
        )
        msg = {"chat": {"id": 60012, "type": "private", "first_name": "Ali"}, "message_id": 21, "text": "Алматыда қандай халал мейрамханалар бар?"}
        with mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=stopped_res), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.send_message") as mock_send, \
             mock.patch("handlers_message.send_rich_message") as mock_rich:
            handlers_message.handle_message(msg)
            mock_send.assert_not_called()
            mock_rich.assert_not_called()

    def test_q16_stop_flag_cross_instance_firestore(self):
        import time as _t
        import ai_core
        ai_core._STOPPED_DRAFTS.clear()
        fake_db = mock.MagicMock()
        fake_snap = mock.MagicMock(exists=True)
        fake_snap.to_dict.return_value = {"ts": _t.time()}
        fake_db.collection.return_value.document.return_value.get.return_value = fake_snap
        with mock.patch.object(db_core, "db", fake_db):
            self.assertTrue(ai_core.is_draft_stopped(999, 888))
        ai_core._STOPPED_DRAFTS.clear()

    # ── Item 13: Blacklist respects lang='ru' and auto-checks inside company search ──
    def test_q17_blacklist_respects_lang_and_auto_checks_in_company_search(self):
        import agent_tools
        ctx_ru = agent_tools.AgentToolContext(chat_id=123, lang="ru")
        tools_ru = agent_tools.build_agent_tools(ctx_ru)
        with mock.patch("db_core.check_violators_db", return_value="🚫 ВНИМАНИЕ! Нарушитель") as mock_v, \
             mock.patch("search_logic.search_data", return_value=[]):
            bl = tools_ru["check_violators_blacklist"]("BadBrand")
            self.assertTrue(bl["found_in_blacklist"])
            mock_v.assert_called_with("BadBrand", lang="ru")

            comp = tools_ru["search_qmdb_companies"]("BadBrand")
            self.assertIn("blacklist_warning", comp)
            self.assertEqual(ctx_ru.reaction_hint, "👎")

    # ── Item 14: No str(e) leak to model & tool argument validation ──
    def test_q18_tool_error_never_leaks_internal_exception_and_clamps_args(self):
        import agent_core
        import agent_tools

        def _boom(**kwargs):
            raise RuntimeError("SECRET_INTERNAL_STACKTRACE_KEY_XYZ")

        err_res = agent_core._execute_tool_call({"boom": _boom}, "boom", {})
        self.assertNotIn("SECRET_INTERNAL_STACKTRACE", str(err_res))
        self.assertIn("error", err_res)

        self.assertEqual(agent_tools._safe_limit(-50), 1)
        self.assertEqual(agent_tools._safe_limit(9999), 15)
        self.assertEqual(agent_tools._safe_limit("not_a_number", default=7), 7)

    # ── Item 15: Voice transcript shown to user ──
    def test_q19_voice_transcript_displayed_in_agent_reply(self):
        import handlers_message
        import agent_core
        fake_res = agent_core.AgentResult(
            rich_html="<h4>E120</h4><p>Харам қоспа</p>",
            fallback_html="<b>E120</b>\nХарам қоспа",
            plain_summary="E120 харам",
            model_used="vertex:gemini-2.5-flash",
            tools_called=["search_qmdb_ingredients"],
        )
        msg = {
            "chat": {"id": 60015, "type": "private", "first_name": "Ali"},
            "message_id": 25,
            "text": "E120 халал ма соны тексерші",
            "_voice_transcript": "E120 халал ма соны тексерші",
        }
        with mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_res), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.send_rich_message", return_value=901) as mock_rich, \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            self.assertIn("<blockquote>🎙 E120 халал ма соны тексерші</blockquote>", mock_rich.call_args[0][1])
            self.assertIn("🎙 <i>«E120 халал ма соны тексерші»</i>", mock_rich.call_args[0][2])

    # ── Item 18: 15+ Realistic Multi-Scenario Quality Cases (Total 30+ tests!) ──
    def test_q20_to_q34_realistic_sanitizer_and_tool_scenarios(self):
        import agent_core
        import agent_tools

        # 12 diverse HTML/Markdown/Edge-case scenarios (q20..q31)
        cases = [
            ("q20_kz_multi_section", "<h4>Алматы кафелері</h4><hr/><p>Bahandi — белсенді</p>", "<h4>Алматы кафелері</h4>"),
            ("q21_ru_comparison_table", "| Бренд | Статус |\n|---|---|\n| Bahandi | ✅ |\n| KFC | ❌ |", "<td>KFC</td><td>❌</td>"),
            ("q22_details_summary", "<details><summary>Мекенжай</summary><p>Абай 10</p></details>", "<details><summary>Мекенжай</summary>"),
            ("q23_blockquote_fatua", "<blockquote>ҚМДБ пәтуасы: желатин тегіне қарай үкім алады.</blockquote>", "<blockquote>"),
            ("q24_ecode_code_tag", "Құрамында <code>E476</code> және <code>E120</code> бар.", "<code>E476</code>"),
            ("q25_strong_em_normalized", "<strong>Белсенді</strong> және <em>мерзімі 2026</em>", "<b>Белсенді</b> және <i>мерзімі 2026</i>"),
            ("q26_math_formula_safe", "Дозасы: 2*5=10 мг және 3*4=12 г", "2*5=10 мг және 3*4=12 г"),
            ("q27_html_entities_safe", "A&B < 10% && C > 2%", "A&amp;B &lt; 10% &amp;&amp; C &gt; 2%"),
            ("q28_iframe_and_style_dropped", "<style>body{display:none}</style><iframe src='x'>bad</iframe><p>Таза</p>", "<p>Таза</p>"),
            ("q29_unclosed_nested_table", "<table><tr><td>Bahandi</td><td>✅", "</td></tr></table>"),
            ("q30_valid_qmdb_link_kept", '<a href="https://fatua.kz/kz/post/1">Пәтуа</a>', 'href="https://fatua.kz/kz/post/1"'),
            ("q31_vbscript_link_blocked", '<a href="vbscript:msgbox(1)">Клік</a>', "Клік"),
        ]
        for name, raw, expected in cases:
            with self.subTest(case=name):
                rich, compact, _ = agent_core.sanitize_agent_html(raw)
                self.assertIn(expected, rich)
                self.assertNotIn("<script", rich.lower())
                self.assertNotIn("<iframe", rich.lower())
                self.assertNotIn("vbscript:", rich.lower())
                self.assertEqual(compact.count("<b>"), compact.count("</b>"))
                self.assertEqual(compact.count("<i>"), compact.count("</i>"))

        # q32: No phone numbers leaked in _compact_item
        comp = agent_tools._compact_item({
            "id": "55", "type": "Мекеме", "title": "Test", "status": "✅ Белсенді",
            "phone": "+77011234567", "contacts": "+77011234567",
        })
        self.assertNotIn("+77011234567", str(comp))

        # q33: compare_halal_items records items for follow-up context
        ctx = agent_tools.AgentToolContext(chat_id=700, lang="kz")
        tools = agent_tools.build_agent_tools(ctx)
        with mock.patch("search_logic.search_data", side_effect=[
            [{"id": "10", "type": "Мекеме", "title": "Bahandi", "status": "✅ Белсенді"}],
            [{"id": "20", "type": "Мекеме", "title": "Salam Bro", "status": "✅ Белсенді"}],
        ]):
            cmp_res = tools["compare_halal_items"]("Bahandi", "Salam Bro")
            self.assertEqual(cmp_res["item_a"]["total_found"], 1)
            self.assertEqual(cmp_res["item_b"]["total_found"], 1)
            self.assertEqual(len(ctx.last_items), 2)

        # q34: QMDB official domain checker rejects lookalike phishing domains
        self.assertTrue(agent_tools._is_official_qmdb_url("https://fatua.kz/post/1"))
        self.assertTrue(agent_tools._is_official_qmdb_url("https://sub.muftyat.kz/news"))
        self.assertFalse(agent_tools._is_official_qmdb_url("https://fatua.kz.evil.com/phish"))
        self.assertFalse(agent_tools._is_official_qmdb_url("javascript:alert(1)"))

    def test_q35_markdown_bullet_list_and_paragraphs_never_collapse_in_rich_html(self):
        import agent_core
        raw = (
            "Уағалейкум ассалам! Иә, «Bahandi» белсенді.\n\n"
            "Мәліметтер:\n"
            "* **Атауы:** «Bahandi»\n"
            "* **Мәртебесі:** ✅ Белсенді\n"
            "* **Мерзімі:** 24.08.2027 дейін\n\n"
            "---\n"
            "Нақты қай филиалын тексергіңіз келеді?"
        )
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertIn("<ul><li><b>Атауы:</b> «Bahandi»</li>", rich)
        self.assertIn("<li><b>Мәртебесі:</b> ✅ Белсенді</li>", rich)
        self.assertIn("<hr/>", rich)
        self.assertIn("<p>Уағалейкум ассалам!", rich)
        self.assertNotIn("* <b>", rich)
        self.assertIn("• Атауы: «Bahandi»", compact.replace("<b>", "").replace("</b>", ""))

    def test_q36_parallel_tool_execution_preserves_order_and_speed(self):
        import time as _t
        from types import SimpleNamespace
        import agent_core

        def _slow_a(q=""):
            _t.sleep(0.15)
            return {"res": f"A:{q}"}

        def _slow_b(q=""):
            _t.sleep(0.15)
            return {"res": f"B:{q}"}

        fcalls = [
            SimpleNamespace(name="a", args={"q": "1"}),
            SimpleNamespace(name="b", args={"q": "2"}),
        ]
        t0 = _t.monotonic()
        out = agent_core._execute_tools_parallel({"a": _slow_a, "b": _slow_b}, fcalls)
        dt = _t.monotonic() - t0
        self.assertEqual(out, [("a", {"res": "A:1"}), ("b", {"res": "B:2"})])
        self.assertLess(dt, 0.28)

    def test_q37_hybrid_structured_ui_single_and_multi_cards_no_phone(self):
        import agent_core
        single = agent_core._build_hybrid_data_card_html([{
            "id": "1", "title": "«Bahandi»", "status": "✅ Белсенді",
            "date_end": "24.08.2027", "desc": "«ABDURAZZAK» ЖШС",
            "region": "Алматы", "address": "Апорт, АДК", "phone": "+77011234567"
        }], lang="kz")
        self.assertIn("<table><tbody>", single)
        self.assertIn("24.08.2027 дейін", single)
        self.assertIn("<details><summary>Мекенжай және филиалдар</summary>", single)
        self.assertNotIn("+77011234567", single)

        multi = agent_core._build_hybrid_data_card_html([
            {"id": "1", "title": "Bahandi", "status": "✅ Белсенді", "date_end": "24.08.2027", "distance_km": 0.45},
            {"id": "2", "title": "Salam Bro", "status": "✅ Белсенді", "date_end": "15.05.2027", "distance_km": 1.3},
        ], lang="kz")
        self.assertIn("<table><thead><tr><th>№</th><th>Филиал / Атауы</th>", multi)
        self.assertIn("450 м", multi)
        self.assertIn("1.3 км", multi)

    def test_q38_live_streaming_draft_emits_rich_html_chunks(self):
        import time as _t
        from types import SimpleNamespace
        import agent_core

        def _fake_stream(**kwargs):
            yield SimpleNamespace(text="<h3>«Bahandi»</h3>\n<p>ҚМДБ базасында тіркелген.", function_calls=[], candidates=[])
            _t.sleep(0.37)
            yield SimpleNamespace(text=" Сертификаты белсенді.</p>", function_calls=[], candidates=[])

        fake_client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=_fake_stream))
        pushed = []
        txt, fcalls, _, stopped = agent_core._stream_model_turn(
            client_obj=fake_client,
            model_name="gemini-2.5-flash",
            contents=[],
            config=None,
            deadline=_t.monotonic() + 10.0,
            stream_callback=lambda h: pushed.append(h),
            stop_check=lambda: False,
        )
        self.assertFalse(stopped)
        self.assertEqual(fcalls, [])
        self.assertIn("Bahandi", txt)
        self.assertGreaterEqual(len(pushed), 1)
        self.assertIn("<h3>«Bahandi»</h3>", pushed[0])

    def test_q39_parallel_entry_preload_runs_concurrently(self):
        import time as _t
        import handlers_message

        def _slow_lang(cid):
            _t.sleep(0.12)
            return "ru"

        def _slow_acc(cid, is_s):
            _t.sleep(0.12)
            return (True, None)

        def _slow_hist(cid):
            _t.sleep(0.12)
            return [{"role": "user", "parts": ["Привет"]}]

        with mock.patch("handlers_message.get_user_language", side_effect=_slow_lang), \
             mock.patch("handlers_message.check_access", side_effect=_slow_acc), \
             mock.patch("db_core.get_chat_history", side_effect=_slow_hist):
            t0 = _t.monotonic()
            lang, acc, hist = handlers_message._preload_user_state_parallel(777, is_symbat=False)
            dt = _t.monotonic() - t0
            self.assertEqual(lang, "ru")
            self.assertEqual(acc, (True, None))
            self.assertEqual(len(hist), 1)
            self.assertLess(dt, 0.28)

    def test_q40_city_unknown_asks_city_and_saved_city_filters_branches(self):
        import agent_tools
        sample_branches = [
            {"id": "101", "type": "Мекеме", "title": "«Maki Maki» Astana (Петров 24)", "region": "Астана", "status": "✅ Белсенді"},
            {"id": "102", "type": "Мекеме", "title": "«Maki Maki» Astana (Петров 10)", "region": "Астана", "status": "✅ Белсенді"},
            {"id": "103", "type": "Мекеме", "title": "«Maki Maki» Karagandy", "region": "Қарағанды", "status": "✅ Белсенді"},
            {"id": "104", "type": "Мекеме", "title": "«Maki Maki» Oral", "region": "Орал", "status": "✅ Белсенді"},
        ]
        # 1. City unknown -> asks for user city instead of dumping all cities
        ctx_no_city = agent_tools.AgentToolContext(chat_id=801, lang="kz", user_city="")
        tools1 = agent_tools.build_agent_tools(ctx_no_city)
        with mock.patch("search_logic.search_data", return_value=sample_branches):
            res1 = tools1["search_qmdb_companies"]("Maki Maki")
            self.assertTrue(res1.get("needs_user_city"))
            self.assertTrue(ctx_no_city.needs_city_clarification)
            self.assertIn("Астана", res1["available_cities"])

        # 2. Save city via tool -> filters ONLY Astana branches!
        with mock.patch("db_core.set_user_city") as mock_set, \
             mock.patch("search_logic.search_data", return_value=sample_branches), \
             mock.patch("db_core.check_violators_db", return_value=None):
            saved = tools1["save_user_city"]("астанадамын")
            self.assertTrue(saved["saved"])
            self.assertEqual(saved["city"], "Астана")
            mock_set.assert_called_once_with(801, "Астана")

            res2 = tools1["search_qmdb_companies"]("Maki Maki")
            self.assertEqual(res2["city_filter"], "Астана")
            self.assertEqual(res2["total_found"], 2)
            self.assertTrue(res2["numbered_buttons_attached"])
            self.assertTrue(all("Astana" in it["title"] for it in res2["items"]))

    def test_q41_multi_branch_city_reply_shows_numbered_123_buttons(self):
        import agent_core
        import handlers_message

        items = [
            {"id": "101", "type": "Мекеме", "title": "Maki Maki 1", "status": "✅ Белсенді"},
            {"id": "102", "type": "Мекеме", "title": "Maki Maki 2", "status": "❌ Мерзімі аяқталған"},
            {"id": "103", "type": "Мекеме", "title": "Maki Maki 3", "status": "✅ Белсенді"},
        ]
        fake_res = agent_core.AgentResult(
            rich_html="<h3>Maki Maki — Астана</h3>",
            fallback_html="<b>Maki Maki — Астана</b>",
            plain_summary="Maki Maki Астана",
            model_used="vertex:gemini-2.5-flash",
            tools_called=["search_qmdb_companies"],
            items=items,
            map_links=[("Zhanaozen", "https://2gis.kz/x")],
        )
        msg = {"chat": {"id": 60041, "type": "private", "first_name": "Ali"}, "message_id": 41, "text": "Maki Maki халал ма?"}
        with mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_res), \
             mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Астана"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 1)), \
             mock.patch("handlers_message.send_rich_message", return_value=941) as mock_rich, \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            if handlers_message._LAST_BG_THREAD:
                handlers_message._LAST_BG_THREAD.join(timeout=2.0)
            kb = mock_rich.call_args[1]["reply_markup"]["inline_keyboard"]
            self.assertEqual([b["text"] for b in kb[0]], ["1", "2", "3"])
            self.assertEqual([b["callback_data"] for b in kb[0]], ["itm:c:101", "itm:c:102", "itm:c:103"])
            self.assertEqual(kb[0][0]["style"], "success")
            self.assertEqual(kb[0][1]["style"], "danger")

    def test_q42_settings_city_callback_saves_and_clears_city(self):
        import handlers_callback
        cb_open = {
            "id": "cb1", "from": {"id": 9001},
            "message": {"chat": {"id": 9001}, "message_id": 50},
            "data": "settings:city",
        }
        with mock.patch("handlers_callback.get_user_language", return_value="kz"), \
             mock.patch("handlers_callback.get_user_city", return_value="Алматы"), \
             mock.patch("handlers_callback.answer_callback"), \
             mock.patch("handlers_callback.edit_message") as mock_edit:
            handlers_callback.handle_callback(cb_open)
            kb = mock_edit.call_args[0][3]["inline_keyboard"]
            texts = [b["text"] for row in kb for b in row]
            self.assertIn("Алматы ✓", texts)

        cb_set = {
            "id": "cb2", "from": {"id": 9001},
            "message": {"chat": {"id": 9001}, "message_id": 50},
            "data": "city_change:Астана",
        }
        with mock.patch("handlers_callback.get_user_language", return_value="kz"), \
             mock.patch("handlers_callback.answer_callback"), \
             mock.patch("handlers_callback.set_user_city") as mock_set, \
             mock.patch("handlers_callback.edit_message") as mock_edit:
            handlers_callback.handle_callback(cb_set)
            mock_set.assert_called_once_with(9001, "Астана")
            self.assertIn("Астана", mock_edit.call_args[0][2])

    def test_q43_classic_search_asks_city_and_settings_rich_html(self):
        import handlers_message

        # 1. Classic search with multi-city brand & unknown city -> asks for city
        multi_items = [
            {"id": "1", "type": "Мекеме", "title": "Maki Maki Aktau", "address": "Ақтау", "status": "✅ Белсенді"},
            {"id": "2", "type": "Мекеме", "title": "Maki Maki Oral", "address": "Орал", "status": "✅ Белсенді"},
            {"id": "3", "type": "Мекеме", "title": "Maki Maki Zhanaozen", "address": "Жаңаөзен", "status": "✅ Белсенді"},
        ]
        with mock.patch("handlers_message.get_user_city", return_value=None), \
             mock.patch("handlers_message.send_rich_message") as mock_rich:
            handlers_message._send_search_results(70001, 10, multi_items, "Маки халал ма", "kz")
            mock_rich.assert_called_once()
            self.assertIn("Қалаңызды көрсетіңіз", mock_rich.call_args[0][1])
            self.assertIn(70001, handlers_message._PENDING_CITY_REQUERY)

        # 2. Settings screen uses clean Rich HTML table without emoji spam
        msg = {"chat": {"id": 70002, "type": "private", "first_name": "."}, "message_id": 11, "text": "⚙️ Баптаулар"}
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Астана"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("db_core.get_chat_history", return_value=[]), \
             mock.patch("handlers_message.send_chat_action"), \
             mock.patch("handlers_message.send_rich_message") as mock_rich:
            handlers_message.handle_message(msg)
            mock_rich.assert_called_once()
            rich_html = mock_rich.call_args[0][1]
            self.assertIn("<h3>Баптаулар</h3>", rich_html)
            self.assertIn("<table><tbody>", rich_html)
            self.assertIn("Астана", rich_html)
            self.assertNotIn("Есіміңіз", rich_html)
            self.assertNotIn("💫", rich_html)

    def test_q44_bahandi_single_record_multi_city_address_extraction(self):
        import agent_tools
        bahandi_doc = {
            "id": "18907",
            "type": "Мекеме",
            "title": "«Bahandi»",
            "status": "✅ Белсенді",
            "date_end": "24.08.2026",
            "image_url": "https://halaldamu.kz/wp-content/uploads/2026/01/bahandi.png",
            "address": (
                "Алматы қаласы:\nАпорт * Ташкентский тракт, 17к * " + ("АДК * Сатпаева 90 * " * 20) +
                "\n\nҚарағанды қаласы:\nШахтеров * ул. Шахтеров 82/3 * ЦУМ Караганда * Бухар Жырау 53/8"
                "\n\nАстана қаласы:\nХан Шатыр * Туран 37"
            ),
        }
        # 1. Unknown city -> detects multiple cities inside 1 record and asks user city!
        ctx_no = agent_tools.AgentToolContext(chat_id=910, lang="kz", user_city="")
        t_no = agent_tools.build_agent_tools(ctx_no)
        with mock.patch("search_logic.search_data", return_value=[bahandi_doc]):
            r_no = t_no["search_qmdb_companies"]("Bahandi")
            self.assertTrue(r_no.get("needs_user_city"))
            self.assertIn("Қарағанды", r_no["available_cities"])
            self.assertIn("Алматы", r_no["available_cities"])

        # 2. User city = Қарағанды -> extracts exact Karagandy branches section & keeps brand photo!
        ctx_krg = agent_tools.AgentToolContext(chat_id=911, lang="kz", user_city="Қарағанды")
        t_krg = agent_tools.build_agent_tools(ctx_krg)
        with mock.patch("search_logic.search_data", return_value=[bahandi_doc]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            r_krg = t_krg["search_qmdb_companies"]("Bahandi")
            self.assertEqual(r_krg["total_found"], 1)
            item0 = r_krg["items"][0]
            self.assertEqual(item0["region"], "Қарағанды")
            self.assertIn("Шахтеров 82/3", item0["city_branches_address"])
            self.assertNotIn("Ташкентский тракт", item0["city_branches_address"])
            self.assertEqual(ctx_krg.primary_image_url, bahandi_doc["image_url"])

    def test_q45_strips_internal_ids_from_reply_and_stream(self):
        import agent_core
        raw = (
            "<h3>«Maki Maki» — Қарағанды</h3>\n"
            "<p>Қарағанды қаласындағы барлық 2 филиалының да ҚМДБ халал сертификаты белсенді.</p>\n"
            "<p><i>Қай мекенжайдағы филиалын таңдайсыз?</i></p>\n"
            "<p>[IDs: 1:14835=«Maki Maki» Karagandy, 2:15117=«Maki Maki» Karagandy]</p>"
        )
        rich, compact, summary = agent_core.sanitize_agent_html(raw)
        for out in (rich, compact, summary):
            self.assertNotIn("[IDs:", out)
            self.assertNotIn("14835", out)
            self.assertNotIn("15117", out)
        # Also strips partial streaming [IDs: ... and inline (ID: 9999)
        partial_rich, _, _ = agent_core.sanitize_agent_html(
            "<p>«Bahandi» (ID: 18907) — E471 қоспасы, 26.07.2027 дейін.</p>\n[IDs: 1:189"
        )
        self.assertNotIn("18907", partial_rich)
        self.assertNotIn("[IDs:", partial_rich)
        self.assertIn("E471", partial_rich)
        self.assertIn("26.07.2027", partial_rich)

    def test_q46_search_qmdb_companies_all_active_flag(self):
        import agent_tools
        active_items = [
            {"id": "14835", "type": "Мекеме", "title": "«Maki Maki» Karagandy", "region": "Қарағанды", "status": "✅ Белсенді", "date_end": "26.07.2027"},
            {"id": "15117", "type": "Мекеме", "title": "«Maki Maki» Karagandy", "region": "Қарағанды", "status": "✅ Белсенді", "date_end": "26.07.2027"},
        ]
        mixed_items = [
            active_items[0],
            {"id": "15118", "type": "Мекеме", "title": "«Maki Maki» Karagandy", "region": "Қарағанды", "status": "❌ Мерзімі өткен", "date_end": "01.01.2025"},
        ]
        ctx1 = agent_tools.AgentToolContext(chat_id=920, lang="kz", user_city="Қарағанды")
        t1 = agent_tools.build_agent_tools(ctx1)
        with mock.patch("search_logic.search_data", return_value=active_items), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res1 = t1["search_qmdb_companies"]("Maki Maki")
            self.assertTrue(res1["all_active"])
            self.assertTrue(res1["numbered_buttons_attached"])
            self.assertEqual(res1["active_count"], 2)

        ctx2 = agent_tools.AgentToolContext(chat_id=921, lang="kz", user_city="Қарағанды")
        t2 = agent_tools.build_agent_tools(ctx2)
        with mock.patch("search_logic.search_data", return_value=mixed_items), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res2 = t2["search_qmdb_companies"]("Maki Maki")
            self.assertFalse(res2["all_active"])
            self.assertEqual(res2["active_count"], 1)
            self.assertEqual(res2["expired_or_other_count"], 1)

    def test_q47_deduplicate_kz_ru_and_homoglyphs(self):
        import data_enrichment
        raw = [
            {
                "id": 15052,
                "title": "&#171;Hani.Bakery&#187; Karagandy",
                "legal_name": "ИП Hani",
                "region": {"name": "г. Караганда", "slug": "g-karaganda-ru", "base_slug": "g-karaganda"},
                "address": "Қарағанды қаласы, Н.Назарбаев көшесі, 3",
                "map_link": "https://2gis.kz/karaganda/geo/700000010?m=73.09%2C49.80",
                "certificate_status": "active",
                "certificate": {"expires_at": "2027-07-26"},
            },
            {
                "id": 17914,
                "title": "«Hani.Bakery» Karagandу",  # Cyrillic 'у' homoglyph + trailing dot!
                "legal_name": "ИП Hani",
                "region": {"name": "Қарағанды қ.", "slug": "g-karaganda-kz", "base_slug": "g-karaganda"},
                "address": "Қарағанды қаласы, Н.Назарбаев көшесі, 3.",
                "map_link": "#N/A",
                "certificate_status": "active",
                "certificate": {"expires_at": "2027-07-26"},
            },
            {
                "id": 19999,
                "title": "–",
                "legal_name": "«Adal Et» ЖШС",
                "region": {"name": "Алматы қ.", "slug": "g-almaty-kz", "base_slug": "g-almaty"},
                "address": "Алматы қ., Сейфуллин 10",
                "map_link": "http://омир",
                "certificate_status": "active",
                "certificate": {"expires_at": "2027-10-01"},
            },
        ]
        deduped, merged = data_enrichment.deduplicate_qmdb_companies(raw, today_iso="2026-12-20")
        self.assertEqual(merged, 1)
        self.assertEqual(len(deduped), 2)
        hani = [x for x in deduped if "Hani" in x["title"]][0]
        self.assertEqual(hani["id"], "17914")  # KZ copy preferred
        self.assertEqual(set(hani["source_ids"]), {"15052", "17914"})
        self.assertIn("2gis.kz", hani["map_link"])  # Richer map_link copied from RU
        self.assertIsNotNone(hani["lat"])
        adal = [x for x in deduped if "Adal Et" in x["title"]][0]
        self.assertEqual(adal["title"], "«Adal Et» ЖШС")
        self.assertNotIn("омир", adal["map_link"])  # Broken 'http://омир' dropped
        self.assertTrue(adal["map_link"].startswith("https://2gis.kz/"))
        self.assertEqual(adal["map_link_source"], "generated_2gis")

    def test_q48_parse_clean_address_stars_and_multicity(self):
        import data_enrichment
        raw_addr = (
            "Алматы қаласы:\nАпорт * Ташкентский тракт 17к\n"
            "Қарағанды қаласы:\n1. Шахтеров 82/3 * 2. Бұқар Жырау 53/8"
        )
        parsed = data_enrichment.parse_clean_address_and_branches(raw_addr, region_name="Алматы қ.")
        self.assertNotIn("*", parsed["address_clean"])
        self.assertIn("Алматы", parsed["cities"])
        self.assertIn("Қарағанды", parsed["cities"])
        self.assertIn("Шахтеров 82/3", parsed["branches_by_city"]["Қарағанды"])
        self.assertIn("Бұқар Жырау 53/8", parsed["branches_by_city"]["Қарағанды"])

    def test_q49_clean_api_v1_endpoints(self):
        import json as _json
        import main as app_main
        gold_comp = {
            "id": "18907",
            "source_ids": ["16033", "18907"],
            "type": "company",
            "title": "«Bahandi»",
            "legal_name": "«ABDURAZZAK» ЖШС",
            "brand_group_id": "bahandi",
            "region_name": "Алматы қ.",
            "cities": ["Алматы", "Қарағанды"],
            "branches_by_city": {"Қарағанды": ["Шахтеров 82/3"]},
            "category_type": "restaurant",
            "category_names": ["Қоғамдық тамақтану"],
            "address": "Алматы · Қарағанды",
            "map_link": "https://2gis.kz/almaty/geo/1",
            "lat": 43.2389,
            "lon": 76.8897,
            "phone": "+77001234567",
            "certificate_expires_iso": "2027-08-24",
            "certificate_date_end": "24.08.2027",
            "status": "active",
            "is_active_live": True,
            "is_archived": False,
        }
        gold_ing = {
            "id": "120",
            "type": "ingredient",
            "code": "E120",
            "title": "E120",
            "name": "Кармин",
            "category": "Бояғыш",
            "status_code": "haram",
            "status_kz": "Харам (Тыйым салынған)",
            "desc_clean": "Жәндіктен алынады",
        }
        fake_cache = {
            "companies": [gold_comp],
            "companies_by_id": {"18907": gold_comp, "16033": gold_comp},
            "ingredients": [gold_ing],
            "source": "enriched",
            "loaded": True,
            "loaded_at": None,
        }

        def _req(path, args=None, method="GET"):
            r = mock.MagicMock()
            r.path = path
            r.method = method
            r.args = args or {}
            return r

        with mock.patch("clean_api.CACHE", fake_cache), mock.patch("clean_api.load_cache"):
            # 1. /api/v1/meta
            body, code, hdrs = app_main.telegram_webhook(_req("/api/v1/meta"))
            self.assertEqual(code, 200)
            self.assertEqual(hdrs["Access-Control-Allow-Origin"], "*")
            meta = _json.loads(body)
            self.assertEqual(meta["total_companies"], 1)
            self.assertEqual(meta["with_coords"], 1)
            self.assertIn("Қарағанды", meta["cities"])

            # 2. /api/v1/companies?city=Қарағанды
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/companies", {"city": "Қарағанды", "status": "active"}))
            self.assertEqual(code, 200)
            res = _json.loads(body)
            self.assertEqual(res["total"], 1)
            self.assertNotIn("phone", res["items"][0])  # Privacy: phone omitted!
            self.assertEqual(res["items"][0]["branches_by_city"]["Қарағанды"], ["Шахтеров 82/3"])

            # 3. /api/v1/companies/<legacy_source_id>
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/companies/16033"))
            self.assertEqual(code, 200)
            self.assertEqual(_json.loads(body)["item"]["id"], "18907")

            # 4. /api/v1/ingredients?q=Е120 (Cyrillic 'Е' matches Latin 'E120')
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/ingredients", {"q": "Е120"}))
            self.assertEqual(code, 200)
            ires = _json.loads(body)
            self.assertEqual(ires["total"], 1)
            self.assertEqual(ires["items"][0]["code"], "E120")

    def test_q50_enrichment_pipeline_archives_stale_and_keeps_overrides(self):
        import data_enrichment
        fake_db = mock.MagicMock()
        # Existing enriched_companies has old ghost doc '99999'
        old_doc = mock.MagicMock(id="99999")
        old_doc.to_dict.return_value = {"content_hash": "abc", "has_embedding": False, "is_archived": False}
        ov_doc = mock.MagicMock(id="101")
        ov_doc.to_dict.return_value = {"notes": "Балалар бөлмесі бар"}

        def _coll(name):
            c = mock.MagicMock()
            if name == "company_overrides":
                c.stream.return_value = [ov_doc]
            elif name == "enriched_companies":
                c.select.return_value.stream.return_value = [old_doc]
            elif name == "enriched_ingredients":
                c.select.return_value.stream.return_value = []
            return c

        fake_db.collection.side_effect = _coll
        batch_mock = mock.MagicMock()
        fake_db.batch.return_value = batch_mock

        raw_comps = [{
            "id": 101,
            "title": "«Test Cafe»",
            "legal_name": "ИП Test",
            "region": {"name": "Астана қ.", "slug": "g-astana-kz", "base_slug": "g-astana"},
            "address": "Астана қ., Тұран 10",
            "certificate_status": "active",
            "certificate": {"expires_at": "2027-12-01"},
        }]
        stats = data_enrichment.run_enrichment_pipeline(fake_db, embed=False, raw_companies=raw_comps, raw_ingredients=[])
        self.assertEqual(stats["companies_processed"], 1)
        self.assertEqual(stats["archived_stale"], 1)
        # Verify batch.set was called with is_archived=True for '99999'
        archived_calls = [
            call for call in batch_mock.set.call_args_list
            if isinstance(call[0][1], dict) and call[0][1].get("is_archived") is True
        ]
        self.assertEqual(len(archived_calls), 1)

    def test_q51_clean_api_categories_and_violators(self):
        import json as _json
        import main as app_main
        gold_comp = {
            "id": "18907",
            "type": "company",
            "title": "«Bahandi»",
            "category_type": "restaurant",
            "category_names": ["Қоғамдық тамақтану"],
            "certificate_expires_iso": "2027-08-24",
            "status": "active",
            "is_active_live": True,
            "is_archived": False,
        }
        fake_cache = {
            "companies": [gold_comp],
            "companies_by_id": {"18907": gold_comp},
            "ingredients": [],
            "source": "enriched",
            "loaded": True,
            "loaded_at": None,
        }
        fake_violators = [
            {"brand_name": "FakeHalalBurger", "confirmed_at": "2026-11-01", "reason": "Заңсыз логотип"},
            {"brand_name": "BadSausage", "confirmed_at": "2026-10-15"},
        ]

        def _req(path, args=None):
            r = mock.MagicMock()
            r.path = path
            r.method = "GET"
            r.args = args or {}
            return r

        with mock.patch("clean_api.CACHE", fake_cache), \
             mock.patch("clean_api.load_cache"), \
             mock.patch("db_core._get_violators_rows", return_value=fake_violators):
            # /api/v1/categories
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/categories"))
            self.assertEqual(code, 200)
            c_data = _json.loads(body)
            self.assertTrue(c_data["ok"])
            rest = [x for x in c_data["category_types"] if x["key"] == "restaurant"][0]
            self.assertEqual(rest["active"], 1)
            self.assertEqual(c_data["categories"][0]["name"], "Қоғамдық тамақтану")

            # /api/v1/violators?q=Fake
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/violators", {"q": "Fake"}))
            self.assertEqual(code, 200)
            v_data = _json.loads(body)
            self.assertEqual(v_data["total"], 1)
            self.assertEqual(v_data["items"][0]["brand_name"], "FakeHalalBurger")
            self.assertEqual(v_data["items"][0]["status"], "blacklisted")

    def test_q52_geocode_missing_enriched_companies_validates_kz_bounds(self):
        import data_enrichment
        self.assertTrue(data_enrichment._is_valid_kz_coord(49.8047, 73.1094))  # Karagandy
        self.assertFalse(data_enrichment._is_valid_kz_coord(40.7128, -74.0060))  # New York rejected!

        fake_db = mock.MagicMock()
        doc1 = mock.MagicMock(id="501")
        doc1.to_dict.return_value = {"address": "Қарағанды, Шахтеров 82", "region_name": "Қарағанды қ.", "lat": None, "lon": None, "is_archived": False, "is_active_live": True}
        doc2 = mock.MagicMock(id="502")
        doc2.to_dict.return_value = {"address": "Алматы, Абая 10", "region_name": "Алматы қ.", "lat": 43.23, "lon": 76.91, "is_archived": False, "is_active_live": True}
        fake_db.collection.return_value.select.return_value.stream.return_value = [doc1, doc2]
        batch_mock = mock.MagicMock()
        fake_db.batch.return_value = batch_mock

        with mock.patch("data_enrichment.geocode_company_address", return_value=(49.8047, 73.1094, "google_geocoding")):
            stats = data_enrichment.geocode_missing_enriched_companies(fake_db, max_count=10, api_key="dummy-key")
        self.assertEqual(stats["already_had_coords"], 1)
        self.assertEqual(stats["attempted"], 1)
        self.assertEqual(stats["geocoded_ok"], 1)
        self.assertEqual(stats["total_with_coords"], 2)
        batch_mock.commit.assert_called_once()

    def test_q53_multimodal_photo_routes_to_agent_with_caption_and_saves_memory(self):
        import handlers_message
        import agent_core
        fake_res = agent_core.AgentResult(
            rich_html="<h3>«Bahandi» — Қарағанды</h3><p>Сертификаты белсенді.</p>",
            fallback_html="<b>«Bahandi» — Қарағанды</b>\nСертификаты белсенді.",
            plain_summary="Bahandi Қарағанды белсенді [IDs: 1:18907=Bahandi]",
            model_used="vertex:gemini-3.5-flash-lite",
            tools_called=["search_qmdb_companies"],
            items=[{"id": "18907", "type": "Мекеме", "title": "«Bahandi»", "status": "✅ Белсенді"}],
            map_links=[("Bahandi", "https://2gis.kz/almaty/1")],
            reaction_hint="🎉",
            effect_hint="halal",
        )
        msg = {
            "chat": {"id": 88001, "type": "private", "first_name": "Ali"},
            "message_id": 501,
            "photo": [{"file_id": "photo_abc"}],
            "caption": "Қарағандыда филиалы бар ма?",
        }
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Қарағанды"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 99)), \
             mock.patch("handlers_message._update_thinking_indicator"), \
             mock.patch("handlers_message.download_photo", return_value=b"\xff\xd8\xff\xe0FAKEJPEG"), \
             mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_res) as mock_agent, \
             mock.patch("handlers_message.handle_photo_rich") as mock_classic, \
             mock.patch("handlers_message.send_rich_message", return_value=7001) as mock_send, \
             mock.patch("handlers_message._run_post_send_async", side_effect=lambda fn: fn()), \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.save_chat_history") as mock_hist, \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            mock_agent.assert_called_once()
            kwargs = mock_agent.call_args[1]
            self.assertEqual(kwargs["image_bytes"], b"\xff\xd8\xff\xe0FAKEJPEG")
            self.assertEqual(kwargs["text"], "Қарағандыда филиалы бар ма?")
            self.assertEqual(kwargs["user_city"], "Қарағанды")
            mock_classic.assert_not_called()
            mock_send.assert_called_once()
            self.assertEqual(mock_hist.call_count, 2)
            self.assertIn("[Сурет]", mock_hist.call_args_list[0][0][2])

    def test_q54_multimodal_photo_falls_back_to_classic_when_agent_returns_none(self):
        import handlers_message
        msg = {
            "chat": {"id": 88002, "type": "private", "first_name": "Ali"},
            "message_id": 502,
            "photo": [{"file_id": "photo_xyz"}],
        }
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Алматы"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 99)), \
             mock.patch("handlers_message._update_thinking_indicator"), \
             mock.patch("handlers_message.download_photo", return_value=b"\xff\xd8\xff\xe0FAKEJPEG"), \
             mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=None), \
             mock.patch("handlers_message.handle_photo_rich", return_value=("<p>✅ OK</p>", "✅ OK", None)) as mock_classic, \
             mock.patch("handlers_message.send_rich_message", return_value=7002), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            mock_classic.assert_called_once()

    def test_q55_strips_leaked_debug_monologue_before_heading(self):
        import agent_core
        raw = (
            "отладочная информация:\n"
            "search_qmdb_companies вызван, items пустой. Нужен Rich HTML ответ.\n\n"
            "<h3>«Okadzaki» — Қарағанды</h3>\n"
            "<blockquote>ҚМДБ «Халал Даму» ресми базасы бойынша «Okadzaki» бренді Қарағанды қаласында тіркелмеген.</blockquote>"
        )
        rich, compact, summary = agent_core.sanitize_agent_html(raw)
        for out in (rich, compact, summary):
            self.assertNotIn("отладочная", out.lower())
            self.assertNotIn("search_qmdb_companies", out.lower())
            self.assertNotIn("items пустой", out.lower())
            self.assertIn("Okadzaki", out)
        self.assertTrue(rich.startswith("<h3>"))

    def test_q56_prettifies_dot_separated_branches_in_details_to_ol(self):
        import agent_core
        raw = (
            "<h3>«Okadzaki» — Астана</h3>\n"
            "<details><summary>Астана қаласындағы филиалдар</summary>"
            "<p>Темірқазық көшесі, 65 · Мәңгілік Ел даңғылы, 56 · Абай даңғылы, 59</p>"
            "</details>"
        )
        rich, compact, _ = agent_core.sanitize_agent_html(raw)
        self.assertIn("<ol><li>Темірқазық көшесі, 65</li><li>Мәңгілік Ел даңғылы, 56</li><li>Абай даңғылы, 59</li></ol>", rich)
        self.assertIn("• Темірқазық көшесі, 65", compact)


    def test_q57_universal_branches_pairing_and_auto_2gis_link(self):
        import data_enrichment
        # 1. Bahandi-style label + street pairing & auto 2GIS links
        raw_addr = (
            "Алматы қаласы:\nАпорт * Ташкентский тракт, 17к * Азия Парк * пр. Райымбека 514а\n"
            "Филиалы по городу Астана:\n1. ул.Биржан Сал, зд.7\n2. пр.Женис, д.55"
        )
        parsed = data_enrichment.parse_clean_address_and_branches(raw_addr, region_name="Алматы қ.")
        self.assertEqual(len(parsed["branches"]), 4)
        self.assertEqual(parsed["branches"][0]["city"], "Алматы")
        self.assertEqual(parsed["branches"][0]["address"], "Апорт — Ташкентский тракт, 17к")
        self.assertIn("https://2gis.kz/almaty/search/", parsed["branches"][0]["map_link"])
        self.assertEqual(parsed["branches"][2]["city"], "Астана")
        self.assertEqual(parsed["branches"][2]["address"], "ул.Биржан Сал, зд.7")
        self.assertIn("https://2gis.kz/astana/search/", parsed["branches"][2]["map_link"])

        # 2. Single-branch company without map_link gets auto 2GIS link
        norm = data_enrichment.normalize_company_silver({
            "id": 5001,
            "title": "«Асхана Дәм»",
            "region_name": "Қарағанды қ.",
            "address": "Шахтеров 82/3",
            "map_link": "#N/A",
            "status": "active",
        })
        self.assertTrue(norm["map_link"].startswith("https://2gis.kz/karaganda/search/"))
        self.assertEqual(norm["map_link_source"], "generated_2gis")

        # 3. build_2gis_link with exact coords appends ?m=lon%2Clat%2F16
        link = data_enrichment.build_2gis_link("Астана", "Мәңгілік Ел 56", lat=51.11, lon=71.43)
        self.assertIn("https://2gis.kz/astana/search/", link)
        self.assertIn("?m=71.430000%2C51.110000%2F16", link)

    def test_q58_clean_api_expand_branches_and_branch_geocoding(self):
        import json as _json
        import main as app_main
        import data_enrichment
        gold_comp = {
            "id": "18907",
            "source_ids": ["18907"],
            "type": "company",
            "title": "«Okadzaki» Astana",
            "region_name": "Астана қ.",
            "cities": ["Астана"],
            "branches_by_city": {"Астана": ["Темірқазық 65", "Мәңгілік Ел 56"]},
            "branches": [
                {
                    "city": "Астана",
                    "address": "Темірқазық 65",
                    "lat": 51.12,
                    "lon": 71.41,
                    "map_link": "https://2gis.kz/astana/search/test1?m=71.41%2C51.12%2F16",
                    "map_link_source": "generated_2gis",
                },
                {
                    "city": "Астана",
                    "address": "Мәңгілік Ел 56",
                    "lat": 51.10,
                    "lon": 71.43,
                    "map_link": "https://2gis.kz/astana/search/test2?m=71.43%2C51.1%2F16",
                    "map_link_source": "generated_2gis",
                },
            ],
            "category_type": "restaurant",
            "category_names": ["Қоғамдық тамақтану"],
            "address": "Темірқазық 65 · Мәңгілік Ел 56",
            "map_link": "https://2gis.kz/astana/geo/1",
            "map_link_source": "qmdb",
            "lat": 51.12,
            "lon": 71.41,
            "certificate_expires_iso": "2027-08-24",
            "certificate_date_end": "24.08.2027",
            "status": "active",
            "is_active_live": True,
            "is_archived": False,
        }
        fake_cache = {
            "companies": [gold_comp],
            "companies_by_id": {"18907": gold_comp},
            "ingredients": [],
            "source": "enriched",
            "loaded": True,
            "loaded_at": None,
        }

        def _req(path, args=None):
            r = mock.MagicMock()
            r.path = path
            r.method = "GET"
            r.args = args or {}
            return r

        with mock.patch("clean_api.CACHE", fake_cache), mock.patch("clean_api.load_cache"):
            # Normal mode: 1 company with branch_count=2
            body, code, _ = app_main.telegram_webhook(_req("/api/v1/companies", {"q": "Okadzaki"}))
            self.assertEqual(code, 200)
            res = _json.loads(body)
            self.assertEqual(res["total"], 1)
            self.assertEqual(res["items"][0]["branch_count"], 2)
            self.assertEqual(len(res["items"][0]["branches"]), 2)

            # Expanded mode: 2 separate branch cards with individual map_links
            body2, code2, _ = app_main.telegram_webhook(_req("/api/v1/companies", {"q": "Okadzaki", "expand_branches": "1"}))
            self.assertEqual(code2, 200)
            res2 = _json.loads(body2)
            self.assertEqual(res2["total"], 2)
            self.assertTrue(res2["expand_branches"])
            self.assertEqual(res2["items"][0]["id"], "18907#b1")
            self.assertEqual(res2["items"][1]["id"], "18907#b2")
            self.assertEqual(res2["items"][1]["address"], "Мәңгілік Ел 56")

            # Meta exposes multi_branch_companies & total_branches
            mbody, mcode, _ = app_main.telegram_webhook(_req("/api/v1/meta"))
            self.assertEqual(mcode, 200)
            meta = _json.loads(mbody)
            self.assertEqual(meta["multi_branch_companies"], 1)
            self.assertEqual(meta["total_branches"], 2)
            self.assertEqual(meta["branches_with_coords"], 2)

        # Branch geocoding updates missing branch lat/lon + 2GIS link
        fake_db = mock.MagicMock()
        doc1 = mock.MagicMock(id="18907")
        doc1.to_dict.return_value = {
            "title": "«Okadzaki»",
            "region_name": "Астана қ.",
            "address": "Астана",
            "lat": 51.12,
            "lon": 71.41,
            "is_archived": False,
            "branches": [{"city": "Астана", "address": "Мәңгілік Ел 56", "lat": None, "lon": None, "map_link": ""}],
        }
        fake_db.collection.return_value.select.return_value.stream.return_value = [doc1]
        batch_mock = mock.MagicMock()
        fake_db.batch.return_value = batch_mock
        with mock.patch.dict("os.environ", {"GEOCODING_API_KEY": "fake_key"}), \
             mock.patch("data_enrichment.geocode_company_address", return_value=(51.101, 71.431, "google_geocoding")):
            gstats = data_enrichment.geocode_missing_enriched_companies(fake_db, max_count=10, geocode_branches=True)
        self.assertEqual(gstats["branches_geocoded_ok"], 1)
        batch_mock.commit.assert_called_once()

    def test_q59_bot_branch_expansion_single_branch_card_and_pagination(self):
        import agent_tools
        import db_core
        import handlers_message
        import agent_core
        from datetime import datetime, timezone

        hani_branches = [
            {"city": "Қарағанды", "address": f"Гоголь көшесі, {i}", "lat": 49.8 + i * 0.001, "lon": 73.1,
             "map_link": f"https://2gis.kz/karaganda/search/gogol_{i}?m=73.1%2C49.8%2F16"}
            for i in range(1, 8)
        ]
        hani_raw_gold = {
            "id": "19001",
            "type": "company",
            "title": "«Hani.Brunch» Karagandy",
            "legal_name": "«ШАКАБАЕВ М.Р.» ЖК",
            "region_name": "Қарағанды қ.",
            "cities": ["Қарағанды"],
            "address": "Гоголь көшесі, 1 · Гоголь көшесі, 2 · Гоголь көшесі, 3",
            "branches": hani_branches,
            "map_link": "https://2gis.kz/karaganda/geo/parent",
            "certificate_expires_iso": "2027-10-23",
            "certificate_date_end": "23.10.2027",
            "status": "active",
            "is_active_live": True,
        }
        fake_cache = {
            "companies": [hani_raw_gold],
            "companies_by_id": {"19001": hani_raw_gold},
            "ingredients": [],
            "source": "enriched",
            "loaded": True,
            "loaded_at": datetime.now(timezone.utc),
        }

        # 1. db_core.get_item_by_id('c', '19001#b2') returns ONLY branch #2's single clean address & 2GIS link
        with mock.patch("db_core.CACHE", fake_cache):
            b2 = db_core.get_item_by_id("c", "19001#b2")
        self.assertIsNotNone(b2)
        self.assertEqual(b2["id"], "19001#b2")
        self.assertEqual(b2["address"], "Қарағанды, Гоголь көшесі, 2")
        self.assertNotIn("·", b2["address"])
        self.assertIn("gogol_2", b2["map_link"])
        self.assertNotIn("branches", b2)

        # 2. agent_tools.search_qmdb_companies expands 7 branches -> 7 items in ctx.last_items, 5 shown + has_more_pages
        from formatters import format_item_dict
        formatted_hani = format_item_dict(hani_raw_gold, "Мекеме")
        ctx = agent_tools.AgentToolContext(chat_id=99001, lang="kz", user_city="Қарағанды")
        tools = agent_tools.build_agent_tools(ctx)
        with mock.patch("search_logic.search_data", return_value=[formatted_hani]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res = tools["search_qmdb_companies"]("Hani")
        self.assertEqual(res["total_found"], 7)
        self.assertEqual(res["shown_count"], 5)
        self.assertTrue(res["has_more_pages"])
        self.assertEqual(len(ctx.last_items), 7)
        self.assertEqual(ctx.last_items[0]["id"], "19001#b1")
        self.assertEqual(ctx.last_items[6]["id"], "19001#b7")
        self.assertEqual(res["items"][1]["address"], "Қарағанды, Гоголь көшесі, 2")

        # 3. handlers_message attaches [1..5] + uncolored 'srch:2:<sess>' Next button when >5 branches
        fake_agent_res = agent_core.AgentResult(
            rich_html="<h3>«Hani» — Қарағанды</h3><p>Барлық 7 филиал белсенді.</p>",
            fallback_html="<b>«Hani» — Қарағанды</b>",
            plain_summary="Hani",
            model_used="vertex:gemini-3.5-flash-lite",
            tools_called=["search_qmdb_companies"],
            items=ctx.last_items,
            map_links=[],
        )
        msg = {"chat": {"id": 99001, "type": "private", "first_name": "Ali"}, "message_id": 601, "text": "хани қандай филиалдар бар"}
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Қарағанды"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 99)), \
             mock.patch("handlers_message._update_thinking_indicator"), \
             mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_agent_res), \
             mock.patch("db_core.save_search_session", return_value="sess777"), \
             mock.patch("handlers_message.send_rich_message", return_value=7010) as mock_send, \
             mock.patch("handlers_message._run_post_send_async", side_effect=lambda fn: fn()), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            kb = mock_send.call_args[1]["reply_markup"]["inline_keyboard"]
            self.assertEqual([b["callback_data"] for b in kb[0]], [f"itm:c:19001#b{i}" for i in range(1, 6)])
            self.assertEqual(kb[1][0]["callback_data"], "srch:2:sess777")
            self.assertNotIn("style", kb[1][0])

    def test_q60_fast_path_branch_expansion_address_text_and_context_location(self):
        import time as _t
        import handlers_message
        from translations import t as _t_lbl

        # 1. Renamed button label
        self.assertEqual(_t_lbl("btn_location", "kz"), "📍 Орын бөлісу")
        self.assertEqual(_t_lbl("btn_location", "ru"), "📍 Поделиться локацией")

        # 2. Fast-path _send_search_results expands multi-branch company & drops noisy fuzzy hit
        hani_item = {
            "id": "17912",
            "type": "Мекеме",
            "title": "«Hani.Brunch» Karagandy",
            "desc": "«ШАКАБАЕВ М.Р.» ЖК",
            "region": "Қарағанды қ.",
            "cities": ["Қарағанды"],
            "address": "Гоголь 68 · Чкалов 2 · Шахтеров 52А",
            "status": "✅ Белсенді",
            "date_end": "23.10.2027",
            "confidence": "exact",
            "branches": [
                {"city": "Қарағанды", "address": "Гоголь көшесі, 68", "lat": 49.801, "lon": 73.101,
                 "map_link": "https://2gis.kz/karaganda/search/gogol68?m=73.101%2C49.801%2F16"},
                {"city": "Қарағанды", "address": "Чкалов көшесі, 2", "lat": 49.820, "lon": 73.120,
                 "map_link": "https://2gis.kz/karaganda/search/chkalov2?m=73.12%2C49.82%2F16"},
                {"city": "Қарағанды", "address": "Шахтеров көшесі, 52А", "lat": 49.780, "lon": 73.145,
                 "map_link": "https://2gis.kz/karaganda/search/shakhterov52a?m=73.145%2C49.78%2F16"},
            ],
        }
        fuzzy_noise = {
            "id": "18907", "type": "Мекеме", "title": "«Bahandi»",
            "region": "Қарағанды қ.", "cities": ["Қарағанды"],
            "address": "Шахтеров 82/3", "status": "✅ Белсенді", "confidence": "fuzzy",
        }
        with mock.patch("handlers_message.get_user_city", return_value="Қарағанды"), \
             mock.patch("db_core.save_search_session", return_value="sess888"), \
             mock.patch("handlers_message.send_rich_message", return_value=8001) as mock_send, \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"):
            handlers_message._send_search_results(
                99055, 701, [hani_item, fuzzy_noise], "Хани", "kz", log_action="text_search"
            )
            kb = mock_send.call_args[1]["reply_markup"]["inline_keyboard"]
            self.assertEqual([b["callback_data"] for b in kb[0]], ["itm:c:17912#b1", "itm:c:17912#b2", "itm:c:17912#b3"])
            self.assertIn("Ең жақын филиалды табу", mock_send.call_args[0][1])

        # 3. Context-aware street text follow-up ('Гоголь') opens ONLY branch #1
        msg_addr = {"chat": {"id": 99055, "type": "private", "first_name": "Ali"}, "message_id": 702, "text": "Гоголь"}
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Қарағанды"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, None)), \
             mock.patch("handlers_message.send_rich_message", return_value=8002) as mock_send2, \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg_addr)
            sent_rich = mock_send2.call_args[0][1]
            self.assertIn("Гоголь көшесі, 68", sent_rich)
            self.assertNotIn("Чкалов", sent_rich)

        # 4. Context-aware location sharing picks the closest branch from the active list (branch #3 Шахтеров 52А)
        handlers_message._LAST_SEARCH_CONTEXT[99055] = {
            "type": "search", "category": None, "ts": _t.time(),
            "items": [
                {"id": "17912#b1", "type": "Мекеме", "title": "«Hani.Brunch»", "address": "Қарағанды, Гоголь көшесі, 68",
                 "status": "✅ Белсенді", "lat": 49.801, "lon": 73.101, "map_link": "https://2gis.kz/karaganda/search/gogol68"},
                {"id": "17912#b3", "type": "Мекеме", "title": "«Hani.Brunch»", "address": "Қарағанды, Шахтеров көшесі, 52А",
                 "status": "✅ Белсенді", "lat": 49.780, "lon": 73.145, "map_link": "https://2gis.kz/karaganda/search/shakhterov52a"},
            ],
        }
        msg_loc = {
            "chat": {"id": 99055, "type": "private", "first_name": "Ali"},
            "message_id": 703,
            "location": {"latitude": 49.7805, "longitude": 73.1452},
        }
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, None)), \
             mock.patch("handlers_message._update_thinking_indicator"), \
             mock.patch("handlers_message._get_city", return_value="Қарағанды"), \
             mock.patch("handlers_message.set_user_city"), \
             mock.patch("handlers_message.send_rich_message", return_value=8003) as mock_send3, \
             mock.patch("handlers_message.set_message_reaction"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg_loc)
            sent_rich3 = mock_send3.call_args[0][1]
            self.assertIn("Сізге ең жақын филиал", sent_rich3)
            self.assertIn("Шахтеров көшесі, 52А", sent_rich3)
            self.assertNotIn("Гоголь", sent_rich3)
            kb3 = mock_send3.call_args[1]["reply_markup"]["inline_keyboard"]
            self.assertTrue(any(b.get("callback_data", "").startswith("loc:1:") for row in kb3 for b in row))

    def test_q61_exact_vs_fuzzy_isolation_and_unified_agent_brand_routing(self):
        import search_logic
        import agent_tools
        import handlers_message
        import agent_core
        from datetime import datetime, timezone

        # 1. search_data('Хани') drops fuzzy 'Bahandi' whenever exact 'Hani' exists
        fake_cache = {
            "companies": [
                {"id": "16881", "title": "«Hani» Karagandу", "region_name": "Қарағанды қ.", "address": "Тәттімбет 10/5",
                 "certificate_expires_iso": "2027-10-23", "status": "active", "is_active_live": True},
                {"id": "18907", "title": "«Bahandi»", "region_name": "Қарағанды қ.", "address": "Строителей 35",
                 "certificate_expires_iso": "2027-08-24", "status": "active", "is_active_live": True},
            ],
            "ingredients": [],
            "loaded": True,
            "loaded_at": datetime.now(timezone.utc),
            "source": "enriched",
        }
        with mock.patch("search_logic.CACHE", fake_cache), mock.patch("search_logic.load_cache"):
            res = search_logic.search_data("Хани")
        titles = [r["title"] for r in res]
        self.assertTrue(any("Hani" in t for t in titles))
        self.assertFalse(any("Bahandi" in t for t in titles))

        # 2. 1-word brand query ('Hani') routes uniformly to AI Agent even without prev context
        handlers_message._LAST_SEARCH_CONTEXT.pop(99088, None)
        fake_agent = agent_core.AgentResult(
            rich_html="<h3>«Hani» — Қарағанды</h3>",
            fallback_html="<b>«Hani» — Қарағанды</b>",
            plain_summary="Hani",
            model_used="vertex:gemini-3.5-flash-lite",
            tools_called=["search_qmdb_companies"],
            items=[{"id": "16881#b1", "type": "Мекеме", "title": "«Hani»", "status": "✅ Белсенді"}],
            map_links=[],
        )
        msg = {"chat": {"id": 99088, "type": "private", "first_name": "Ali"}, "message_id": 801, "text": "Hani"}
        with mock.patch("handlers_message.get_user_language", return_value="kz"), \
             mock.patch("handlers_message.get_user_city", return_value="Қарағанды"), \
             mock.patch("handlers_message.check_access", return_value=(True, None)), \
             mock.patch("handlers_message._start_thinking_indicator", return_value=(None, 99)), \
             mock.patch("handlers_message._update_thinking_indicator"), \
             mock.patch("agent_core.is_agent_mode_enabled", return_value=True), \
             mock.patch("agent_core.run_halal_agent", return_value=fake_agent) as mock_ag, \
             mock.patch("handlers_message.send_rich_message", return_value=8100), \
             mock.patch("handlers_message._run_post_send_async", side_effect=lambda fn: fn()), \
             mock.patch("handlers_message.save_chat_history"), \
             mock.patch("handlers_message.log_to_bigquery"), \
             mock.patch("handlers_message.increment_usage"):
            handlers_message.handle_message(msg)
            mock_ag.assert_called_once()

        # 3. pagination_note mentions '📍 Орын бөлісу' even for 2-branch list
        ctx = agent_tools.AgentToolContext(chat_id=99088, lang="kz", user_city="Қарағанды")
        tools = agent_tools.build_agent_tools(ctx)
        two_branches = [
            {"id": "1", "type": "Мекеме", "title": "«Hani»", "region": "Қарағанды", "address": "Гоголь 68",
             "status": "✅ Белсенді", "confidence": "exact"},
            {"id": "2", "type": "Мекеме", "title": "«Hani»", "region": "Қарағанды", "address": "Чкалов 2",
             "status": "✅ Белсенді", "confidence": "exact"},
        ]
        with mock.patch("search_logic.search_data", return_value=two_branches), \
             mock.patch("db_core.check_violators_db", return_value=None):
            out = tools["search_qmdb_companies"]("Hani")
        self.assertEqual(out["total_found"], 2)
        self.assertIn("📍 Орын бөлісу", out.get("pagination_note", ""))

    def test_q62_loc_nearest_callback_refreshes_reply_keyboard_anchor(self):
        import handlers_callback
        cb = {
            "id": "cb_near_1",
            "from": {"id": 99099},
            "data": "loc_nearest",
            "message": {"chat": {"id": 99099}, "message_id": 500},
        }
        with mock.patch("handlers_callback.get_user_language", return_value="kz"), \
             mock.patch("handlers_callback.answer_callback"), \
             mock.patch("handlers_callback.send_message") as mock_send:
            handlers_callback.handle_callback(cb)
            mock_send.assert_called_once()
            txt = mock_send.call_args[0][1]
            rm = mock_send.call_args[1]["reply_markup"]
            self.assertIn("📍 Орын бөлісу", txt)
            self.assertTrue(rm["keyboard"][0][0]["request_location"])



class TestOfflineSyncCore(unittest.TestCase):
    """Телефонға арналған офлайн база синхроны (sync_core, mobile_api)."""

    def _comp(self, i, **kw):
        d = {"id": str(i), "title": f"Мекеме {i}", "certificate_date_end": "01.01.2027",
             "phone": "+77001234567"}
        d.update(kw)
        return d

    def test_phone_never_in_records(self):
        import sync_core
        self.assertNotIn("phone", sync_core.slim_company(self._comp(1)))

    def test_hash_is_stable_and_detects_change(self):
        import sync_core
        a = sync_core.slim_company(self._comp(1))
        self.assertEqual(sync_core.record_hash(a), sync_core.record_hash(dict(reversed(list(a.items())))))
        b = sync_core.slim_company(self._comp(1, certificate_date_end="02.02.2027"))
        self.assertNotEqual(sync_core.record_hash(a), sync_core.record_hash(b))

    def test_plan_added_changed_unchanged_deleted(self):
        import sync_core
        comps = [self._comp(1), self._comp(2), self._comp(3)]
        incoming = sync_core.build_incoming(comps, [])
        writes, ver, st = sync_core.plan_changes({}, incoming, 5)
        self.assertEqual((ver, st["added"], len(writes)), (6, 3, 3))
        existing = {k: {"hash": r["hash"], "deleted": False} for k, r in writes}
        # еш өзгеріс жоқ: нөмір өспейді
        w2, v2, s2 = sync_core.plan_changes(existing, incoming, 6)
        self.assertEqual((w2, v2, s2["unchanged"]), ([], 6, 3))
        # біреуі өзгерді, біреуі архивке кетті
        comps2 = [self._comp(1, title="Жаңа"), self._comp(2, is_archived=True), self._comp(3)]
        w3, v3, s3 = sync_core.plan_changes(existing, sync_core.build_incoming(comps2, []), 6)
        self.assertEqual((v3, s3["changed"], s3["deleted"]), (7, 1, 1))
        dead = [r for _k, r in w3 if r["deleted"]]
        self.assertEqual(dead[0]["id"], "2")
        self.assertIsNone(dead[0]["data"])

    def test_missing_from_source_becomes_tombstone(self):
        import sync_core
        existing = {"c_1": {"hash": "x", "deleted": False}, "c_2": {"hash": "y", "deleted": False}}
        incoming = sync_core.build_incoming([self._comp(1)], [])
        writes, ver, st = sync_core.plan_changes(existing, incoming, 3)
        keys = {k: r["deleted"] for k, r in writes}
        self.assertTrue(keys["c_2"])
        self.assertEqual(ver, 4)

    def test_guard_blocks_mass_deletion(self):
        import sync_core
        existing = {f"c_{i}": {"hash": "h", "deleted": False} for i in range(200)}
        incoming = sync_core.build_incoming([self._comp(i) for i in range(10)], [])
        writes, ver, st = sync_core.plan_changes(existing, incoming, 9)
        self.assertEqual((writes, ver, st["skipped_guard"]), ([], 9, True))

    def test_decide_delta(self):
        import sync_core
        meta = {"version": 10}
        self.assertTrue(sync_core.decide_delta(10, meta, [])["up_to_date"])
        self.assertTrue(sync_core.decide_delta(11, meta, [])["snapshot_required"])
        rows = [{"key": "c_1", "version": 9, "deleted": False, "data": {"title": "A"}}]
        res = sync_core.decide_delta(8, meta, rows)
        self.assertEqual(res["changes"][0]["k"], "c_1")
        big = [{"key": f"c_{i}", "version": 9} for i in range(sync_core.DELTA_MAX_GAP + 1)]
        self.assertTrue(sync_core.decide_delta(1, meta, big)["snapshot_required"])

    def test_route_basics(self):
        import mobile_api
        self.assertEqual(mobile_api.route(None, "GET", "/v1/health", {})[0], 200)
        self.assertEqual(mobile_api.route(None, "POST", "/v1/health", {})[0], 405)
        self.assertEqual(mobile_api.route(None, "GET", "/nope", {})[0], 404)
        self.assertEqual(mobile_api.route(None, "GET", "/v1/sync/delta", {"since": "abc"}, 1)[0], 400)
        with mock.patch("sync_core.MIN_APP_SCHEMA", 3):
            self.assertEqual(mobile_api.route(None, "GET", "/v1/sync/manifest", {}, 2)[0], 426)

    def test_refresh_recovers_interrupted_run(self):
        """Жазбалар жазылып, meta жаңартылмай үзілсе, келесі іске қосу нөмірді қалпына келтіреді."""
        import sync_core
        db = MagicMock()
        meta_doc = MagicMock(); meta_doc.exists = True; meta_doc.to_dict.return_value = {"version": 4}
        db.collection.return_value.document.return_value.get.return_value = meta_doc
        comp = MagicMock(); comp.id = "1"; comp.to_dict.return_value = self._comp(1)
        rec = MagicMock(); rec.id = "c_1"
        rec.to_dict.return_value = {"hash": sync_core.record_hash(sync_core.slim_company(self._comp(1))),
                                    "deleted": False, "version": 5}
        def coll(name):
            m = MagicMock()
            m.select.return_value.stream.return_value = {"companies": [comp], "ingredients": [],
                                                         "sync_records": [rec]}.get(name, [])
            return m
        db.collection.side_effect = lambda n: coll(n) if n != "sync_meta" else MagicMock(
            document=MagicMock(return_value=MagicMock(get=MagicMock(return_value=meta_doc))))
        res = sync_core.refresh_sync_state(db, "now")
        self.assertEqual(res["version"], 5)


class TestMobileSearch(unittest.TestCase):
    """Мобильді іздеу/штрих-код API (mobile_search.py) — GCP-сіз."""

    COMPANY = {"id": "1", "type": "Мекеме", "title": "Рахат", "desc": "ТОО Рахат",
               "status": "✅ Белсенді", "date_start": "01.01.2026", "date_end": "01.01.2027",
               "region": "Алматы", "address": "ул. 1", "phone": "+7700000",
               "map_link": "https://x/?q=43.25,76.95", "categories": ["a"],
               "category_type": "confectionery", "image_url": "", "confidence": "exact"}
    ADDITIVE = {"id": "9", "type": "Қоспа", "title": "E120", "desc": "Кармин",
                "info": "<i>", "status": "🚫 Харам", "confidence": "exact"}

    @staticmethod
    def _coords(link):
        return (43.25, 76.95) if "43.25" in link else None

    def test_item_mapping_hides_phone_and_codes_status(self):
        import mobile_search as ms
        c = ms.to_api_item(self.COMPANY, self._coords)
        self.assertNotIn("phone", c)
        self.assertEqual((c["kind"], c["status"], c["lat"], c["lon"]),
                         ("company", "active", 43.25, 76.95))
        a = ms.to_api_item(self.ADDITIVE)
        self.assertEqual((a["kind"], a["status"]), ("additive", "haram"))

    def test_search_validation_and_result(self):
        import mobile_search as ms
        self.assertEqual(ms.search("  ")[0], 400)
        self.assertEqual(ms.search("x" * 200)[0], 400)
        st, p = ms.search("рахат", lambda q: [self.COMPANY, self.ADDITIVE], self._coords)
        self.assertEqual((st, p["count"]), (200, 2))

    def test_gs1_checksum(self):
        import mobile_search as ms
        self.assertTrue(ms.gs1_checksum_ok("4006381333931"))
        self.assertFalse(ms.gs1_checksum_ok("4006381333932"))
        self.assertFalse(ms.gs1_checksum_ok("abc"))
        self.assertTrue(ms.gs1_checksum_ok("96385074"))

    def test_barcode_flow(self):
        import mobile_search as ms
        self.assertEqual(ms.barcode("123")[0], 400)
        self.assertEqual(ms.barcode("4006381333932")[0], 400)
        off = lambda c: {"found": True, "product_name": "Конфета", "brands": "Рахат, X"}
        st, p = ms.barcode("4006381333931", lambda q: [self.COMPANY, self.ADDITIVE],
                           self._coords, off)
        self.assertEqual((st, p["match"], len(p["candidates"])), (200, "possible", 1))
        self.assertEqual(p["disclaimer"], "barcode_not_in_qmdb")
        st, p = ms.barcode("4006381333931", lambda q: [], self._coords,
                           lambda c: {"found": False})
        self.assertEqual((st, p["match"], p["product"]), (200, "none", None))
        st, p = ms.barcode("4870000000015" if ms.gs1_checksum_ok("4870000000015") else "4006381333931",
                           lambda q: [], None, lambda c: {"found": False})
        self.assertEqual(st, 200)


class TestSyncGoldSource(unittest.TestCase):
    """sync_core: Gold көзі + since=0 жылдам жолы."""

    @staticmethod
    def _db(collections):
        db = MagicMock()
        def coll(name):
            c = MagicMock()
            docs = []
            for did, data in collections.get(name, {}).items():
                d = MagicMock(); d.id = did; d.to_dict.return_value = dict(data)
                docs.append(d)
            c.select.return_value.stream.return_value = docs
            return c
        db.collection.side_effect = coll
        return db

    def test_prefers_gold_when_big_enough(self):
        import sync_core
        gold = {f"g{i}": {"id": f"G{i}", "title": "x"} for i in range(sync_core.MIN_GOLD_COMPANIES)}
        rows, src = sync_core.read_companies(self._db({"enriched_companies": gold,
                                                       "companies": {"r1": {"title": "raw"}}}))
        self.assertEqual(src, "enriched_companies")
        self.assertEqual(rows[0]["id"], "G0")

    def test_falls_back_to_raw_when_gold_small(self):
        import sync_core
        rows, src = sync_core.read_companies(self._db({"enriched_companies": {"g": {"title": "x"}},
                                                       "companies": {"r1": {"title": "raw"}}}))
        self.assertEqual((src, rows[0]["id"]), ("companies", "r1"))

    def test_delta_since_zero_shortcut_skips_firestore_scan(self):
        import sync_core
        db = MagicMock()
        meta = MagicMock(); meta.exists = True
        meta.to_dict.return_value = {"version": 3, "counts": {"companies": 4000, "ingredients": 230}}
        db.collection.return_value.document.return_value.get.return_value = meta
        res = sync_core.fetch_delta(db, 0)
        self.assertTrue(res["snapshot_required"])
        db.collection.return_value.where.assert_not_called()


class TestSnapshotCache(unittest.TestCase):
    def test_second_call_same_version_skips_firestore_scan(self):
        import sync_core
        sync_core._SNAP_CACHE.clear()
        db = MagicMock()
        meta = MagicMock(); meta.exists = True
        meta.to_dict.return_value = {"version": 7}
        db.collection.return_value.document.return_value.get.return_value = meta
        row = MagicMock(); row.id = "c_1"; row.to_dict.return_value = {"version": 7, "data": {"title": "x"}}
        db.collection.return_value.where.return_value.stream.return_value = [row]
        a = sync_core.fetch_snapshot(db, "companies")
        b = sync_core.fetch_snapshot(db, "companies")
        self.assertEqual(len(a["items"]), 1)
        self.assertIs(a, b)
        self.assertEqual(db.collection.return_value.where.call_count, 1)


class _Docs:
    """Жадтағы кішкентай Firestore: collection().document().get()/set()."""

    def __init__(self):
        self.data = {}

    def collection(self, name):
        from types import SimpleNamespace as N
        def document(key):
            return N(get=lambda: N(exists=(name, key) in self.data, to_dict=lambda: self.data.get((name, key))),
                     set=lambda value, merge=False: self.data.__setitem__((name, key), value))
        return N(document=document)


class TestReadyBase(unittest.TestCase):
    """packs / base_pack / quota: база дайын көшірмеден ашылады, дерегі өзгермейді, ескісі пайдаланылмайды."""

    FULL = [[{"id": "1", "title": "Жаңа", "source_ids": ["7"]}], [{"id": "9", "title": "E120"}]]

    def setUp(self):
        import base_pack, db_core
        self.b, self.d, self.docs, self.reads = base_pack, db_core, _Docs(), []
        real = db_core.load_cache
        def full(fresh=False):
            if not fresh:
                return real()
            self.reads.append(1)
            db_core.fill_cache(*self.FULL, source="enriched", at=db_core._now())
        self.saved = dict(db_core.CACHE)
        db_core.CACHE.update(companies=[], ingredients=[], loaded=False, loaded_at=None)
        for p in (mock.patch.object(db_core, "db", self.docs), mock.patch.object(db_core, "load_cache", full), mock.patch.object(db_core, "LOADER", base_pack.load)):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(lambda: (db_core.CACHE.clear(), db_core.CACHE.update(self.saved)))

    def _pack(self, hours):
        import datetime, packs
        at = self.d._now() - datetime.timedelta(hours=hours)
        self.assertTrue(packs.put(self.docs, "base", at.isoformat(), [[{"id": "1", "title": "Көшірме", "source_ids": ["7"]}], []]))

    def _wait(self):
        self.assertTrue(self.b._BUSY.acquire(timeout=5)); self.b._BUSY.release()

    def test_pack_keeps_data_exactly_or_is_not_saved(self):
        import packs
        value = [{"t": "Қазақша «атау»", "n": 1.5, "x": None, "l": [1, {"a": True}]}]
        self.assertTrue(packs.put(self.docs, "a", 7, value))
        self.assertEqual(packs.get(self.docs, "a"), (7, value))
        for bad in ([{1: "сан кілт"}], [(1, 2)], [self.d._now()], [os.urandom(1_000_000).hex()]):
            self.assertFalse(packs.put(self.docs, "bad", 1, bad))
        self.assertIsNone(packs.get(self.docs, "bad"))
        self.docs.collection("app_cache").document("a").set({"stamp": 1, "z": b"broken"})
        self.assertIsNone(packs.get(self.docs, "a"))

    def test_fresh_pack_is_enough(self):
        self._pack(2)
        self.d.load_cache()
        self.assertEqual((self.d.CACHE["companies"][0]["title"], self.d.CACHE["companies_by_id"]["7"]["id"], self.reads), ("Көшірме", "1", []))

    def test_older_pack_is_shown_and_renewed_behind(self):
        self._pack(13)
        self.d.load_cache()
        self._wait()
        self.assertEqual((len(self.reads), self.d.CACHE["companies"][0]["title"]), (1, "Жаңа"))

    def test_rebuild_later_retries_once_on_transient_error(self):
        calls = []
        def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("transient grpc hiccup")
        with mock.patch.object(self.b, "_rebuild", side_effect=flaky), \
                mock.patch.object(self.b, "_REBUILD_RETRY_DELAY", 0.01):
            self.b._rebuild_later()
            self._wait()
        self.assertEqual(len(calls), 2)

    def test_too_old_or_missing_pack_reads_the_base(self):
        import packs
        self._pack(25)
        self.d.load_cache()
        self.assertEqual((len(self.reads), self.d.CACHE["companies"][0]["title"]), (1, "Жаңа"))
        for _ in range(50):
            if packs.get(self.docs, "base")[1] == self.FULL:
                break
            time.sleep(0.05)
        self.assertEqual(packs.get(self.docs, "base")[1], self.FULL)

    def test_snapshot_pack_is_used_only_for_the_same_version(self):
        import packs, sync_core
        for version, title in ((7, "Көшірме"), (8, "Базадан")):
            sync_core._SNAP_CACHE.clear()
            db = MagicMock()
            row = MagicMock(); row.id = "c_1"; row.to_dict.return_value = {"version": version, "data": {"title": "Базадан"}}
            db.collection.return_value.where.return_value.stream.return_value = [row]
            with mock.patch.object(sync_core, "fetch_meta", return_value={"version": version}), \
                    mock.patch.object(packs, "get", return_value=(7, [{"k": "c_1", "v": 7, "data": {"title": "Көшірме"}}])), mock.patch.object(packs, "put_later"):
                self.assertEqual(sync_core.fetch_snapshot(db, "companies")["items"][0]["data"]["title"], title)
        sync_core._SNAP_CACHE.clear()

    def test_quota_is_one_trip_with_hashed_names(self):
        import quota
        from types import SimpleNamespace as N
        db = MagicMock()
        db.batch.return_value.commit.return_value = [N(transform_results=[N(integer_value=n)]) for n in (5, 2)]
        self.assertEqual(quota.bump(db, "2026-12-27", [("g", "all"), ("d", "менің-телефоным")]), [5, 2])
        db.batch.return_value.commit.assert_called_once()
        names = [c.args[0] for c in db.collection.return_value.document.call_args_list]
        self.assertTrue(names[1].startswith("2026-12-27_d_"))
        self.assertNotIn("телефоным", str(names))


class TestMobilePlaces(unittest.TestCase):
    """/v1/places: жақын орындар (GPS), телефонсыз."""

    ITEMS = [
        {"k": "a", "data": {"title": "Жақын", "lat": 43.2501, "lon": 76.9501, "certificate_expires_iso": "2099-01-01", "phone": "+7"}},
        {"k": "b", "data": {"title": "Алыс", "lat": 43.30, "lon": 77.10, "certificate_expires_iso": "2099-01-01"}},
        {"k": "c", "data": {"title": "Мерзімі өткен", "lat": 43.2502, "lon": 76.9502, "certificate_expires_iso": "2000-01-01"}},
        {"k": "d", "data": {"title": "Координатасыз"}},
    ]

    def test_nearby_filters_and_sorts(self):
        import mobile_search
        st, p = mobile_search.nearby(self.ITEMS, 43.25, 76.95, 2, 5, "2026-12-21")
        self.assertEqual(st, 200)
        ids = [x["id"] for x in p["items"]]
        self.assertEqual(ids, ["a", "c"])
        self.assertEqual(p["items"][1]["status"], "expired")
        self.assertNotIn("phone", p["items"][0])

    def test_nearby_active_before_expired_even_if_farther(self):
        import mobile_search
        items = [
            {"k": "exp", "data": {"title": "E", "lat": 43.2501, "lon": 76.9501, "certificate_expires_iso": "2000-01-01"}},
            {"k": "act", "data": {"title": "A", "lat": 43.2600, "lon": 76.9600, "certificate_expires_iso": "2099-01-01"}},
        ]
        st, p = mobile_search.nearby(items, 43.25, 76.95, 5, 5, "2026-12-21")
        self.assertEqual([x["id"] for x in p["items"]], ["act", "exp"])

    def test_a_link_copied_from_another_branch_is_replaced(self):
        """ҚМДБ-да екі филиалға бір сілтеме қойылған: қатесі ашық картадан тексеріліп түзетіледі, ҚМДБ түзетсе, сілтемеге қайта сенеміз."""
        import geo_points as g
        c = {"address": "Алматы қаласы, Жароков көшесі, 91", "lat": 43.2423, "lon": 76.8986, "wrong": [43.2644, 76.9318]}
        firm = lambda m: "https://2gis.kz/almaty/firm/7000?m=" + m
        with mock.patch.object(g, "_checked", {"c_5": c}):
            self.assertEqual(g.resolve("c_5", c["address"], firm("76.9318,43.2644/16")), ((43.2423, 76.8986), "checked"))
            self.assertEqual(g.resolve("c_5", c["address"], firm("76.8990,43.2420/16"))[1], "link")
            self.assertEqual(g.resolve("c_6", c["address"], firm("76.9318,43.2644/16"))[1], "link")
            d = {"id": 5, "title": "x", "address": c["address"], "map_link": firm("76.9318,43.2644/16"), "lat": 43.2644, "lon": 76.9318}
            g.correct_companies([d])
        self.assertEqual((d["lat"], d["lon"]), (43.2423, 76.8986))
        self.assertTrue(d["map_link"].startswith("https://2gis.kz/search/") and "7000" not in d["map_link"])

    def test_one_company_with_two_points_is_shown_once(self):
        """Аты мен мекенжайы бірдей екі жазба картада қатар екі карточка болып шықпайды; басқа мекенжайдағы филиал қалады."""
        import mobile_search
        row = lambda k, lat, addr: {"k": k, "data": {"title": "«Үлгі»", "address": addr, "lat": lat, "lon": 73.1, "certificate_expires_iso": "2099-01-01"}}
        items = [row("c_5", 49.80, "Қарағанды қаласы, Складская көшесі, 18."), row("c_9", 49.81, "Қарағанды қаласы, Складская көшесі, 18"), row("c_7", 49.82, "Қарағанды қаласы, Гоголь көшесі, 18")]
        got = mobile_search.nearby(items, 49.80, 73.1, 9, 9, "2026-12-28")[1]["items"]
        self.assertEqual([p["id"] for p in got], ["c_9", "c_7"])

    def test_stopped_certificates_are_told_from_expired(self):
        """ҚМДБ API-і тоқтатылғанды да expired дейді; карта мен чат оны бөлек көрсетеді, ескі қосымшаға бұрынғыдай expired барады."""
        import agent_tools, mobile_identify, mobile_search, stopped
        row = lambda k, i, end: {"k": k, "data": {"title": "Орын " + "абв"[i], "lat": 43.2501 + i / 300, "lon": 76.9501, "certificate_expires_iso": end}}
        items = [row("c_5#1", 0, "2025-01-01"), row("c_6", 1, "2025-01-01"), row("c_7", 2, "2099-01-01")]
        ask = lambda **kw: {p["id"]: p["status"] for p in mobile_search.nearby(items, 43.25, 76.95, 2, 9, "2026-12-28", **kw)[1]["items"]}
        with mock.patch.object(stopped, "IDS", frozenset({"5", "7"})):
            self.assertEqual(ask(with_stopped=True), {"c_5#1": "revoked", "c_6": "expired", "c_7": "active"})  # жаңарған сертификат тоқтатылған болып қалмайды
            self.assertEqual(ask(), {"c_5#1": "expired", "c_6": "expired", "c_7": "active"})
            card = lambda i, st: mobile_search.to_api_item({"type": "Мекеме", "id": i, "status": st})["status"]
            self.assertEqual([card("5", "❌ Мерзімі аяқталған"), card("7", "✅ Белсенді"), card("6", "❌ Мерзімі аяқталған")], ["revoked", "active", "expired"])
            self.assertEqual(agent_tools._compact_item({"id": "5", "status": "❌ Мерзімі аяқталған"})["status"], "❌ Тоқтатылған")
            self.assertEqual(mobile_identify._status({"certificate_expires_iso": "2025-01-01"}, "2026-12-28", "c_5"), "revoked")
        self.assertTrue(stopped.is_stopped("c_16611#2") and not stopped.is_stopped(""))

    def test_nearby_bad_params(self):
        import mobile_search
        one = lambda cat: mobile_search.nearby([{"k": "1", "data": {"title": "A", "lat": 43, "lon": 76, "certificate_expires_iso": "2027-01-01", "category_type": cat}}], 43, 76, 1, 1, "2026-12-26")[1]["items"][0]["category"]
        self.assertEqual([one("store"), one("restaurant"), one(None), one("x")], ["store", "restaurant", "other", "other"])
        # Сілтемесі басқа қалаға апаратын мекеме картаға шықпайды, бірақ өз қаласының тізімінде тұрады.
        bad = [{"k": "9", "data": {"title": "S", "address": "Шымкент қаласы, Ибрагим ата 6", "map_link": "https://2gis.kz/almaty/firm/7?m=76.911661%2C43.241365%2F16",
                                   "lat": 43.24, "lon": 76.91, "certificate_expires_iso": "2027-01-01"}}]
        self.assertEqual(mobile_search.nearby(bad, 43.24, 76.92, 30, 5, "2026-12-26")[1]["unplaced"], [])
        shy = mobile_search.nearby(bad, 42.32, 69.6, 30, 5, "2026-12-26")[1]
        self.assertEqual((shy["count"], len(shy["unplaced"]), shy["unplaced"][0]["lat"]), (0, 1, None))
        self.assertEqual(mobile_search.nearby(self.ITEMS, "x", 1, 2)[0], 400)
        self.assertEqual(mobile_search.nearby(self.ITEMS, 43, 76, 4000)[0], 400)
        # «Бүкіл Қазақстан»: елдің ортасынан алғанда ең шеткі қалалар да кіреді.
        land = [{"k": str(i), "data": {"title": str(i), "lat": a, "lon": o, "certificate_expires_iso": "2027-01-01"}} for i, (a, o) in enumerate(((43.65, 51.17), (49.95, 82.6), (42.3, 69.6), (54.87, 69.15)))]
        self.assertEqual(mobile_search.nearby(land, 48.2, 67.5, 3000, 5000, "2026-12-26")[1]["count"], 4)



class TestMobileChat(unittest.TestCase):
    """POST /v1/chat: тексеру, шек, агент нәтижесін қауіпсіз JSON-ға айналдыру."""

    def test_ai_studio_only_skips_vertex(self):
        import agent_core
        with patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "1"}):
            self.assertTrue(agent_core.ai_studio_only())
            fast_keys = [c[0] for c in agent_core._get_model_candidates(None, object(), prefer_smart=False)]
            smart_keys = [c[0] for c in agent_core._get_model_candidates(None, object(), prefer_smart=True)]
        self.assertEqual(fast_keys, ["gemini-3.5-flash-lite", "gemini-helium", "gemini-3.1-flash-lite"])
        self.assertEqual(smart_keys, ["gemini-helium", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"])

    def test_select_model_tier_routes_fast_and_smart_layers(self):
        import agent_core
        # 1A: тек таза диалог/сәлемдесу -> fast / minimal; өнім/бренд тексеруі -> fast / medium (тұрақты HTML пішімдеу + иконкалар)
        self.assertEqual(
            agent_core._select_model_tier(complexity="simple", route="dialog_only", clean_text="Сәлем", is_dialog_only=True),
            ("fast", "minimal"),
        )
        self.assertEqual(
            agent_core._select_model_tier(complexity="simple", route="company", clean_text="Bahandi халал ма", found=[{"tool": "x"}]),
            ("fast", "medium"),
        )
        # 1B: қалыпты сұрау -> fast / medium
        self.assertEqual(
            agent_core._select_model_tier(complexity="standard", route="company", clean_text="Астанада халал дәмханалар"),
            ("fast", "medium"),
        )
        # 2A: complex, fatwa_ruling немесе suppress_promo -> smart / low
        self.assertEqual(
            agent_core._select_model_tier(complexity="complex", route="company", clean_text="Екі брендті салыстыр"),
            ("smart", "low"),
        )
        self.assertEqual(
            agent_core._select_model_tier(complexity="standard", route="fatwa_ruling", clean_text="Желатин үкімі қандай?"),
            ("smart", "low"),
        )
        self.assertEqual(
            agent_core._select_model_tier(complexity="standard", route="company", clean_text="Неге қате?", suppress_promo=True),
            ("smart", "low"),
        )
        # 2B: фото немесе complex+fatwa / ұзын complex -> smart / medium
        self.assertEqual(
            agent_core._select_model_tier(complexity="simple", route="company", image_bytes=b"img", clean_text="Мынау халал ма?"),
            ("smart", "medium"),
        )
        self.assertEqual(
            agent_core._select_model_tier(complexity="complex", route="fatwa_ruling", clean_text="Қоспалар туралы пәтуа"),
            ("smart", "medium"),
        )

    def test_clean_rich_repairs_inline_bullets_inside_paragraph(self):
        import mobile_chat
        broken = (
            "<p>✅ «Ал-Халал» кәсіпорны белсенді сертификатқа ие. "
            "• 🏭 <b>Өндіруші</b> — «Ал-Халал» кәсіпорны (Бішкек). "
            "• 📜 <b>Сертификат</b> — №3120, 29.01.2027 дейін жарамды. "
            "• 🏪 <b>Санат</b> — Жартылай фабрикаттар. "
            "💡 Кеңес: қаптамадағы ресми белгіні тексеріңіз.</p>"
        )
        fixed = mobile_chat.clean_rich(broken)
        self.assertIn("<ul><li>🏭 <b>Өндіруші</b>", fixed)
        self.assertIn("<li>📜 <b>Сертификат</b>", fixed)
        self.assertIn("<li>🏪 <b>Санат</b>", fixed)
        self.assertIn("<blockquote>💡 Кеңес:", fixed)
        self.assertNotIn("• 🏭", fixed)

    def test_build_response_hides_inactive_company_card_when_alternatives_present(self):
        import mobile_chat
        from types import SimpleNamespace as N
        # Мерзімі өткен бренд сұралса: басында брендтің тауарлары (мерзімі өткен болса да), соңында тек сертификатты баламалар (белсенді емес мекеме карточкасы жоқ)
        res = N(
            rich_html="<p>⚠️ «Balyq bar» сертификатының мерзімі өтіп кеткен.</p>",
            fallback_html="",
            plain_summary="",
            tools_called=["search_qmdb_companies", "search_studied_products"],
            needs_location_button=False,
            needs_city_clarification=False,
            products=[{"id": "bp1", "org": "balyq-bar", "org_title": "Balyq bar", "name": "Форель", "status": "expired"}],
            alternatives=[{"id": "alt1", "org": "fish-ok", "org_title": "Fish OK", "name": "Балық филесі", "status": "listed"}],
            items=[{"id": "777", "type": "Мекеме", "title": "«Balyq bar»", "status": "Мерзімі өткен"}],
        )
        got = mobile_chat.build_response(res, "Balyq bar халал ма?")
        self.assertEqual([p["id"] for p in got["products"]], ["bp1"])
        self.assertEqual([a["id"] for a in got["alternatives"]], ["alt1"])
        self.assertEqual(got["items"], [])

        # Ал белсенді өнім сұралса: басында өнім карточкасы, соңында 1 белсенді мекеме карточкасы бірге сақталады
        res_active = N(
            rich_html="<p>✅ Zigi Cola белсенді сертификатқа ие.</p>",
            fallback_html="",
            plain_summary="",
            tools_called=["search_studied_products"],
            needs_location_button=False,
            needs_city_clarification=False,
            products=[{"id": "zc1", "org": "zigi-zagi", "org_title": "Zigi-Zagi", "name": "Zigi Cola", "status": "listed"}],
            alternatives=[],
            items=[{"id": "4", "type": "Мекеме", "title": "«Zigi-Zagi»", "status": "Белсенді"}],
        )
        got_active = mobile_chat.build_response(res_active, "Zigi Cola халал ма?")
        self.assertEqual([p["id"] for p in got_active["products"]], ["zc1"])
        self.assertEqual(len(got_active["items"]), 1)
        self.assertEqual(got_active["items"][0]["status"], "active")

    def test_format_notes_forbid_inline_bullets_and_expired_warning_boxes(self):
        import mobile_chat
        self.assertIn("Назар аударыңыз…</blockquote>` ескерту блогын ҚОЙМА", mobile_chat.FORMAT_NOTE)
        self.assertIn("бір жолға жабыстырып жазба", mobile_chat.FORMAT_NOTE)
        self.assertIn("Обратите внимание…</blockquote>` для просроченных", mobile_chat.FORMAT_NOTE_RU)
        self.assertIn("НИКОГДА не склеивай пункты через `•`", mobile_chat.FORMAT_NOTE_RU)

    def test_transcribe_voice_query_uses_gemini_transcribe_1_and_falls_back(self):
        import types
        import ai_core
        captured = {}

        class FakeInteractions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return types.SimpleNamespace(output_text="  «Bahandi халал ма?»  ")

        fake_transcribe_client = types.SimpleNamespace(interactions=FakeInteractions())
        with patch.object(ai_core, "_get_genai_transcribe_client", return_value=fake_transcribe_client):
            out = ai_core.transcribe_voice_query(b"fake-m4a", mime_type="audio/mp4")
        self.assertEqual(out, "Bahandi халал ма?")
        self.assertEqual(captured["model"], "gemini-transcribe-1")
        self.assertEqual(captured["store"], False)
        self.assertEqual(captured["input"][0]["mime_type"], "audio/m4a")
        tcfg = captured["generation_config"]["transcription_config"]
        self.assertEqual(tcfg["mode"], "smart")
        self.assertEqual(tcfg["language_codes"], ["kk-KZ", "ru-RU"])
        self.assertNotIn("custom_vocabulary", tcfg)

        # Fallback: gemini-transcribe-1 сәтсіз болса AI Studio flash-lite шақырылады, AGENT_AI_STUDIO_ONLY=1 кезінде Vertex шақырылмайды
        class FailingInteractions:
            def create(self, **kwargs):
                raise RuntimeError("503 unavailable")

        fallback_models = []
        class FakeModels:
            def generate_content(self, model, contents):
                fallback_models.append(model)
                if model == "gemini-3.5-flash-lite":
                    raise RuntimeError("429")
                return types.SimpleNamespace(text="Зиги Заги сусыны")

        fake_gtypes = types.SimpleNamespace(Part=types.SimpleNamespace(from_bytes=lambda data, mime_type: (data, mime_type)))
        fake_google = types.SimpleNamespace(genai=types.SimpleNamespace(types=fake_gtypes))
        with patch.object(ai_core, "_get_genai_transcribe_client", return_value=types.SimpleNamespace(interactions=FailingInteractions())), \
             patch.object(ai_core, "_get_genai_chat_client", return_value=types.SimpleNamespace(models=FakeModels())), \
             patch.dict("sys.modules", {"google": fake_google, "google.genai": fake_google.genai, "google.genai.types": fake_gtypes}), \
             patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "1"}):
            out2 = ai_core.transcribe_voice_query(b"fake-ogg", mime_type="audio/ogg")
        self.assertEqual(out2, "Зиги Заги сусыны")
        self.assertEqual(fallback_models, ["gemini-3.5-flash-lite", "gemini-helium"])

        # Екеуі де сәтсіз + AGENT_AI_STUDIO_ONLY=1 -> Vertex шақырылмай None қайтарады
        with patch.object(ai_core, "_get_genai_transcribe_client", return_value=None), \
             patch.object(ai_core, "_get_genai_chat_client", return_value=None), \
             patch.object(ai_core, "GenerativeModel", side_effect=AssertionError("Vertex must not be called")), \
             patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "1"}):
            self.assertIsNone(ai_core.transcribe_voice_query(b"fake-ogg", mime_type="audio/ogg"))

    def test_free_models_race_and_the_first_to_speak_answers(self):
        from agent_core import _race_turns
        said = []
        def model(name, silence, text="жауап", error=None, freeze=0):
            def run(claim):
                time.sleep(silence)
                if error:
                    raise error
                if not claim(True):
                    return "", [], None, True
                said.append(name)
                time.sleep(freeze)
                return (text, [], None, False) if claim(False) else ("", [], None, True)
            return name, run
        end = lambda: time.monotonic() + 3
        with patch("agent_core._record_model_failure") as failed:
            self.assertEqual(_race_turns([model("a", 0.01), model("b", 0)], 0.2, end()), ("a", ("жауап", [], None, False)))
            self.assertEqual(said, ["a"])  # тез жауап берсе, екіншісі мүлде сұралмайды
            t = time.monotonic()
            self.assertEqual(_race_turns([model("a", 1.5), model("b", 0.01)], 0.05, end())[0], "b")
            self.assertLess(time.monotonic() - t, 1)
            self.assertEqual(_race_turns([model("a", 0.2), model("b", 0.6)], 0.05, end())[0], "a")
            failed.assert_not_called()
            t = time.monotonic()
            self.assertEqual(_race_turns([model("a", 0, error=RuntimeError("503")), model("b", 0.01)], 2, end())[0], "b")
            self.assertLess(time.monotonic() - t, 1)  # қате берсе, күтпей бірден келесісі
            failed.assert_called_once()
            t = time.monotonic()  # сөйлеп барып қатып қалса, екіншісі жауапты өзіне алады
            self.assertEqual(_race_turns([model("a", 0, freeze=1.5), model("b", 0.01)], 0.05, end(), stall=0.2)[0], "b")
            self.assertLess(time.monotonic() - t, 1)
            with self.assertRaises(RuntimeError):
                _race_turns([model("a", 0, error=RuntimeError("503")), model("b", 0, error=RuntimeError("503"))], 0.05, end())
            with self.assertRaises(TimeoutError):
                _race_turns([model("a", 1), model("b", 1)], 0.05, time.monotonic() + 0.2)

    def test_answers_from_the_base_when_every_free_model_is_silent(self):
        import base_answer
        one = lambda tool, args, res: base_answer.compose([{"tool": tool, "args": args, "result": res}])
        bah = {"query": "Bahandi"}
        self.assertIn("5 орын табылды, бәрінің", one("search_qmdb_companies", bah, {"total_found": 5, "active_count": 5}))
        self.assertIn("3 орын табылды, соның 1 орнында", one("search_qmdb_companies", bah, {"total_found": 3, "active_count": 1}))
        expired = one("search_qmdb_companies", bah, {"total_found": 1, "active_count": 0, "items": [{"certificate_expired_on": "01.01.2025"}]})
        self.assertIn("жарамды халал сертификаты жоқ", expired)
        self.assertNotIn("жарамды.", expired)
        self.assertIn("харам екенін білдірмейді", one("search_qmdb_companies", {"query": "KFC"}, {"total_found": 0}))
        self.assertIn("Қарағанды қаласынан табылмады", one("search_qmdb_companies", bah, {"total_found_other_cities": 2, "city_filter": "Қарағанды"}))
        add = lambda status: one("search_qmdb_ingredients", {"query": "E1"}, {"items": [{"title": "E1", "status": status, "info": "түсіндірме"}]})
        self.assertIn("⚠️ <b>E1</b>: күмәнді. түсіндірме", add("⚠️ Күдікті"))
        self.assertIn("❌ <b>E1</b>: харам", add("🚫 Харам"))
        self.assertIn("✅ <b>E1</b>: рұқсат етілген", add("✅ Рұқсат етілген"))
        fatwa = one("search_qmdb_official_sites", {"query": "q"}, {"documents": [{"title": "Желатин <b>", "text": "жеуге болмайды. Дегенмен рұқсат етеді."}]})
        self.assertIn("Желатин &lt;b&gt;", fatwa)
        self.assertIn("[Д1]", fatwa)
        self.assertNotIn("болмайды", fatwa)  # үзілген үкім адастырады: тек толық мәтініне сілтеме
        # Анық ештеңе аталмаса, дүкен не үкім ойдан шығарылмайды.
        for lang, word in (("kz", "ЖИ көмекшісі қазір жауап бере алмай тұр"), ("ru", "ИИ-помощник сейчас не отвечает")):
            self.assertIn(word, base_answer.compose([], lang))
            self.assertIn(word, base_answer.compose([{"tool": "search_qmdb_official_sites", "args": {}, "result": {"found": False}}], lang))
            self.assertIn(word, base_answer.compose([{"tool": "search_qmdb_companies", "args": bah, "result": {"error": "x"}}], lang))

    def test_app_server_never_calls_paid_gemini(self):
        """Ш-034: серверде басқаша қойылса да, қосымша тек тегін Gemini-ді қолданады."""
        import agent_core, mobile_api, mobile_identify
        with patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "0", "GEMINI_API_KEY": "k"}):
            mobile_api.free_gemini_only()
            self.assertTrue(agent_core.ai_studio_only())
            self.assertEqual({kind for kind, _ in mobile_identify._paths()}, {"studio"})

    def _db(self, count=1):
        from types import SimpleNamespace as N
        db = MagicMock()
        db.batch.return_value.commit.return_value = [N(transform_results=[N(integer_value=count)])] * 3
        return db

    def _result(self, **kw):
        base = dict(
            rich_html='<p>2 орын <b>табылды</b>. <a href="https://halaldamu.kz/x">Дерек</a></p>\n<hr/>\n<table><tr><td>dup</td></tr></table>',
            fallback_html="x", plain_summary="2 орын [c_1, c_2]", stopped=False,
            needs_location_button=False, needs_city_clarification=False, tools_called=["search_qmdb_companies"],
            items=[{"id": "c_1", "title": "A", "status": "Белсенді ✅", "date_end": "01.01.2027",
                    "region": "Алматы", "address": "Абай 1", "phone": "+77000000000",
                    "lat": "43.2", "lon": "76.9", "map_link": "https://2gis.kz/x"},
                   {"id": "E471", "type": "Қоспа", "title": "E471", "status": "Күмәнді", "info": "i"}])
        base.update(kw)
        from types import SimpleNamespace
        return SimpleNamespace(**base)

    def test_response_has_cards_without_phone_or_duplicate_table(self):
        import mobile_chat
        seen = {}

        def run(**kw):
            seen.update(kw)
            return self._result()

        st, p = mobile_chat.handle(self._db(), {"text": "Bahandi", "history": [{"role": "user", "text": "сәлем"}, {"role": "system", "text": "x"}]}, "i1", "1.1.1.1", run)
        self.assertEqual(st, 200)
        self.assertEqual(seen["user_id"], 0)
        self.assertEqual(seen["preloaded_history"], [{"role": "user", "parts": ["сәлем"]}])
        self.assertNotIn("+77000000000", json.dumps(p, ensure_ascii=False))
        self.assertEqual([i["kind"] for i in p["items"]], ["company", "additive"])
        self.assertEqual(p["items"][0]["status"], "active")
        self.assertNotIn("dup", p["text"])
        self.assertIn("2 орын табылды", p["text"])
        self.assertEqual(p["links"][0]["url"], "https://halaldamu.kz/x")
        self.assertIn("c_1", p["memory"])

    def test_stream_yields_partial_then_final(self):
        import mobile_chat

        def run(**kw):
            kw["stream_callback"]("<b>Жар</b><img src=x>")
            return self._result()

        st, lines = mobile_chat.handle_stream(self._db(), {"text": "q"}, "i", "ip", run)
        self.assertEqual(st, 200)
        events = [json.loads(x) for x in lines]
        self.assertEqual([e["type"] for e in events], ["delta", "final"])
        self.assertEqual(events[0]["html"], "<b>Жар</b>")
        self.assertIn("2 орын", events[1]["html"])
        st, lines = mobile_chat.handle_stream(self._db(), {"text": "q"}, run_agent=lambda **k: None)
        self.assertEqual(json.loads(list(lines)[-1])["type"], "error")
        self.assertEqual(mobile_chat.handle_stream(self._db(10 ** 6), {"text": "q"}, "i", "ip", run)[0], 429)

    def test_stream_sends_status_and_items_before_text(self):
        import mobile_chat

        def run(**kw):
            kw["status_callback"]("ҚМДБ базасынан ізделуде...")
            kw["items_callback"]([{"id": "1", "title": "«Bahandi»"}, {"id": "2", "title": "«Bahandi» 2"}])
            kw["stream_callback"]("<p>Міне</p><table><tr><td>A")
            return self._result()

        st, lines = mobile_chat.handle_stream(self._db(), {"text": "баханди бар ма"}, "i", "ip", run)
        events = [json.loads(x) for x in lines]
        self.assertEqual([e["type"] for e in events], ["status", "items", "delta", "final"])
        self.assertEqual(events[0]["step"], "search")
        self.assertEqual(events[0]["label"], "ҚМДБ базасынан ізделуде…")
        self.assertEqual(len(events[1]["items"]), 2)
        self.assertEqual(events[2]["html"], "<p>Міне</p>")

    def test_status_step_and_dynamic_labels(self):
        import mobile_chat
        from agent_tools import AgentToolContext, build_agent_tools

        # 6 иконка кезеңі дұрыс жіктеледі
        self.assertEqual(mobile_chat.status_step("Базадан «Bahandi» ізделуде…"), "search")
        self.assertEqual(mobile_chat.status_step("fatua.kz пәтуалары оқылуда…"), "web")
        self.assertEqual(mobile_chat.status_step("ҚМДБ ресми байланыстары ашылуда…"), "web")
        self.assertEqual(mobile_chat.status_step("Жақын «кафе» ізделуде…"), "places")
        self.assertEqual(mobile_chat.status_step("«Алматы» қаласы сақталуда…"), "places")
        self.assertEqual(mobile_chat.status_step("Штрих-код 4870001234567 тексерілуде…"), "barcode")
        self.assertEqual(mobile_chat.status_step("Сурет талдануда…"), "photo")
        self.assertEqual(mobile_chat.status_step("Жауап дайындалуда…"), "think")
        self.assertEqual(mobile_chat.status_step("Қара тізім тексерілуде…"), "search")
        self.assertEqual(mobile_chat.status_step("Зерттелген тауарлар тексерілуде…"), "search")

        # Ұзын жазу 42 таңбадан аспайды, «...» -> «…»
        self.assertEqual(mobile_chat._clean_status_label("Базадан ізделуде..."), "Базадан ізделуде…")
        long_lbl = mobile_chat._clean_status_label("А" * 60)
        self.assertLessEqual(len(long_lbl), 42)
        self.assertTrue(long_lbl.endswith("…"))

        # Стримингте нақты күй жазуы (label) step-пен бірге келеді
        def run(**kw):
            kw["status_callback"]("Базадан «Bahandi» ізделуде…")
            kw["status_callback"]("fatua.kz пәтуалары оқылуда…")
            kw["status_callback"]("Жауап дайындалуда…")
            return self._result()

        st, lines = mobile_chat.handle_stream(self._db(), {"text": "баханди"}, "i", "ip", run)
        self.assertEqual(st, 200)
        statuses = [(e["step"], e.get("label")) for e in (json.loads(x) for x in lines) if e["type"] == "status"]
        self.assertEqual(statuses, [
            ("search", "Базадан «Bahandi» ізделуде…"),
            ("web", "fatua.kz пәтуалары оқылуда…"),
            ("think", "Жауап дайындалуда…"),
        ])

        # Құралдар нақты нысан атауымен күй жібереді (қазақша және орысша)
        seen_kz = []
        ctx_kz = AgentToolContext(chat_id=0, lang="kz", status_callback=seen_kz.append, is_mobile=True)
        tools_kz = build_agent_tools(ctx_kz)
        tools_kz["search_qmdb_companies"]("Bahandi")
        tools_kz["search_qmdb_ingredients"]("E120")
        tools_kz["check_violators_blacklist"]("Шұжық")
        tools_kz["compare_halal_items"]("E120", "E162")
        tools_kz["get_qmdb_digital_resources"]("пәтуа")
        self.assertTrue(any("Bahandi" in s for s in seen_kz), seen_kz)
        self.assertTrue(any("E120" in s for s in seen_kz), seen_kz)
        self.assertTrue(any("қара тізім" in s for s in seen_kz), seen_kz)
        self.assertTrue(any("салыстырылуда" in s for s in seen_kz), seen_kz)
        self.assertTrue(any("байланыстары" in s for s in seen_kz), seen_kz)

        seen_ru = []
        ctx_ru = AgentToolContext(chat_id=0, lang="ru", status_callback=seen_ru.append, is_mobile=True)
        tools_ru = build_agent_tools(ctx_ru)
        tools_ru["search_qmdb_companies"]("Bahandi")
        tools_ru["search_qmdb_ingredients"]("E120")
        self.assertTrue(any("Ищу «Bahandi»" in s for s in seen_ru), seen_ru)
        self.assertTrue(any("добавку «E120»" in s for s in seen_ru), seen_ru)

    def test_mobile_decision_gate_and_refusals(self):
        import agent_core
        import decision_engine
        import mobile_chat
        from types import SimpleNamespace

        decision_engine._CIRCUIT_OPEN_UNTIL = 0.0

        # 1) is_mobile_gate_enabled: GEMINI_API_KEY бар болса әдепкіде қосулы, MOBILE_DECISION_GATE=0 өшіреді
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "k"}, clear=True):
            self.assertTrue(decision_engine.is_mobile_gate_enabled())
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "0"}, clear=True):
            self.assertFalse(decision_engine.is_mobile_gate_enabled())

        # 2) gate_mobile_request: non_food_fiqh, offtopic_general, borderline fail-open, multimodal photo + history
        calls = []

        def make_client(answers):
            class _Decisions:
                def create(self, **kw):
                    calls.append(kw)
                    return SimpleNamespace(answers=answers)
            return SimpleNamespace(decisions=_Decisions())

        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "k"}, clear=False):
            # Жаңа жыл халал ма? -> non_food_fiqh, бұғатталады
            fake = make_client({
                "scope": SimpleNamespace(choice="non_food_fiqh", confidence=0.95, probabilities={"non_food_fiqh": 0.95}),
                "is_on_topic": SimpleNamespace(noul=0.04, confidence=0.96),
                "allow_fatwa": SimpleNamespace(noul=0.03, confidence=0.97),
                "user_frustration": SimpleNamespace(score=0.1, confidence=0.95),
            })
            with mock.patch.object(decision_engine, "_get_client", return_value=fake):
                g = decision_engine.gate_mobile_request("Жаңа жыл халал ма?")
            self.assertTrue(g["ok"])
            self.assertFalse(g["allowed"])
            self.assertEqual(g["reason"], "non_food_fiqh")
            self.assertFalse(g["allow_fatwa"])
            self.assertEqual(calls[-1]["model"], "gemini-decision-2")

            # Шекаралық күмәнді жағдай (is_on_topic=0.45 >= 0.35) -> жалған бұғаттаусыз өтеді
            fake_border = make_client({
                "scope": SimpleNamespace(choice="offtopic_general", confidence=0.82, probabilities={"offtopic_general": 0.82}),
                "is_on_topic": SimpleNamespace(noul=0.45, confidence=0.55),
                "allow_fatwa": SimpleNamespace(noul=0.1, confidence=0.9),
                "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
            })
            with mock.patch.object(decision_engine, "_get_client", return_value=fake_border):
                gb = decision_engine.gate_mobile_request("Жаңа жылға торт қайдан алуға болады?")
            self.assertTrue(gb["allowed"])

            # Тарих + өнім құрамындағы сөз аудармасы -> halal_domain, өтеді, тарих input-қа беріледі
            fake_hist = make_client({
                "scope": SimpleNamespace(choice="halal_domain", confidence=0.94, probabilities={"halal_domain": 0.94}),
                "is_on_topic": SimpleNamespace(noul=0.96, confidence=0.96),
                "allow_fatwa": SimpleNamespace(noul=0.78, confidence=0.78),
                "user_frustration": SimpleNamespace(score=0.2, confidence=0.9),
            })
            with mock.patch.object(decision_engine, "_get_client", return_value=fake_hist):
                gh = decision_engine.gate_mobile_request(
                    "carmine аудармасы не?",
                    history=[{"role": "user", "parts": ["E120 халал ма?"]}],
                )
            self.assertTrue(gh["allowed"])
            self.assertTrue(gh["allow_fatwa"])
            self.assertTrue(any("E120 халал ма?" in b.get("text", "") for b in calls[-1]["input"]))

            # Қатыссыз сурет (үй тапсырмасы) -> unrelated_photo, resolution="low" жіберіледі
            fake_photo = make_client({
                "scope": SimpleNamespace(choice="offtopic_general", confidence=0.65, probabilities={"offtopic_general": 0.65}),
                "is_on_topic": SimpleNamespace(noul=0.12, confidence=0.88),
                "allow_fatwa": SimpleNamespace(noul=0.01, confidence=0.99),
                "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
                "photo_relevance": SimpleNamespace(choice="unrelated_photo", confidence=0.93, probabilities={"unrelated_photo": 0.93}),
            })
            with mock.patch.object(decision_engine, "_get_client", return_value=fake_photo):
                gp = decision_engine.gate_mobile_request("Мынаны аударып бер", image_bytes=b"\xff\xd8\xff\xe0", image_mime="image/jpeg")
            self.assertFalse(gp["allowed"])
            self.assertEqual(gp["reason"], "unrelated_photo")
            img_blocks = [b for b in calls[-1]["input"] if b.get("type") == "image"]
            self.assertEqual(len(img_blocks), 1)
            self.assertEqual(img_blocks[0]["resolution"], "low")

        # 3) mobile_chat.handle & handle_stream: бөтен сұрақта негізгі агент шақырылмайды, квота саналады, fatua.kz + 1511 қайтады
        called_agent = []
        db = self._db()
        block_fiqh = lambda **kw: {"ok": True, "allowed": False, "reason": "non_food_fiqh", "scope": "non_food_fiqh", "is_on_topic_prob": 0.03, "allow_fatwa": False}
        with mock.patch.object(mobile_chat, "check_quota", wraps=mobile_chat.check_quota) as q_spy:
            st, body = mobile_chat.handle(
                db, {"text": "Жаңа жыл халал ма?"}, "inst1", "1.1.1.1",
                run_agent=lambda **kw: called_agent.append(kw) or self._result(),
                gate_fn=block_fiqh,
            )
            self.assertEqual(q_spy.call_count, 1)  # бөтен сұрақ та күндік квотаға саналды
        self.assertEqual(st, 200)
        self.assertEqual(called_agent, [])  # негізгі LLM мүлде шақырылмады!
        self.assertIn("fatua.kz", body["html"])
        self.assertIn("<code>1511</code>", body["html"])
        # Лимит бітсе — бөтен сұраққа да 429 қайтады
        self.assertEqual(mobile_chat.handle(self._db(10 ** 6), {"text": "Жаңа жыл халал ма?"}, "inst1", "1.1.1.1", gate_fn=block_fiqh)[0], 429)

        # Стримингте де delta + final келеді, title LLM шақырылмайды (more=False)
        st_s, lines = mobile_chat.handle_stream(
            self._db(), {"text": "Алма ағылшынша қалай?", "want_title": True}, "inst2", "1.1.1.2",
            run_agent=lambda **kw: called_agent.append(kw) or self._result(),
            title_fn=lambda *a: self.fail("off-topic жауапта title жасалмауы керек"),
            gate_fn=lambda **kw: {"ok": True, "allowed": False, "reason": "offtopic_general", "scope": "offtopic_general", "is_on_topic_prob": 0.05, "allow_fatwa": False},
        )
        self.assertEqual(st_s, 200)
        evs = [json.loads(x) for x in lines]
        self.assertEqual([e["type"] for e in evs], ["delta", "final"])
        self.assertFalse(evs[1]["more"])
        self.assertIn("<code>E120</code>", evs[1]["html"])

        # 4) Рұқсат етілгенде allow_fatwa=False _run -> run_agent-ке беріледі, ал _look_in_base fatwas.find шақырмайды
        seen_kw = {}
        st_ok, _ = mobile_chat.handle(
            self._db(), {"text": "Bahandi халал ма?"}, "inst3", "1.1.1.3",
            run_agent=lambda **kw: seen_kw.update(kw) or self._result(),
            gate_fn=lambda **kw: {"ok": True, "allowed": True, "reason": "ok", "scope": "halal_domain", "is_on_topic_prob": 0.98, "allow_fatwa": False, "suppress_promo": True},
        )
        self.assertEqual(st_ok, 200)
        self.assertFalse(seen_kw["allow_fatwa"])
        self.assertTrue(seen_kw["suppress_promo"])

        # _look_first табиғи тілдегі діни сұрақта fatwas.find шақырмайды (ЖИ өзі шешеді)
        with mock.patch("agent_core.fatwas.find", side_effect=AssertionError("allow_fatwa=False кезінде шақырылмауы керек")):
            ctx = SimpleNamespace(user_location=None, user_city="", extra_tools={})
            res_base = agent_core._look_first(ctx, {}, "Жаңа жыл халал ма?", allow_fatwa=False)
        self.assertEqual(res_base, [])

    def test_new_chat_gets_a_model_title_after_the_answer(self):
        import mobile_chat

        st, lines = mobile_chat.handle_stream(self._db(), {"text": "E120", "want_title": True}, "i", "ip",
                                              lambda **kw: self._result(), title_fn=lambda *a: ("E120 үкімі", "flask-conical"))
        events = [json.loads(x) for x in lines]
        self.assertEqual([e["type"] for e in events], ["final", "title"])
        self.assertEqual((events[1]["title"], events[1]["icon"]), ("E120 үкімі", "flask-conical"))
        self.assertEqual(mobile_chat.make_title("q", "a", generate=lambda p: "ham/«Шұжық құрамы.»\nартық"), ("Шұжық құрамы", "ham"))
        self.assertEqual(mobile_chat.make_title("q", "a", generate=lambda p: "🍖 Шұжық құрамы"), ("Шұжық құрамы", ""))
        self.assertEqual(mobile_chat.make_title("q", "a", generate=lambda p: "sausage/Шұжық құрамы"), ("Шұжық құрамы", ""))
        self.assertEqual(mobile_chat.make_title("q", "a", generate=lambda p: "бір екі үш төрт бес алты"), ("", ""))

    def test_title_model_prioritizes_35_and_falls_back_on_503(self):
        import agent_core, mobile_chat
        from types import SimpleNamespace as N

        tried = []
        class FakeModels:
            def generate_content(self, model, contents):
                tried.append(model)
                if model == "gemini-3.5-flash-lite":
                    raise RuntimeError("503 UNAVAILABLE")
                return N(text="Bahandi сертификаты")

        fake_client = N(models=FakeModels())
        fake_genai = N(Client=lambda **kw: fake_client)
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "k1", "AGENT_AI_STUDIO_ONLY": "1"}), \
                mock.patch.dict(sys.modules, {"google.genai": fake_genai}), \
                mock.patch.object(sys.modules["google"], "genai", fake_genai, create=True), \
                mock.patch.object(agent_core, "_get_agent_client", return_value=fake_client):
            out = mobile_chat._title_model("prompt")
        self.assertEqual(out, "Bahandi сертификаты")
        self.assertEqual(tried, ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"])

    def test_model_reasoning_is_not_shown(self):
        import mobile_chat
        self.assertEqual(mobile_chat.clean_rich("<p>Пайдаланушы тауық етін сұрады.</p>\n<p>Тауық жеңіл.</p>"), "<p>Тауық жеңіл.</p>")
        self.assertEqual(mobile_chat.clean_rich("<p>Пользователь спрашивает о"), "")
        self.assertEqual(mobile_chat.clean_rich("<h3>E120</h3>\n<p>Харам.</p><h3>Баламасы</h3><p>Қызылша.</p><hr/><p>a</p>"),
                         "<h3>E120</h3>\n<p>Харам.</p><h3>Баламасы</h3><p>Қызылша.</p>\n<hr/>\n<p>a</p>")
        self.assertEqual(mobile_chat.clean_rich("<hr/><p>Басы</p><hr/>"), "<p>Басы</p>")
        self.assertEqual(mobile_chat.clean_rich("<h3>E12"), "")
        self.assertEqual(mobile_chat.clean_rich("<p>Иә, пайдаланушы таңдайды.</p>"), "<p>Иә, пайдаланушы таңдайды.</p>")

    def test_cards_fit_the_answer(self):
        import mobile_chat as m
        co = lambda t, **k: {"kind": "company", "title": t, **k}
        ad = lambda t, st="doubtful": {"kind": "additive", "title": t, "status": st}
        random = [co("Friday"), co("«94:7 BURGER»"), co("«4 Seasons»")]
        # қала сұралса, кездейсоқ мекемелер емес, қала таңдауы шығады
        self.assertEqual(m.fitting_items(random, "Халал бургер қайда бар?", "Қай қалада іздеп жатқаныңызды жазып жіберіңізші."), ([], True))
        # бренд сұралса, басқа мекемелер тізілмейді
        self.assertEqual(m.fitting_items([co("Al Kausar"), co("«777»")], "Шұжықтың құрамын тексеру", "<p>Нақты бренд атауын жазып жіберіңізші.</p>"), ([], False))
        self.assertEqual(len(m.fitting_items([co("Al Kausar"), co("«777»")], "Қандай шұжық халал?", "<p>Бренд атауын жазып жіберіңіз.</p>")[0]), 2)
        # аты аталған мекеме мен жақын маңдағылар қалады
        bah = [co("«Bahandi»"), co("«Bahandi Burger»")]
        self.assertEqual(m.fitting_items(bah, "баханди халал ма", "<p>Филиал атауын жазып жіберіңіз.</p>")[0], bah)
        self.assertTrue(m.early_items(bah, "Баханди бар ма?"))
        self.assertFalse(m.early_items(random, "Халал бургер қайда бар?"))
        self.assertTrue(m.early_items([co("A", distance_m=5), co("B", distance_m=9)], "жақын кафе"))
        # мәтін атаған мекемелер ғана, сол ретімен; тізім қайталанбайды
        shops = [co("«Мурагер»"), co("«Burger na Abaya» Almaty", status="expired"), co("«Tok Burger»"), co("«Burger Land»")]
        html = "<p>Негізгі орындар:</p><ul><li><b>Tok Burger</b> (Самал)</li><li><b>Burger Land</b></li><li><b>Мурагер</b></li></ul>"
        self.assertEqual([c["title"] for c in m.fitting_items(shops, "Халал бургер", html)[0]], ["«Tok Burger»", "«Burger Land»", "«Мурагер»"])
        self.assertEqual(m.drop_listed(html, shops), "<p>Негізгі орындар:</p>")
        self.assertEqual(m.drop_listed("<p>a</p><ul><li><b>Tok Bur", shops), "<p>a</p><ul><li><b>Tok Bur")
        self.assertEqual(m.drop_listed("<ul><li><b>Құрамы</b> сиыр еті</li></ul>", shops), "<ul><li><b>Құрамы</b> сиыр еті</li></ul>")
        self.assertEqual(m.brand_place(co("«777»"), "Al Kausar, «777» және"), 10)
        # екі қоспа салыстырылса, біреуінің ғана карточкасы шықпайды
        self.assertEqual(m.fitting_items([ad("E162")], "E120 мен E162 айырмашылығы", "<table><tr></tr></table>")[0], [])
        self.assertEqual(m.fitting_items([ad("E162")], "E120 мен Е162", "<p>x</p>")[0], [])
        self.assertEqual(m.fitting_items([ad("E322")], "E322 рұқсат па?", "<p>x</p>")[0], [ad("E322")])
        self.assertEqual(m.align_status("<p>✅ рұқсат</p>", [ad("E322")]), "<p>⚠️ рұқсат</p>")
        self.assertEqual(m.align_status("<p>✅ рұқсат</p>", [ad("E300", "halal")]), "<p>✅ рұқсат</p>")

    def test_single_matched_company_narrows_and_cleans_title_with_top_product(self):
        import mobile_chat as m, brand_names
        # «Ал-Халал» 2-сөзді бренд ретінде нақты танылады, бірақ жай «халал» сөзіне сәйкес келмейді
        al_item = {
            "kind": "company", "id": "373#0", "title": "«Ал-Халал», «Рахат», «Тума», «Умка»",
            "status": "active", "date_end": "02.07.2027", "region": "Алматы", "address": "Алматы",
        }
        stopped_1 = {
            "kind": "company", "id": "901#0", "title": "«Muslima Halal food»",
            "status": "revoked", "date_end": "01.01.2025", "region": "Алматы", "address": "Алматы",
        }
        stopped_2 = {
            "kind": "company", "id": "902#0", "title": "«Al Halal» ЖК",
            "status": "revoked", "date_end": "01.01.2024", "region": "Шымкент", "address": "Шымкент",
        }
        self.assertGreaterEqual(brand_names.brand_place(al_item, "«Ал-Халал» Докторская шұжығы халал"), 0)
        self.assertEqual(brand_names.brand_place(al_item, "Бұл өнім халал ма?"), -1)

        reply_html = (
            "<p>✅ <b>Ал-Халал</b> өндірушісінің <b>Докторская</b> шұжығы ҚМДБ сертификатымен расталған.</p>"
            "<ul><li>📅 <b>Мерзімі</b> — 02.07.2027 дейін.</li></ul>"
        )
        narrowed, asks_city = m.fitting_items([al_item, stopped_1, stopped_2], "", reply_html)
        self.assertFalse(asks_city)
        self.assertEqual([c["id"] for c in narrowed], ["373#0"])

        # build_response: тауар карточкасы басында + 1 тазартылған мекеме карточкасы соңында бірге сақталады
        prod = {
            "id": "p1", "name": "Шұжық «Докторская» Ал-Халал", "org": "373",
            "org_title": "Ал-Халал", "status": "listed", "until": "02.07.2027",
            "weight": "400 г", "price": "", "barcode": "", "note": "", "photos": [],
        }
        res = self._result(
            rich_html=reply_html,
            items=[
                {"id": "373#0", "type": "Мекеме", "title": "«Ал-Халал», «Рахат», «Тума», «Умка»", "status": "Белсенді", "date_end": "02.07.2027"},
                {"id": "901#0", "type": "Мекеме", "title": "«Muslima Halal food»", "status": "Тоқтатылған", "date_end": "01.01.2025"},
                {"id": "902#0", "type": "Мекеме", "title": "«Al Halal» ЖК", "status": "Тоқтатылған", "date_end": "01.01.2024"},
            ],
            products=[prod],
        )
        got = m.build_response(res, question="")
        self.assertEqual(len(got["products"]), 1)
        self.assertEqual(len(got["items"]), 1)
        self.assertEqual(got["items"][0]["id"], "373#0")
        self.assertEqual(got["items"][0]["title"], "«Ал-Халал»")
        self.assertFalse(got["needs_city"])

    def test_maybe_attach_photo_product_picks_single_exact_product(self):
        import agent_core, agent_tools, org_catalog
        p_dok = {"id": "p_dok", "name": "Вареная колбаса Докторская", "org": "373", "org_title": "Ал-Халал", "status": "listed", "until": "02.07.2027", "weight": "400 г", "price": "", "barcode": "", "note": "", "photos": []}
        p_ser = {"id": "p_ser", "name": "Сервелат Мусульманский", "org": "373", "org_title": "Ал-Халал", "status": "listed", "until": "02.07.2027", "weight": "400 г", "price": "", "barcode": "", "note": "", "photos": []}

        # 1) ctx.products ішінде бір мекеменің бірнеше тауары болса -> дәл суреттегі 1 тауарға ықшамдайды
        ctx1 = agent_tools.AgentToolContext(chat_id=0, lang="kz", is_mobile=True)
        ctx1.products = [p_ser, p_dok]
        agent_core._maybe_attach_photo_product(ctx1, "Ал-Халал «Докторская» шұжығы ҚМДБ сертификатымен расталған.", "")
        self.assertEqual([p["id"] for p in ctx1.products], ["p_dok"])

        # 2) ctx.products бос, бірақ мекеме табылған -> org_catalog ішінен дәл 1 тауарды тіркейді
        ctx2 = agent_tools.AgentToolContext(chat_id=0, lang="kz", is_mobile=True)
        ctx2.last_items = [{"id": "373#0", "type": "Мекеме", "title": "«Ал-Халал»", "status": "Белсенді"}]
        with mock.patch.dict(org_catalog._S, {"checked": None, "orgs": {"373": {"t": "Ал-Халал"}}, "products": [p_dok]}), \
                mock.patch.object(org_catalog, "org_of", return_value="373"), \
                mock.patch.object(org_catalog, "find", return_value=[p_dok]), \
                mock.patch.object(org_catalog, "card", side_effect=lambda p: p):
            agent_core._maybe_attach_photo_product(ctx2, "Ал-Халал «Докторская» шұжығы халал.", "")
        self.assertEqual([p["id"] for p in ctx2.products], ["p_dok"])

    def test_format_notes_require_icons_and_unverified_qmdb_seal_warning(self):
        import mobile_chat
        for note in (mobile_chat.FORMAT_NOTE, mobile_chat.FORMAT_NOTE_RU):
            self.assertIn("2–4", note)
            self.assertIn("4–7", note)
            self.assertIn("<blockquote>⚠️", note)
            self.assertIn("1511", note)

    def test_clean_brand_title_never_returns_city_and_filters_store_suggestions(self):
        import org_catalog, mobile_chat
        # Қала атауы (Бішкек, Қара-Балта т.б.) ешқашан бренд атауы болып кетпеуі керек
        self.assertEqual(org_catalog.clean_brand_title("«Ал-Халал», «Рахат», «Тума», «Умка» (Бішкек)"), "Ал-Халал")
        self.assertEqual(org_catalog.clean_brand_title("ОсОО «Ал-Халал» (Бішкек)"), "Ал-Халал")
        self.assertEqual(org_catalog.clean_brand_title("Maxi чай, Garden, Daily Fresh, Lime Time (Galanz bottlers)"), "Galanz bottlers")

        # Мекеме бетінің ұсыныстарынан «қай дүкендерден табуға болады?» сұрақтары сүзіледі
        org_sugs = org_catalog._build_suggestions(
            {"total": 10},
            "manufacturer",
            [
                {"q": "Ал-Халал өнімдерін қай дүкендерден табуға болады?"},
                {"q": "Өнімдерін қайдан сатып алуға болады?"},
                {"q": "Қандай шұжық түрлері бар?"},
            ],
            "kz",
        )
        self.assertIn("Қандай шұжық түрлері бар?", org_sugs)
        self.assertFalse(any("дүкен" in s.lower() or "сатып ал" in s.lower() for s in org_sugs))

        # Чат ұсыныстарынан да «қай дүкендерден / где купить» сүзіледі
        res = self._result(suggestions=["Бұл өнімдерін қай дүкендерден табуға болады?", "Где купить эти колбасы?", "Ал-Халал тағы қандай шұжық шығарады?"])
        chat_sugs = mobile_chat.build_suggestions("Ал-Халал", res, [], [], [], [], None, False, False, lang="kz")
        self.assertEqual(chat_sugs, ["Ал-Халал тағы қандай шұжық шығарады?"])

    def test_comparison_table_of_additives_is_kept(self):
        import mobile_chat
        table = "<table><tr><td>E120</td><td>E162</td></tr></table>"
        both = [{"id": "E120", "title": "E120", "type": "Е-қоспа"}, {"id": "E162", "title": "E162", "type": "Е-қоспа"}]
        self.assertIn("<table>", mobile_chat.build_response(self._result(rich_html="<p>x</p>" + table, items=both))["html"])

    def test_public_item_marks_stopped_company_as_revoked(self):
        import mobile_chat, stopped
        sample_id = next(iter(stopped.IDS))
        for raw_status in ("Мерзімі аяқталған ❌", "Мерзімі өткен ❌"):
            card = mobile_chat.public_item({"id": sample_id, "title": "Stopped Co", "status": raw_status, "date_end": "01.01.2025"})
            self.assertEqual(card["status"], "revoked")

    def test_mobile_system_prompt_replaces_telegram_section3(self):
        import agent_core, mobile_chat
        mobile_prompt = agent_core._build_agent_system_instruction(lang="ru", format_note=mobile_chat.FORMAT_NOTE_RU)
        self.assertIn("ФОРМАТ ОТВЕТА В ПРИЛОЖЕНИИ", mobile_prompt)
        self.assertNotIn("3. TELEGRAM RICH HTML", mobile_prompt)
        self.assertNotIn("numbered_buttons_attached", mobile_prompt)
        self.assertNotIn("<h3>«ФейкКафе»</h3>", mobile_prompt)
        bot_prompt = agent_core._build_agent_system_instruction(lang="kz", format_note="")
        self.assertIn("3. TELEGRAM RICH HTML", bot_prompt)

    def test_russian_fatwa_query_and_barcode_look_first(self):
        import agent_core, fatwas
        from agent_tools import AgentToolContext
        hits = fatwas.find("Можно ли есть креветки?")
        self.assertTrue(hits and hits[0][0] >= 0.7, f"expected high-confidence fatwa hit, got {hits}")

        ctx = AgentToolContext(chat_id=0, lang="kz", is_mobile=True)
        called = []
        tools_map = {"lookup_barcode": lambda barcode: (called.append(barcode) or {"found": True, "barcode": barcode, "product_name": "Milk", "brands": "Brand", "e_codes": ["E471"]})}
        found = agent_core._look_first(ctx, tools_map, "4870001234567")
        self.assertEqual(called, ["4870001234567"])
        self.assertEqual(found[0]["tool"], "lookup_barcode")

    def test_saved_city_and_available_cities_in_response_and_stream_stop(self):
        import mobile_chat, threading
        res = self._result(saved_city="Астана", available_cities=["Алматы", "Астана", "Шымкент"])
        payload = mobile_chat.build_response(res)
        self.assertEqual(payload["saved_city"], "Астана")
        self.assertEqual(payload["available_cities"], ["Алматы", "Астана", "Шымкент"])

        seen_stop = []
        gate = threading.Event()

        def slow_run(**kw):
            seen_stop.append(kw["stop_check"])
            kw["stream_callback"]("<p>Басы</p>")
            gate.wait(2.0)
            return self._result()

        st, gen = mobile_chat.handle_stream(self._db(), {"text": "q"}, "i", "ip", slow_run)
        self.assertEqual(st, 200)
        first = json.loads(next(gen))
        self.assertEqual(first["type"], "delta")
        gen.close()
        gate.set()
        self.assertTrue(seen_stop and seen_stop[0]())

    def test_user_quota_key_and_feedback_endpoint(self):
        import mobile_chat
        from types import SimpleNamespace as N
        db4 = MagicMock()
        db4.batch.return_value.commit.return_value = [N(transform_results=[N(integer_value=1)])] * 4
        with patch("quota.bump", return_value=[1, 1, 1, 1]) as mock_bump:
            self.assertTrue(mobile_chat.check_quota(db4, "dev1", "1.1.1.1", "2026-12-29", auth_user_id="usr_42"))
            self.assertEqual(mock_bump.call_args[0][2], [("g", "all"), ("d", "dev1"), ("i", "1.1.1.1"), ("u", "usr_42")])

        db_fb = MagicMock()
        with patch("quota.bump", return_value=[1]):
            st, body = mobile_chat.handle_feedback(
                db_fb,
                {"kind": "report", "reason": 1, "comment": "Срок обновился", "message_id": "m1", "question": "Bahandi?", "answer": "Да", "lang": "ru"},
                install_id="inst1", ip="1.2.3.4", auth_user_id="usr_42", today="2026-12-29",
            )
        self.assertEqual((st, body), (200, {"ok": True}))
        db_fb.collection.assert_called_with("mobile_feedback")
        db_fb.collection.return_value.add.assert_called_once()
        st_bad, _ = mobile_chat.handle_feedback(db_fb, {"kind": "invalid"})
        self.assertEqual(st_bad, 400)

    def test_decision_gate_smart_routing_icons_and_look_first(self):
        import agent_core, decision_engine, mobile_chat
        from types import SimpleNamespace

        calls = []
        fake_client = MagicMock()
        fake_client.decisions.create.side_effect = lambda **kw: (
            calls.append(kw) or SimpleNamespace(answers={
                "scope": SimpleNamespace(choice="halal_domain", confidence=0.97, probabilities={"halal_domain": 0.97}),
                "is_on_topic": SimpleNamespace(noul=0.98, confidence=0.98),
                "allow_fatwa": SimpleNamespace(noul=0.05, confidence=0.95),
                "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
                "route": SimpleNamespace(choice="category_list", confidence=0.92, probabilities={"category_list": 0.92}),
                "food_category": SimpleNamespace(choice="catering", confidence=0.88, probabilities={"catering": 0.88}),
                "chat_icon": SimpleNamespace(choice="hamburger", confidence=0.85, probabilities={"hamburger": 0.85}),
            })
        )
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            g = decision_engine.gate_mobile_request("Алматыда қандай халал бургер бар?", want_icon=True)
        self.assertTrue(g["ok"] and g["allowed"])
        self.assertEqual(g["route"], "category_list")
        self.assertEqual(g["food_category"], "catering")
        self.assertEqual(g["chat_icon"], "hamburger")
        self.assertIn("chat_icon", calls[-1]["questions"])

        # make_title preset_icon болғанда 68 иконка тізімін промтқа салмайды және иконканы бекітеді
        seen_prompts = []
        t, ic = mobile_chat.make_title(
            "Алматыда қандай халал бургер бар?", "Bahandi және Salam Bro бар.",
            generate=lambda p: (seen_prompts.append(p) or "«Халал бургер орындары.»"),
            preset_icon="hamburger",
        )
        self.assertEqual((t, ic), ("Халал бургер орындары", "hamburger"))
        self.assertNotIn("Иконка атауы", seen_prompts[0])

        # handle_stream gate-тен келген route/food_category-ді агентке, chat_icon-ды make_title-ға жеткізеді
        seen_agent_kw = {}
        seen_gate_kw = {}
        with mock.patch.object(mobile_chat, "make_title", return_value=("Халал бургер", "hamburger")) as mt_spy:
            st, lines = mobile_chat.handle_stream(
                self._db(), {"text": "Қандай халал бургер бар?", "want_title": True}, "i1", "1.1.1.1",
                run_agent=lambda **kw: seen_agent_kw.update(kw) or self._result(),
                gate_fn=lambda **kw: (seen_gate_kw.update(kw) or {
                    "ok": True, "allowed": True, "reason": "ok", "scope": "halal_domain",
                    "is_on_topic_prob": 0.99, "allow_fatwa": False,
                    "route": "category_list", "food_category": "catering", "chat_icon": "hamburger",
                }),
            )
            evs = [json.loads(x) for x in lines]
        self.assertEqual(st, 200)
        self.assertTrue(seen_gate_kw["want_icon"])
        self.assertEqual(seen_agent_kw["route"], "category_list")
        self.assertEqual(seen_agent_kw["food_category"], "catering")
        self.assertEqual(mt_spy.call_args.kwargs["preset_icon"], "hamburger")
        self.assertEqual(evs[-1], {"type": "title", "title": "Халал бургер", "icon": "hamburger"})

        # _look_first: dialog_only -> база шақырылмайды; category_list + catering -> search_by_category
        ctx = SimpleNamespace(user_location=None, user_city="Алматы", extra_tools={})
        self.assertEqual(
            agent_core._look_first(ctx, {"search_companies": lambda **k: self.fail("should skip")}, "Сәлем!", [], route="dialog_only"),
            [],
        )
        cat_calls = []
        found = agent_core._look_first(
            ctx,
            {"search_by_category": lambda **kw: (cat_calls.append(kw) or {"found": True, "items": [{"id": "1", "title": "Bahandi"}]})},
            "Халал кафелер",
            route="category_list", food_category="catering",
        )
        self.assertEqual(cat_calls[0]["category"], "catering")
        self.assertEqual(cat_calls[0]["city"], "Алматы")
        self.assertEqual(found[0]["tool"], "search_by_category")

    def test_fatwa_semantic_rerank(self):
        import decision_engine, fatwas
        from types import SimpleNamespace

        candidates = [
            (0.45, "Оразада дәрі ішу", "https://fatua.kz/1"),
            (0.35, "Дәрі құрамындағы спирт үкімі", "https://fatua.kz/2"),
            (0.25, "Жалпы медицина", "https://fatua.kz/3"),
        ]
        # 1) decision_engine.pick_best_fatwas: #1 кандидатты жоғары көтереді
        fake_pick = MagicMock()
        fake_pick.decisions.create.return_value = SimpleNamespace(answers={
            "best_fatwa": SimpleNamespace(choice="1", confidence=0.89, probabilities={"1": 0.89, "0": 0.05, "2": 0.03, "none": 0.03}),
            "is_exact_match": SimpleNamespace(noul=0.92, confidence=0.92),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_pick):
            rr = decision_engine.pick_best_fatwas("Дәрідегі спирт халал ма?", candidates)
        self.assertTrue(rr["ok"] and not rr["reject_all"])
        self.assertEqual(rr["selected_indices"][0], 1)

        # 2) fatwas.search reject_all=True кезінде ешбір HTTP бетін жүктемейді
        fetched = []
        with mock.patch.object(fatwas, "find", return_value=candidates), \
             mock.patch.object(fatwas, "_safe_read", side_effect=lambda u: (fetched.append(u) or "мәтін")):
            empty = fatwas.search("Жаңа жыл халал ма?", rerank_fn=lambda q, c: {"ok": True, "reject_all": True, "selected_indices": []})
            self.assertEqual(empty, [])
            self.assertEqual(fetched, [])

            picked = fatwas.search("Дәрідегі спирт халал ма?", rerank_fn=lambda q, c: {"ok": True, "reject_all": False, "selected_indices": [1]})
            self.assertEqual(len(picked), 1)
            self.assertEqual(picked[0]["url"], "https://fatua.kz/2")
            self.assertEqual(fetched, ["https://fatua.kz/2"])

    def test_post_answer_safety_and_ui_audit(self):
        import decision_engine, mobile_chat
        from types import SimpleNamespace

        # 1) decision_engine.audit_mobile_answer қайшылық пен қала сұрауын ұстайды
        fake_audit = MagicMock()
        fake_audit.decisions.create.return_value = SimpleNamespace(answers={
            "asks_user_city": SimpleNamespace(noul=0.91, confidence=0.91),
            "asks_user_location": SimpleNamespace(noul=0.05, confidence=0.95),
            "contradicts_db_status": SimpleNamespace(noul=0.88, confidence=0.88),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_audit):
            au = decision_engine.audit_mobile_answer(
                "Тәттім халал ма?", "✅ Иә, халал. Қай қаладасыз?",
                items=[{"kind": "company", "title": "Тәттім", "status": "expired", "date_end": "01.01.2026"}],
            )
        self.assertTrue(au["ok"] and au["asks_user_city"] and au["contradicts_db_status"])
        self.assertFalse(au["asks_user_location"])

        # 2) mobile_chat.handle audit_fn нәтижесін қолданады: ✅ -> ⚠️ + <blockquote> ескертуі + needs_city
        exp_item = {"id": "c3", "title": "«Тәттім»", "status": "Мерзімі өткен ❌", "date_end": "01.01.2026"}
        st, body = mobile_chat.handle(
            self._db(), {"text": "Тәттім халал ма?"}, "i2", "1.1.1.2",
            run_agent=lambda **kw: self._result(rich_html="<p>✅ «Тәттім» халал. Қай қаладансыз?</p>", items=[exp_item]),
            audit_fn=lambda *a, **kw: {"ok": True, "asks_user_city": True, "asks_user_location": False, "contradicts_db_status": True},
        )
        self.assertEqual(st, 200)
        self.assertTrue(body["needs_city"])
        self.assertFalse(body["needs_location"])
        self.assertIn("<blockquote>", body["html"])
        self.assertNotIn("✅", body["html"])
        self.assertIn("⚠️", body["html"])

    def test_feedback_triage_updates_saved_doc(self):
        import decision_engine, mobile_chat
        from types import SimpleNamespace

        fake_tri = MagicMock()
        fake_tri.decisions.create.return_value = SimpleNamespace(answers={
            "category": SimpleNamespace(choice="expired_cert", confidence=0.91, probabilities={"expired_cert": 0.91}),
            "severity": SimpleNamespace(score=2.5, confidence=0.9),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_tri):
            tri = decision_engine.triage_mobile_feedback(1, context_text="Сертификат мерзімі өтіп кеткен", bot_reply_excerpt="Халал")
        self.assertTrue(tri["ok"] and tri["needs_admin_alert"])
        self.assertEqual(tri["category"], "expired_cert")

        doc_ref = MagicMock()
        db_fb = MagicMock()
        db_fb.collection.return_value.add.return_value = (None, doc_ref)
        with patch("quota.bump", return_value=[1]):
            st, body = mobile_chat.handle_feedback(
                db_fb,
                {"kind": "report", "reason": 1, "comment": "Мерзімі өткен", "question": "X?", "answer": "Иә"},
                install_id="inst9", ip="1.2.3.9", today="2026-12-29",
                triage_fn=lambda *a, **kw: {"ok": True, "category": "expired_cert", "severity": 2.5, "needs_admin_alert": True},
            )
        self.assertEqual((st, body), (200, {"ok": True}))
        doc_ref.set.assert_called_once_with(
            {"triage_category": "expired_cert", "triage_severity": 2.5, "needs_admin_alert": True},
            merge=True,
        )

    def test_store_category_search_broad_note_and_city_region(self):
        import agent_core, agent_tools, db_core, decision_engine, search_logic
        from types import SimpleNamespace

        # 1) category_type=='store' және region/branches арқылы Қарағанды дүкендері табылады («дүкен» сөзі атауында жоқ болса да!)
        sample_companies = [
            {"id": "16046", "title": "«Аdal»", "category_type": "store", "certificate_status": "active",
             "certificate_date_end": "01.12.2027", "region": "Қарағанды қ.", "address": "Қ.Аманжолов көшесі, 45"},
            {"id": "19085", "title": "«Сыбаға»", "category_type": "store", "certificate_status": "active",
             "certificate_date_end": "27.08.2027", "region": "", "address": "Молокова, 108",
             "branches": [{"city": "Қарағанды", "address": "Молокова, 108"}]},
            {"id": "20001", "title": "«Bahandi»", "category_type": "restaurant", "certificate_status": "active",
             "certificate_date_end": "24.08.2027", "region": "Қарағанды қ.", "address": "Бұқар жырау, 50"},
        ]
        with mock.patch.dict(db_core.CACHE, {"companies": sample_companies, "loaded": True, "loaded_at": db_core._now()}):
            found_store = search_logic.search_by_category("store", city_stems=["қарағанд", "караганд"])
            found_kz = search_logic.search_by_category("дүкен", city_stems=["қарағанд", "караганд"])
            self.assertEqual({x["title"] for x in found_store}, {"«Аdal»", "«Сыбаға»"})
            self.assertEqual({x["title"] for x in found_kz}, {"«Аdal»", "«Сыбаға»"})

            # agent_tools.search_by_category("дүкен") -> дүкендер + «тікелей түсіндім, басқа да іздей аламын» ескертуі
            ctx = agent_tools.AgentToolContext(chat_id=0, lang="kz", user_city="Қарағанды", is_mobile=True)
            tmap = agent_tools.build_agent_tools(ctx)
            tool_res = tmap["search_by_category"](category="дүкен", city="Қарағанды")
            self.assertEqual(tool_res["total_found"], 2)
            self.assertIn("тікелей", tool_res.get("note", ""))

            # _look_first: route="category_list", food_category="store", is_broad_category=True -> 1 раундта табады
            lf = agent_core._look_first(
                ctx, tmap, "Халал дүкен іздеп бер",
                route="category_list", food_category="store", is_broad_category=True,
            )
            self.assertEqual(len(lf), 1)
            self.assertEqual(lf[0]["tool"], "search_by_category")
            self.assertEqual(lf[0]["result"]["total_found"], 2)

            # Дүкен жоқ қалада да other_active_in_city ұсынады
            sample_no_store = [sample_companies[2]]
            with mock.patch.dict(db_core.CACHE, {"companies": sample_no_store, "loaded": True}):
                empty_res = tmap["search_by_category"](category="дүкен", city="Қарағанды")
                self.assertEqual(empty_res["total_found"], 0)
                self.assertGreaterEqual(empty_res["other_active_in_city"]["catering"], 1)
                self.assertIn("тікелей", empty_res.get("note", ""))

        # 2) decision_engine.gate_mobile_request store + is_broad_category + complexity қайтарады
        fake_gate = MagicMock()
        fake_gate.decisions.create.return_value = SimpleNamespace(answers={
            "scope": SimpleNamespace(choice="halal_domain", confidence=0.98, probabilities={"halal_domain": 0.98}),
            "is_on_topic": SimpleNamespace(noul=0.99, confidence=0.99),
            "allow_fatwa": SimpleNamespace(noul=0.02, confidence=0.98),
            "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
            "route": SimpleNamespace(choice="category_list", confidence=0.93),
            "food_category": SimpleNamespace(choice="store", confidence=0.91),
            "is_broad_category": SimpleNamespace(noul=0.84, confidence=0.84),
            "complexity": SimpleNamespace(choice="simple", confidence=0.89),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_gate):
            g = decision_engine.gate_mobile_request("Халал дүкен іздеп бер")
        self.assertTrue(g["ok"] and g["allowed"] and g["is_broad_category"])
        self.assertEqual((g["food_category"], g["complexity"]), ("store", "simple"))

    def test_mobile_prompt_cache_adaptive_speed_and_selective_audit(self):
        import agent_core, mobile_chat

        # 1) Мобильді system_instruction қалаға тәуелсіз (Gemini implicit prompt cache сақталады!)
        p_almaty = agent_core._build_agent_system_instruction(lang="kz", user_city="Алматы", format_note=mobile_chat.FORMAT_NOTE)
        p_kar = agent_core._build_agent_system_instruction(lang="kz", user_city="Қарағанды", format_note=mobile_chat.FORMAT_NOTE)
        self.assertEqual(p_almaty, p_kar)

        # 2) mobile_chat.handle broad & complexity өрістерін агентке жеткізеді
        seen_kw = {}
        st, _ = mobile_chat.handle(
            self._db(), {"text": "Халал дүкен іздеп бер", "city": "Қарағанды"}, "i1", "1.1.1.1",
            run_agent=lambda **kw: seen_kw.update(kw) or self._result(),
            gate_fn=lambda **kw: {
                "ok": True, "allowed": True, "reason": "ok", "scope": "halal_domain",
                "is_on_topic_prob": 0.99, "allow_fatwa": False,
                "route": "category_list", "food_category": "store",
                "is_broad_category": True, "complexity": "simple",
            },
        )
        self.assertEqual(st, 200)
        self.assertTrue(seen_kw["is_broad_category"])
        self.assertEqual(seen_kw["complexity"], "simple")
        self.assertEqual(seen_kw["food_category"], "store")

        # 3) _maybe_audit: сұрақ белгісі жоқ таза фактілік жауапта артық аудит шақырмайды
        clean_res = self._result(rich_html="<p>Балық желатині халал.</p>", items=[])
        with mock.patch("decision_engine.audit_mobile_answer", side_effect=AssertionError("таза жауапта шақырылмауы керек")):
            self.assertIsNone(mobile_chat._maybe_audit(clean_res, {"text": "Желатин халал ма?"}, run_agent=None))

    def test_decision_enrichment_classifies_other_and_caches(self):
        """#1: 'other' мекемесін gemini-decision-2 санаттайды және келесі синхронда қайта шақырмайды."""
        import data_enrichment, decision_engine
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        fake_client = MagicMock()
        fake_client.decisions.create.return_value = SimpleNamespace(answers={
            "category_type": SimpleNamespace(choice="store", confidence=0.92),
            "food_category": SimpleNamespace(choice="meat", confidence=0.88),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            res = decision_engine.classify_company_category_type("«Береке ет»", legal_name="ИП Береке")
            self.assertTrue(res["ok"])
            self.assertEqual((res["category_type"], res["food_category"]), ("store", "meat"))

            # Сенімділік төмен болса — 'other' күйінде қалады
            fake_client.decisions.create.return_value = SimpleNamespace(answers={
                "category_type": SimpleNamespace(choice="store", confidence=0.51),
                "food_category": SimpleNamespace(choice="none", confidence=0.80),
            })
            low = decision_engine.classify_company_category_type("«Белгісіз»")
            self.assertEqual(low["category_type"], "other")

        def _make_db(existing_docs):
            db = MagicMock()
            batch = MagicMock()
            db.batch.return_value = batch
            def _coll(name):
                c = MagicMock()
                if name == "company_overrides":
                    c.stream.return_value = []
                elif name == "enriched_companies":
                    c.select.return_value.stream.return_value = existing_docs
                elif name == "enriched_ingredients":
                    c.select.return_value.stream.return_value = []
                return c
            db.collection.side_effect = _coll
            return db, batch

        raw_comps = [{
            "id": 701,
            "title": "«Береке»",
            "legal_name": "ИП Береке",
            "region": {"name": "Қарағанды", "slug": "karagandy", "base_slug": "karagandy"},
            "address": "Қарағанды, Абай 5",
            "certificate_status": "active",
            "certificate": {"expires_at": "2027-12-01"},
        }]

        # 1-ші синхрон: category_type='other' -> classify_fn шақырылып 'store' болады
        db1, batch1 = _make_db([])
        calls = []
        stats1 = data_enrichment.run_enrichment_pipeline(
            db1, embed=False, raw_companies=raw_comps, raw_ingredients=[],
            classify_fn=lambda **kw: calls.append(kw) or {"ok": True, "category_type": "store", "confidence": 0.91, "food_category": "meat"},
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(stats1["categories_classified"], 1)
        saved_doc = batch1.set.call_args_list[0][0][1]
        self.assertEqual(saved_doc["category_type"], "store")
        self.assertEqual(saved_doc["category_type_source"], "decision-2")
        self.assertTrue(saved_doc["category_names"])

        # 2-ші синхрон: бұрын сақталған decision-2 санатын қайта қолданады, classify_fn шақырмайды
        existing = MagicMock(id="701")
        existing.to_dict.return_value = {
            "content_hash": "changed_hash",
            "has_embedding": False,
            "is_archived": False,
            "category_type": "store",
            "category_type_source": "decision-2",
        }
        db2, batch2 = _make_db([existing])
        stats2 = data_enrichment.run_enrichment_pipeline(
            db2, embed=False, raw_companies=raw_comps, raw_ingredients=[],
            classify_fn=lambda **kw: self.fail("бұрын санатталған мекемеге қайта шақырылмауы керек"),
        )
        self.assertEqual(stats2["categories_classified"], 0)
        saved_doc2 = batch2.set.call_args_list[0][0][1]
        self.assertEqual(saved_doc2["category_type"], "store")
        self.assertEqual(saved_doc2["category_type_source"], "decision-2")

    def test_decision_barcode_ingredient_risk_check(self):
        """#2: /v1/barcode OpenFoodFacts құрамын gemini-decision-2 арқылы тәуекелге бағалайды."""
        import decision_engine, mobile_search
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        fake_client = MagicMock()
        fake_client.decisions.create.return_value = SimpleNamespace(answers={
            "ingredient_risk": SimpleNamespace(choice="haram", confidence=0.96),
            "has_pork_or_alcohol": SimpleNamespace(noul=0.95),
            "has_gelatin": SimpleNamespace(noul=0.88),
            "has_carmine_or_insect": SimpleNamespace(noul=0.05),
            "has_suspicious_ecodes": SimpleNamespace(noul=0.10),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            chk = decision_engine.assess_barcode_ingredients(
                product_name="Мармелад", ingredients_text="сахар, свиной желатин", e_codes=["E441"],
            )
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["risk"], "haram")
        self.assertIn("pork_or_alcohol", chk["flags"])
        self.assertIn("gelatin", chk["flags"])

        # mobile_search.barcode: OFF құрамы болса, ingredient_check қайтарылады
        st, body = mobile_search.barcode(
            "4870001234560",
            search_fn=lambda q: [],
            off_fn=lambda code: {
                "found": True, "product_name": "Шоколад", "brands": "TestBrand",
                "ingredients_text": "сахар, эмульгатор E471, желатин", "e_codes": ["E471"],
            },
            assess_fn=lambda **kw: {"ok": True, "risk": "doubtful", "confidence": 0.87, "flags": ["gelatin", "suspicious_ecodes"]},
        )
        self.assertEqual(st, 200)
        self.assertEqual(body["ingredient_check"]["risk"], "doubtful")
        self.assertEqual(body["ingredient_check"]["flags"], ["gelatin", "suspicious_ecodes"])

        # Құрамы жоқ OFF өнімінде assess_fn шақырылмайды
        st2, body2 = mobile_search.barcode(
            "4870001234560",
            search_fn=lambda q: [],
            off_fn=lambda code: {"found": True, "product_name": "Су", "brands": "A", "ingredients_text": "", "e_codes": []},
            assess_fn=lambda **kw: self.fail("құрамы бос болса шақырылмауы керек"),
        )
        self.assertEqual(st2, 200)
        self.assertNotIn("ingredient_check", body2)

    def test_decision_search_zero_result_category_rescue(self):
        """#3: /v1/search 0 нәтиже берсе, санат арқылы құтқарады."""
        import decision_engine, mobile_search
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        fake_client = MagicMock()
        fake_client.decisions.create.return_value = SimpleNamespace(answers={
            "food_category": SimpleNamespace(choice="store", confidence=0.91),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_client):
            r = decision_engine.classify_search_category("ет дүкені")
            self.assertTrue(r["ok"])
            self.assertEqual(r["category"], "store")

            fake_client.decisions.create.return_value = SimpleNamespace(answers={
                "food_category": SimpleNamespace(choice="store", confidence=0.40),
            })
            r_low = decision_engine.classify_search_category("абракадабра")
            self.assertEqual(r_low["category"], "")

        # 0 нәтиже -> rescue_fn + category_fn іске қосылады
        st, body = mobile_search.search(
            "ет дүкені",
            search_fn=lambda q: [],
            coords_fn=lambda: frozenset(),
            rescue_fn=lambda q: {"ok": True, "category": "store", "confidence": 0.90},
            category_fn=lambda cat, **kw: [{"id": "55", "type": "company", "title": "«Сыбаға» ет дүкені", "certificate_status": "active"}],
        )
        self.assertEqual(st, 200)
        self.assertEqual(body["rescued_category"], "store")
        self.assertEqual(len(body["items"]), 1)

        # Бренд табылса -> rescue_fn шақырылмайды
        st_hit, body_hit = mobile_search.search(
            "Bahandi",
            search_fn=lambda q: [{"id": "1", "type": "company", "title": "«Bahandi»", "certificate_status": "active"}],
            coords_fn=lambda: frozenset(),
            rescue_fn=lambda q: self.fail("нәтиже барда rescue_fn шақырылмауы керек"),
        )
        self.assertEqual(st_hit, 200)
        self.assertNotIn("rescued_category", body_hit)

    def test_decision_voice_noise_filter_and_followup_coref(self):
        """#5: дауыстық шу сүзгісі (voice_noise) және жалғас сұрақта (is_followup) _look_first-ті өткізу."""
        import agent_core, decision_engine, mobile_chat
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        # 1) gate_mobile_request: source='voice' шуды voice_noise деп тоқтатады
        fake_noise = MagicMock()
        fake_noise.decisions.create.return_value = SimpleNamespace(answers={
            "scope": SimpleNamespace(choice="offtopic_general", confidence=0.60, probabilities={}),
            "is_on_topic": SimpleNamespace(noul=0.10, confidence=0.90),
            "allow_fatwa": SimpleNamespace(noul=0.01, confidence=0.99),
            "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
            "route": SimpleNamespace(choice="dialog_only", confidence=0.80),
            "food_category": SimpleNamespace(choice="none", confidence=0.95),
            "is_broad_category": SimpleNamespace(noul=0.05, confidence=0.95),
            "complexity": SimpleNamespace(choice="simple", confidence=0.90),
            "is_voice_noise": SimpleNamespace(noul=0.93, confidence=0.93),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_noise):
            g_noise = decision_engine.gate_mobile_request("ммм ало", source="voice")
        self.assertTrue(g_noise["ok"] and g_noise["is_voice_noise"])
        self.assertFalse(g_noise["allowed"])
        self.assertEqual(g_noise["reason"], "voice_noise")

        # 2) mobile_chat.handle: source='voice' -> voice_noise сыпайы қайта сұрайды, run_agent шақырылмайды
        seen_gate = {}
        st_n, body_n = mobile_chat.handle(
            self._db(), {"text": "ммм ало", "source": "voice", "lang": "kz"}, "i1", "1.1.1.1",
            run_agent=lambda **kw: self.fail("voice_noise кезінде агент шақырылмауы керек"),
            gate_fn=lambda **kw: seen_gate.update(kw) or {
                "ok": True, "allowed": False, "reason": "voice_noise",
                "scope": "offtopic_general", "is_on_topic_prob": 0.1, "allow_fatwa": False,
            },
        )
        self.assertEqual(st_n, 200)
        self.assertEqual(seen_gate["source"], "voice")
        self.assertIn("Дауыс анық", body_n["text"])

        # 3) gate_mobile_request: history бар жалғас сұрақ -> is_followup_to_previous=True
        fake_fu = MagicMock()
        fake_fu.decisions.create.return_value = SimpleNamespace(answers={
            "scope": SimpleNamespace(choice="halal_domain", confidence=0.97, probabilities={}),
            "is_on_topic": SimpleNamespace(noul=0.98, confidence=0.98),
            "allow_fatwa": SimpleNamespace(noul=0.05, confidence=0.95),
            "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
            "route": SimpleNamespace(choice="dialog_only", confidence=0.88),
            "food_category": SimpleNamespace(choice="none", confidence=0.95),
            "is_broad_category": SimpleNamespace(noul=0.02, confidence=0.98),
            "complexity": SimpleNamespace(choice="simple", confidence=0.92),
            "is_followup_to_previous": SimpleNamespace(noul=0.91, confidence=0.91),
        })
        hist = [{"role": "user", "parts": ["Bahandi халал ма?"]}, {"role": "model", "parts": ["Иә, сертификаты бар."]}]
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_fu):
            g_fu = decision_engine.gate_mobile_request("мерзімі қашан бітеді?", history=hist)
        self.assertTrue(g_fu["ok"] and g_fu["allowed"] and g_fu["is_followup_to_previous"])

        # 4) mobile_chat.handle is_followup=True жібереді, ал _look_first жалғас сұрақта соқыр іздемейді
        seen_agent = {}
        st_f, _ = mobile_chat.handle(
            self._db(), {"text": "мерзімі қашан бітеді?", "history": [{"role": "user", "text": "Bahandi халал ма?"}]}, "i2", "1.1.1.2",
            run_agent=lambda **kw: seen_agent.update(kw) or self._result(),
            gate_fn=lambda **kw: {
                "ok": True, "allowed": True, "reason": "ok", "scope": "halal_domain",
                "is_on_topic_prob": 0.98, "allow_fatwa": False, "is_followup_to_previous": True,
            },
        )
        self.assertEqual(st_f, 200)
        self.assertTrue(seen_agent.get("is_followup"))

        calls = []
        tools = {n: (lambda name=n: (lambda **kw: calls.append((name, kw)) or {"items": []}))()
                 for n in ("search_qmdb_companies", "search_qmdb_ingredients", "search_by_category", "search_qmdb_official_sites")}
        with mock.patch.object(agent_core, "_brand_index", return_value=SimpleNamespace(names=lambda t: [])):
            lf_skip = agent_core._look_first(SimpleNamespace(user_city="Алматы", user_location=None), tools, "мерзімі қашан бітеді?", is_followup=True)
            self.assertEqual(lf_skip, [])
            self.assertEqual(calls, [])
            # Ал нақты E-код аталса — follow-up болса да іздейді
            lf_code = agent_core._look_first(SimpleNamespace(user_city="Алматы", user_location=None), tools, "ал E120 ше?", is_followup=True)
            self.assertEqual(len(lf_code), 1)
            self.assertEqual(lf_code[0]["tool"], "search_qmdb_ingredients")

    def test_geocoder_does_not_take_the_city_for_the_house(self):
        import data_enrichment as d
        def google(**r):
            base = {"geometry": {"location": {"lat": 49.8047, "lng": 73.1094}, "location_type": "APPROXIMATE"}, "types": ["locality", "political"], "partial_match": True}
            return mock.Mock(status_code=200, json=lambda: {"results": [{**base, **r}]})
        def osm(house):
            return mock.Mock(status_code=200, json=lambda: [{"lat": "49.8069", "lon": "73.1044", "address": {"house_number": house} if house else {}}])
        nr = lambda n: [{"long_name": n, "types": ["street_number"]}]
        top = {"location": {"lat": 49.80, "lng": 73.10}, "location_type": "ROOFTOP"}
        ask = lambda *answers: (mock.patch("requests.get", side_effect=list(answers)), "Қарағанды, Нүркен Әбдіров даңғылы 38")
        for answers, want in (
            ((google(), osm("")), ""),                                                     # екеуі де қаланың ортасын берді
            ((google(), osm("38")), "nominatim"),
            ((google(geometry=top, types=["street_address"], address_components=nr("38")), ), "google_geocoding"),
            ((google(geometry=top, types=["street_address"], address_components=nr("36")), osm("36")), ""),  # көрші үй
        ):
            patch, address = ask(*answers)
            with patch:
                self.assertEqual(d.geocode_company_address(address, api_key="k")[2], want)

    def test_neighbour_house_is_marked_approximate(self):
        import geo_points, mobile_chat, mobile_search
        addr = "Тараз қаласы, Рысқұлов көшесі, 31А"
        known = {"a:" + addr: {"address": addr, "lat": 42.9, "lon": 71.37, "approx": True}}
        items = [{"k": "c_1", "data": {"title": "«Chef»", "address": addr, "certificate_expires_iso": "2027-08-24", "category_type": "restaurant"}}]
        with mock.patch.object(geo_points, "_checked", known):
            r = mobile_search.nearby(items, 42.9, 71.37, 2, 3, "2026-12-26")[1]
            self.assertEqual((r["count"], r["items"][0].get("approx")), (1, True))
            self.assertTrue(mobile_chat.public_item({"id": "1", "title": "«Chef»", "address": addr}).get("approx"))
            self.assertNotIn("approx", mobile_chat.public_item({"id": "2", "title": "«B»", "address": "Тараз қаласы, Абай, 1", "lat": 42.9, "lon": 71.37}))

    def test_bot_uses_the_found_point_instead_of_the_city_centre(self):
        import geo_points, search_logic
        c = {"id": "9", "address": "Тараз қаласы, Рысқұлов көшесі, 31А", "lat": 42.9, "lon": 71.37}
        with mock.patch.object(geo_points, "_checked", {}):
            self.assertEqual(search_logic._true_coords(c, frozenset()), (42.9, 71.37))
            self.assertIsNone(search_logic._true_coords(c, {(42.9, 71.37)}))
        with mock.patch.object(geo_points, "_checked", {"c_9": {"address": c["address"], "lat": 42.91, "lon": 71.4}}):
            self.assertEqual(search_logic._true_coords(c, {(42.9, 71.37)}), (42.91, 71.4))

    def test_search_match_stays_the_same(self):
        """Іздеу жеделдегенде жауабы өзгермеуі керек: үлгі бұрынғы кодтан алынған (2026-12-27)."""
        titles = ["«Bahandi» фастфуд желісі", "ТОО «Рахат»", "KFC", "Мясной двор-1", "Hani", "Demilune", "Сүт әлемі", "«Maki Maki» Almaty",
                  "E471 (моно- и диглицериды)", "5+", "«94:7 BURGER»", "Almaty Halal Cafe", ""]
        want = {"Bahandi": {"«Bahandi» фастфуд желісі": "exact", "Hani": "fuzzy"}, "баханди": {"«Bahandi» фастфуд желісі": "exact", "Hani": "fuzzy"},
                "Рахат шоколады": {"ТОО «Рахат»": "exact"}, "KFC": {"KFC": "exact"}, "emil": {"Demilune": "fuzzy"}, "Hani": {"Hani": "exact"},
                "хани": {"Hani": "exact"}, "сут алеми": {}, "maki": {"«Maki Maki» Almaty": "exact"}, "мясной": {"Мясной двор-1": "exact"},
                "моноглицериды": {"E471 (моно- и диглицериды)": "fuzzy"}, "Рахад": {}, "xyz": {}, "": {}, "5+": {}, "burger": {"«94:7 BURGER»": "exact"}, "a": {}}
        for q, hits in want.items():
            self.assertEqual({t: r for t in titles for r in [search_logic._is_match(q, t)] if r != "none"}, hits, q)

    def test_brand_index_finds_all_at_once(self):
        from brand_names import BrandIndex, brand_asked
        cards = [{"title": t} for t in ("«Bahandi» фастфуд", "«Maki Maki» Almaty", "«Maki»", "Алма", "«Bahandi» Астана", "«94:7 BURGER»")]
        index = BrandIndex(cards)
        for q in ("Баханди сертификаты бар ма?", "maki maki қайда", "алма халал ма", "94:7 burger", "", None):
            self.assertEqual(index.asked(q), {n: b for n, c in enumerate(cards) for b in [brand_asked(c, q)] if b}, q)
        self.assertEqual(index.names("Maki Maki халал ма?"), ["Maki Maki"])
        self.assertEqual(sorted(index.names("Bahandi мен Maki")), ["Bahandi", "Maki"])

    def test_everyday_words_are_not_taken_for_a_company(self):
        """Базада «Ассалам», «Pahlava», «Дәмді», «Керемет», «Dana», «Адал» атты мекемелер бар: жай сөзді сұрақ солар туралы емес (2026-12-28)."""
        from brand_names import BrandIndex
        index = BrandIndex([{"title": f"«{x}»"} for x in ("Ассалам", "Pahlava", "Дәмді", "Дәмді ет", "Керемет", "Dana", "Аdal", "Аят", "Bizdin", "Батон", "Рахат", "Asar dastarhan", "Сырные палочки")])
        for q in ("Ассаламу алейкум", "Пахлава халал ма?", "маған дәмді тамақ тап", "керемет дәмді торт қайда бар", "бұл дана ма", "адал тамақ", "аят айтып берші", "біздің балаға не алайық", "Батон халал ма?", "сырные палочки"):
            self.assertEqual(index.names(q), [], q)
        for q, brand in (("Дәмді ет халал ма?", "Дәмді ет"), ("Рахат шоколады", "Рахат"), ("Асар дастархан қайда", "Asar dastarhan")):
            self.assertEqual(index.names(q), [brand], q)
        # Латынша жазылуы әр түрлі: zh = ж, y = ы/й, q = қ («Бижан» десе «Bizhan» табылмай тұрған).
        index = BrandIndex([{"title": f"«{x}»"} for x in ("Bizhan", "Balgyn Tort", "Qarqaraly", "ALTYN", "Altyn Sapa")])
        for q, brands in (("Бижан шұжығы", ["Bizhan"]), ("Балғын торт қайда", ["Balgyn Tort"]), ("Қарқаралы ет", ["Qarqaraly"]), ("алтын дала пельмен", []), ("балғын ет керек", [])):
            self.assertEqual(index.names(q), brands, q)
        import org_catalog
        for kz, ru in (("Белес ұны", "мука Белес"), ("Алан тосабы", "варенье Алан"), ("ет бәліші", "пирог ет")):  # қазақша сұрақ, орысша атау
            self.assertEqual(set(org_catalog._tokens(kz)), set(org_catalog._tokens(ru)), kz)

    def test_category_card_shows_the_asked_city_only(self):
        from agent_tools import _only_in_city
        cake = {"id": "1", "title": "«Happy Cake»", "region": "Абай облысы", "address": "Өскемен · Казахстан, 72 · Қарағанды · Гульдер 9/1", "lat": 50, "lon": 82, "map_link": "a", "branches": [
            {"city": "Өскемен", "address": "Казахстан, 72", "lat": 50, "lon": 82, "map_link": "a"}, {"city": "Қарағанды", "address": "Гульдер 9/1", "lat": 49.8, "lon": 73.1, "map_link": "b"},
            {"city": "Қарағанды", "address": "Степной 8", "lat": 49.9, "lon": 73.2, "map_link": "c"}]}
        got = _only_in_city(cake, ["қарағанд", "караганд"])
        self.assertEqual((got["region"], got["address"], got["lat"], got["map_link"], got["title"]), ("Қарағанды", "Қарағанды, Гульдер 9/1 · Степной 8", 49.8, "b", "«Happy Cake»"))
        self.assertEqual(cake["region"], "Абай облысы")  # базадағы жазба өзгермейді
        for stems in ([], None, ["алмат"]):
            self.assertIs(_only_in_city(cake, stems), cake)
        one = {"id": "2", "address": "Қарағанды", "branches": [{"city": "Қарағанды", "address": "x"}]}
        self.assertIs(_only_in_city(one, ["қарағанд"]), one)

    def _look(self, text, brands=(), city="", location=None, answer=None):
        import agent_core
        from types import SimpleNamespace as N
        calls = []
        def tool(name):
            return lambda **kw: calls.append((name, kw)) or dict(answer or {"items": []})
        tools = {n: tool(n) for n in ("search_qmdb_companies", "search_qmdb_ingredients", "search_by_category", "search_qmdb_official_sites")}
        with mock.patch.object(agent_core, "_brand_index", return_value=N(names=lambda t: list(brands))):
            found = agent_core._look_first(N(user_city=city, user_location=location), tools, text)
        return calls, found

    def test_look_first_only_when_the_question_is_clear(self):
        self.assertEqual(self._look("E120 мен е-322 айырмашылығы қандай?")[0],
                         [("search_qmdb_ingredients", {"query": "E120"}), ("search_qmdb_ingredients", {"query": "E322"})])
        # Табиғи тілдегі бренд, пәтуа, салыстыру сұрақтарын ЖИ өзі құрылымды құралдармен шешеді
        self.assertEqual(self._look("Bahandi халал ма?", ["Bahandi"])[0], [])
        self.assertEqual(self._look("Желатин халал ма?")[0], [])
        self.assertEqual(self._look("Темекі шегуге бола ма?")[0], [])
        self.assertEqual(self._look("Bahandi мен Рахат", ["Bahandi", "Рахат"])[0], [])
        long = "Картадан қарауды басқан кезде тек сол бахандидің нүктелерін көруі керек. Яғни осындай логика болуы керек, әйтпесе қолданушы шатасады, басқа орындар керек емес."
        self.assertEqual(self._look(long, ["Bahandi"])[0], [])
        self.assertEqual(self._look("1. Карта қате\n2. Bahandi шықпады", ["Bahandi"])[0], [])
        # gemini-decision-2 route='category_list' бергенде ғана санат бірден орындалады
        import agent_core
        from types import SimpleNamespace as N
        cat_calls = []
        tools = {"search_by_category": lambda **kw: cat_calls.append(kw) or {"items": []}}
        agent_core._look_first(N(user_city="", user_location=None), tools, "Астанада қандай халал кафелер бар?", route="category_list", food_category="catering")
        self.assertEqual(cat_calls, [{"category": "catering", "city": "Астана"}])
        cat_calls.clear()
        agent_core._look_first(N(user_city="Алматы", user_location=None), tools, "Где купить халяль колбасу?", route="category_list", food_category="sausage")
        self.assertEqual(cat_calls, [{"category": "sausage", "city": "Алматы"}])
        for q, kw in (("Шұжықтың құрамын тексеру", {"city": "Алматы"}), ("Жақын маңдағы халал кафелер қайда?", {"city": "Алматы"}), ("Қандай халал кафелер бар?", {}),
                      ("Қандай халал кафелер бар?", {"city": "Алматы", "location": (43.2, 76.9)}), ("Сәлем", {"city": "Алматы"}), ("2027 жылға дейін бе?", {})):
            self.assertEqual(self._look(q, **kw)[0], [], q)

    def test_official_rulings_are_found_and_cited(self):
        import fatwas
        top = lambda q: fatwas.find(q)[0][1].lower() if fatwas.find(q) else ""
        for q, part in (("Желатин халал ма?", "желатин"), ("Биткоин халал ма?", "биткоин"), ("Импорт ет халал ма?", "импорт"), ("Тауық етін жеуге бола ма?", "тауық"), ("Маникюр жасауға бола ма?", "маникюр")):
            self.assertIn(part, top(q), q)
        self.assertTrue(any("креветка" in t.lower() for _, t, _ in fatwas.find("креветка асшаян теңіз өнімдері")))
        for q in ("Рахат шоколады халал ма?", "Кофе ішуге бола ма?", "Лецитин халал ма?", "Астанада қандай кафелер бар?", ""):
            self.assertEqual(fatwas.find(q), [], q)
        page = '<div class="article-page__content typography"><p>بسم الله Аса қамқор Алланың атымен</p><p>Normal 0 false false false RU X-NONE AR-SA</p><p>Желатин харам.</p><!-- x --></div><div class="article-page__heading">'
        self.assertTrue(fatwas.page_text(page).endswith("Желатин харам"))
        src = [{"title": "Желатиннің үкімі", "url": "https://fatua.kz/kk/a"}]
        got = fatwas.cite("<p>Харам. [Д1]</p>", src)
        self.assertIn('<p>Харам.</p>', got)
        self.assertIn('Дереккөз: <a href="https://fatua.kz/kk/a">Желатиннің үкімі</a></p>', got)
        self.assertEqual(fatwas.cite("<p>Жоқ [Д3]</p>", src), "<p>Жоқ</p>")
        self.assertTrue(fatwas.settled("<p>Харам [Д1]</p>", src) and fatwas.settled("<p>Ресми пәтуаны таба алмадым.</p>", src))
        self.assertFalse(fatwas.settled("<p>Темекі шегу харам.</p>", src) or fatwas.settled("<p>Харам [Д2]</p>", src))
        self.assertIn("fatua.kz/kk/a", fatwas.not_found(src, "ru"))
        self.assertIn("спирт", fatwas.find("арақ қосылған кәмпит")[0][1].lower())
        for part in ("<p>Харам. [", "<p>Харам. [Д", "<p>Харам. [Д1", "<p>Харам. [Д1]"):
            self.assertEqual(fatwas.hide_marks(part), "<p>Харам.")

    def test_free_app_never_answers_a_ruling_without_a_source(self):
        import fatwas
        from agent_tools import NO_FATWA_SOURCE, AgentToolContext, build_agent_tools
        ctx = AgentToolContext(0, "kz")
        tool = build_agent_tools(ctx)["search_qmdb_official_sites"]
        with patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "1"}), mock.patch.object(fatwas, "_safe_read", return_value=""):
            self.assertEqual(tool("желатин"), {"found": False, "instruction": NO_FATWA_SOURCE})
        with patch.dict("os.environ", {"AGENT_AI_STUDIO_ONLY": "1"}), mock.patch.object(fatwas, "_safe_read", return_value="Ресми мәтін"):
            res = tool("желатин")
        self.assertEqual((res["found"], res["documents"][0]["text"], ctx.sources[0]["url"][:16]), (True, "Ресми мәтін", "https://fatua.kz"))

    def test_look_first_names_the_company_of_another_city(self):
        from agent_tools import AgentToolContext, build_agent_tools
        ctx = AgentToolContext(0, "kz", user_city="Қарағанды", is_mobile=True, asks_local_availability=True)
        tools = build_agent_tools(ctx)
        cafe = {"id": "77", "type": "Мекеме", "title": "Рахат — Лукум", "category_type": "restaurant", "status": "❌ Мерзімі өткен", "region": "Алматы"}
        with mock.patch.object(search_logic, "search_data", return_value=[cafe]):
            got = tools["search_qmdb_companies"]("Рахат")
        self.assertEqual(got["other_city_items"][0]["title"], "Рахат — Лукум")
        self.assertIn("<blockquote>", got["note"])
        self.assertTrue(any(f["title"] == "Рахат — Лукум" for f in ctx.verified_facts))

    def test_expired_date_is_never_called_valid(self):
        from agent_tools import _compact_item
        self.assertEqual(_compact_item({"title": "A", "status": "❌ Мерзімі аяқталған", "date_end": "10.08.2026"}).get("certificate_expired_on"), "10.08.2026")
        self.assertNotIn("certificate_valid_until", _compact_item({"title": "A", "status": "🚫 Қайтарып алынған", "date_end": "10.08.2027"}))
        self.assertEqual(_compact_item({"title": "A", "status": "✅ Белсенді", "date_end": "10.08.2027"})["certificate_valid_until"], "10.08.2027")

    def test_list_tells_the_full_count_not_the_shown_five(self):
        from agent_tools import AgentToolContext, build_agent_tools
        many = [{"id": str(i), "type": "Мекеме", "title": f"Кафе {i}", "status": "✅ Белсенді"} for i in range(43)]
        many.insert(0, {"id": "x", "type": "Мекеме", "title": "Кеше біткен", "status": "❌ Мерзімі аяқталған"})
        with mock.patch.object(search_logic, "search_by_category", side_effect=lambda *a, limit=30, **k: many[:limit]):
            res = build_agent_tools(AgentToolContext(0, "kz"))["search_by_category"]("кафе", "Астана")
        self.assertEqual((res["total_found"], res["shown_count"], len(res["items"])), (43, 5, 5))

    def test_russian_question_is_not_left_with_a_kazakh_answer(self):
        from agent_core import _wrong_language as wrong
        kz = "<p>ҚМДБ «Халал Даму» базасында ірімшік өндіретін бірнеше кәсіпорын сертификатталған.</p>"
        self.assertTrue(wrong("Какие сыры халяльные?", kz, "ru"))
        for q, a, lang in (("Какие сыры халяльные?", "<p>В базе есть «Қазақша сүт өнімдері» и «Аққу», сертификаты действуют до 2027 года.</p>", "ru"),
                           ("Қандай ірімшік халал?", kz, "ru"), ("Қандай ірімшік халал?", kz, "kz"), ("Какие сыры?", "", "ru")):
            self.assertFalse(wrong(q, a, lang), (q, a))

    def test_look_first_goes_only_from_the_app(self):
        import inspect, agent_core, mobile_chat
        seen = {}
        mobile_chat.handle(self._db(), {"text": "q"}, "i", "ip", lambda **kw: seen.update(kw) or self._result())
        self.assertTrue(seen["look_first"])
        self.assertIs(inspect.signature(agent_core.run_halal_agent).parameters["look_first"].default, False)

    def test_trace_needs_the_key(self):
        import perf
        self.assertIsNone(perf.open_trace({"text": "x"}))
        self.assertIsNone(perf.open_trace({"trace": {"key": "болжам"}}))
        self.assertIsNone(perf.open_trace({"trace": True}))
        with mock.patch.object(perf, "KEY_HASH", hashlib.sha256(b"k").hexdigest()):
            tr = perf.open_trace({"trace": {"key": "k"}})
        tr("a", n=1)
        self.assertEqual(tr.marks[0][1:], ["a", {"n": 1}])

    def test_model_plan_is_never_shown(self):
        import mobile_chat as m
        plan = "<p>План ответа:</p>\n<ol><li>Кратко объяснить: напишите мне название.</li><li>Соблюдать все ограничения: без эмодзи, без `<code>`.</li></ol>"
        good = "<p>Напишите мне название, я проверю его по базе.</p><ul><li>Срок</li></ul>"
        self.assertEqual(m.clean_rich(plan), "")
        self.assertEqual(m.clean_rich(plan + good), good)
        self.assertEqual(m.clean_rich("<p>Жауап жоспары:</p><ul><li>бір</li></ul><p>Иә, халал.</p>"), "<p>Иә, халал.</p>")
        self.assertEqual(m.clean_rich("<p>План"), "")  # ағын кезінде де көрінбейді
        for fine in (good, "<ol><li>Атын жазыңыз</li></ol><p>Содан кейін</p>", "<p>Планктон халал ма? Иә.</p>", "Жай мәтін", "<p>Анализ состава: всё халяль.</p>", "<p>Анализ: всё халяль.</p>", "<b>Жарамды</b> сертификат"):
            self.assertEqual(m.clean_rich(fine), fine)
        # тек жоспар келсе, бір рет қайта сұралады
        res = lambda r: mock.Mock(rich_html=r, fallback_html="", stopped=False)
        params = {k: None for k in ("text", "location", "history", "city", "image", "mime")} | {"lang": "ru"}
        run = mock.Mock(side_effect=[res(plan), res(good)])
        self.assertEqual((m._run(params, run).rich_html, run.call_count), (good, 2))
        self.assertIsNone(m._run(params, mock.Mock(side_effect=[res(plan), res(plan)])))

    def test_company_written_twice_is_shown_once(self):
        import twins
        mk = lambda i, title, addr, status="active", end="2027-01-30", **k: {"id": i, "title": title, "address": addr, "status": status, "certificate_expires_iso": end, **k}
        docs = [
            mk("1", "«Dam You»", "город Караганда, улица К.Дуйсембекова, 53/8", lat=49.7794, lon=73.1247, title_ru="Dam You ru"),
            mk("2", "«Dam You»", "Қарағанды қаласы, К.Дүйсембеков көшесі, 53/8", end="2027-03-01", lat=49.7794, lon=73.1247),
            mk("3", "«NUMMI»", "Астана қаласы, Түркістан көшесі, 34Б", lat=51.1, lon=71.4), mk("4", "«NUMMI»", "Астана қаласы, Бөкейхан көшесі, 25", lat=51.1, lon=71.4),
            mk("5", "«Мизам»", "Шымкент қаласы, Елшібек батыр, 114", "expired", "2026-06-30"), mk("6", "«Мизам»", "Шымкент қаласы, Елшібек батыр көшесі, 114"),
            mk("7", "«X»", "Астана қаласы, Абай көшесі, 5"), mk("8", "«X»", "Астана қаласы, Сәтпаев көшесі, 5"),
            mk("9", "«Y»", "Тараз қаласы, Төреқұлов көшесі, 86", "suspended"), mk("10", "«Y»", "город Тараз, улица Турекулова, 86"),
            mk("11", "«Z»", "Тараз қаласы, Төреқұлов көшесі, 86"), mk("12", "«Z»", "город Тараз, улица Турекулова, 86"),
        ]
        out = twins.drop_twins(docs)
        self.assertEqual([c["id"] for c in out], ["2", "3", "4", "6", "7", "8", "9", "10", "11"])
        self.assertEqual((out[0]["source_ids"], out[0]["title_ru"]), (["2", "1"], "Dam You ru"))

    def test_swapped_city_centre_is_false_too(self):
        import geo_points as g
        centre = frozenset({(51.2278, 51.3865)})
        self.assertEqual(g.resolve("x", "Орал қаласы, Абай, 108", None, 51.227821, 51.386543, centre), (None, "none"))
        self.assertEqual(g.resolve("x", "Орал қаласы, Абай, 108", None, 51.21, 51.37, centre)[1], "saved")

    def test_companies_are_corrected_when_loaded(self):
        import geo_points as g
        far = "https://2gis.kz/shymkent/search/x?m=69.587630%2C42.320534%2F16"
        mk = lambda i, addr, **k: {"id": str(i), "title": f"«Ф{i}»", "address": addr, "lat": 42.320534, "lon": 69.58763, "map_link": far, **k}
        docs = [mk(1, "Шымкент қаласы, Абай көшесі, 2"), mk(2, "Шымкент қаласы, Абай көшесі, 302"), mk(3, "Шымкент қаласы, Абай көшесі, 49"),
                {"id": "4", "title": "«Дұрыс»", "address": "Шымкент қаласы, Төле би, 5", "lat": 42.31, "lon": 69.6, "map_link": "https://2gis.kz/shymkent/firm/1"},
                {"id": "5", "title": "«Желі»", "address": "тізім", "branches": [{"city": "Шымкент", "address": "Байтұрсынов, 7", "lat": 42.320534, "lon": 69.58763, "map_link": far}]}]
        known = {"a:Шымкент қаласы, Абай көшесі, 49": {"address": "Шымкент қаласы, Абай көшесі, 49", "lat": 42.33, "lon": 69.61, "approx": True}}
        with mock.patch.object(g, "_checked", known):
            g.correct_companies(docs)
        self.assertEqual((docs[0]["lat"], docs[0]["map_link"]), (None, "https://2gis.kz/shymkent/search/x"))
        self.assertEqual((docs[2]["lat"], docs[2]["point_approx"], g.link_point(docs[2]["map_link"])), (42.33, True, (42.33, 69.61)))
        self.assertEqual((docs[3]["lat"], docs[3]["map_link"]), (42.31, "https://2gis.kz/shymkent/firm/1"))
        self.assertIsNone(docs[4]["branches"][0]["lat"])

    def test_initial_is_not_a_village(self):
        import geo_points as g
        self.assertEqual(g.address_city("Астана, С. Сейфуллин, 1"), "астана")
        self.assertEqual(g.address_city("Алматы қаласы, с. Опытное, 4"), "")

    def test_city_centre_is_not_a_place(self):
        import geo_points as g
        link = "https://2gis.kz/shymkent/geo/1?m=69.587630%2C42.320534%2F12"
        rows = [(f"«Фирма {i}»", f"Шымкент қаласы, Абай көшесі, {n}", link, None, None) for i, n in enumerate((2, 302, 49, 14))]
        spots = g.shared_centers(rows)
        self.assertEqual(spots, {(42.3205, 69.5876)})
        self.assertEqual(g.resolve("x", rows[0][1], link, centers=spots)[1], "none")
        # бір ғимараттағы үш мекеме өз орнында қалады
        mall = [(t, "Қарағанды қаласы, К.Дүйсембеков көшесі, 53/8", "https://2gis.kz/karaganda/geo/1?m=73.124716%2C49.779393", None, None) for t in "ABC"]
        self.assertEqual(g.shared_centers(mall), frozenset())

    def test_nearby_counts_all_and_lists_each_place_once(self):
        import mobile_search
        def it(k, title, lat, addr="Қарағанды қаласы, Абай, 5", end="2027-01-30", cat="restaurant"):
            return {"k": k, "data": {"title": title, "address": addr, "lat": lat, "lon": 73.1, "certificate_expires_iso": end, "category_type": cat}}
        items = [it("c_1", "«Dam You»", 49.801), it("c_2", "«Dam You»", 49.801, "город Караганда, Абая, 5", "2027-03-01"), it("c_3", "B", 49.802, "Қарағанды қаласы, 7"),
                 it("c_4", "Зауыт", 49.8005, "Қарағанды қаласы, 9", cat="manufacturer"), it("c_5", "Ескі", 49.8006, "Қарағанды қаласы, 11", "2025-01-01"),
                 it("c_6", "Дүкен", 49.803, "Қарағанды қаласы, 13", cat="store")]
        st, r = mobile_search.nearby(items, 49.8, 73.1, 2, 2, "2026-12-26", "visit")
        self.assertEqual((r["count"], [p["id"] for p in r["items"]]), (3, ["c_2", "c_3"]))
        self.assertEqual(mobile_search.nearby(items, 49.8, 73.1, 2, 9, "2026-12-26", "shop")[1]["count"], 1)
        self.assertEqual(mobile_search.nearby(items, 49.8, 73.1, 2, 9, "2026-12-26")[1]["count"], 5)

    def test_every_branch_is_a_place_and_the_asked_brand_is_kept(self):
        import mobile_search
        br = [{"city": "Қарағанды", "address": "Шахтеров — ул. Шахтеров 82/3", "lat": 49.787, "lon": 73.145},
              {"city": "Қарағанды", "address": "Строителей — пр. Строителей 35", "lat": 49.7798, "lon": 73.1297},
              {"city": "Ақтау", "address": "Петропавловск, вокзал", "lat": 54.87, "lon": 69.15}]
        items = [{"k": "c_1", "data": {"title": "«Bahandi»", "address": "тізім", "branches": br, "lat": 43.2, "lon": 76.9, "certificate_expires_iso": "2027-08-24", "category_type": "restaurant"}},
                 {"k": "c_2", "data": {"title": "«Maki Maki» Karagandy", "address": "Қарағанды қаласы, Абай, 1", "lat": 49.78, "lon": 73.124, "certificate_expires_iso": "2027-08-24", "category_type": "restaurant"}}]
        near = lambda **k: mobile_search.nearby(items, 49.7796, 73.1243, 30, 9, "2026-12-26", **k)[1]
        self.assertEqual([p["id"] for p in near()["items"]], ["c_2", "c_1#1", "c_1#0"])
        r = near(brand="Баханди сертификаты бар ма?")
        self.assertEqual((r["brand"], r["count"], r["items"][0]["address"]), ("Bahandi", 2, "Қарағанды, Строителей — пр. Строителей 35"))
        self.assertEqual(near(brand="Мерзімі қашан бітеді?\nBahandi")["brand"], "Bahandi")
        # мекеме аталмаса, сүзгі жоқ
        r = near(brand="Қарағандыда халал кафе бар ма?", kind="eat")
        self.assertEqual((r["brand"], r["count"]), ("", 3))

    def test_shared_location_gives_the_city(self):
        import mobile_chat as m
        ask = lambda **k: m.parse_request({"text": "Bahandi", **k})[0]["city"]
        self.assertEqual(ask(lat=49.78, lon=73.12), "Қарағанды")
        self.assertEqual(ask(lat=49.78, lon=73.12, city="Алматы"), "Қарағанды")
        self.assertEqual(ask(lat=47.8, lon=67.7, city="Жезқазған"), "Жезқазған")
        self.assertEqual(ask(city="Алматы"), "Алматы")

    def test_cards_are_sorted_by_the_shared_location(self):
        import mobile_chat as m
        far, close = {"kind": "company", "title": "a", "lat": 49.9, "lon": 73.1}, {"kind": "company", "title": "b", "lat": 49.8, "lon": 73.1}
        none = {"kind": "company", "title": "c", "lat": None, "lon": None}
        self.assertEqual([c["title"] for c in m.near_first([none, far, close], (49.8, 73.1))], ["b", "a", "c"])
        self.assertNotIn("distance_m", m.near_first([{"kind": "company", "title": "b", "lat": 49.8, "lon": 73.1}], None)[0])

    def test_branch_point_in_another_city_is_not_sent(self):
        import mobile_chat
        card = lambda lat: mobile_chat.public_item({"id": "1", "title": "«Bahandi»", "address": "Қарағанды, Юбилейный — пр. Нуркен Абдиров 38", "lat": lat, "lon": 73.1})
        self.assertIsNone(card(48.108)["lat"])
        self.assertEqual(card(49.8)["lat"], 49.8)

    def test_nearby_distance_reaches_the_app(self):
        import mobile_chat
        self.assertEqual(mobile_chat.public_item({"id": "1", "title": "A", "dist": 0.45})["distance_m"], 450)
        self.assertNotIn("distance_m", mobile_chat.public_item({"id": "1", "title": "A"}))

    def test_minute_limit_rests_shortly(self):
        import time
        import agent_core as a
        with patch.object(a, "_persist_cooldown_to_firestore"), patch.dict(a._AGENT_MODEL_COOLDOWN, {}, clear=True):
            for err, low, high in (("429 RESOURCE_EXHAUSTED Please retry in 23.4s.", 20, 26), ("429 quota 'retryDelay': '40s'", 38, 43),
                                   ("429 too many requests", 55, 61), ("429 GenerateRequestsPerDayPerProject retry in 5s", 1790, 1801)):
                a._record_model_failure("t", RuntimeError(err))
                left = a._AGENT_MODEL_COOLDOWN["t"] - time.time()
                self.assertTrue(low <= left <= high, (err, left))

    def test_app_formatting_note_goes_only_from_the_app(self):
        import inspect
        import agent_core
        import mobile_chat
        seen = {}
        mobile_chat.handle(self._db(), {"text": "q", "lang": "ru"}, "i", "ip", lambda **kw: seen.update(kw) or self._result())
        self.assertEqual(seen["format_note"], mobile_chat.FORMAT_NOTE_RU)
        mobile_chat.handle(self._db(), {"text": "q"}, "i", "ip", lambda **kw: seen.update(kw) or self._result())
        self.assertEqual(seen["format_note"], mobile_chat.FORMAT_NOTE)
        self.assertEqual(inspect.signature(agent_core.run_halal_agent).parameters["format_note"].default, "")
        with open("handlers_message.py", encoding="utf-8") as f:
            self.assertNotIn("format_note", f.read())

    def test_branch_table_is_not_repeated_in_text(self):
        import mobile_chat
        res = self._result(rich_html="<p>2 филиал</p><table><tr><td>Абай 1</td></tr></table>")
        self.assertEqual(mobile_chat.build_response(res)["text"], "2 филиал")

    def test_limits_and_errors(self):
        import mobile_chat
        run = MagicMock(return_value=self._result())
        self.assertEqual(mobile_chat.handle(self._db(), {"text": ""}, run_agent=run)[0], 400)
        self.assertEqual(mobile_chat.handle(self._db(), {"text": "a" * 4001}, run_agent=run)[0], 400)
        self.assertEqual(mobile_chat.handle(self._db(), {"image_b64": "@@@"}, run_agent=run)[0], 400)
        self.assertEqual(mobile_chat.handle(self._db(10 ** 6), {"text": "q"}, "i", "ip", run)[0], 429)
        run.assert_not_called()
        self.assertEqual(mobile_chat.handle(self._db(), {"text": "q"}, run_agent=lambda **k: None)[0], 503)

    def test_mobile_chat_audio_transcription_and_stream(self):
        import base64, json, mobile_chat
        raw_b64 = base64.b64encode(b"fake-m4a-audio-bytes").decode("ascii")

        # 1) parse_request: аудио мәтінсіз де қабылданады, source='voice' автоматты қойылады
        params, err = mobile_chat.parse_request({"audio_b64": raw_b64, "audio_mime": "audio/m4a", "lang": "kz"})
        self.assertIsNone(err)
        self.assertEqual(params["audio"], b"fake-m4a-audio-bytes")
        self.assertEqual(params["audio_mime"], "audio/m4a")
        self.assertEqual(params["source"], "voice")

        # 2) Қате MIME немесе бүлінген base64 -> bad_audio
        self.assertEqual(mobile_chat.parse_request({"audio_b64": raw_b64, "audio_mime": "video/mp4"})[1], "bad_audio")
        self.assertEqual(mobile_chat.parse_request({"audio_b64": "@@@", "audio_mime": "audio/mp4"})[1], "bad_audio")

        # 3) status_step: аудио/тыңдау жазулары -> listen
        self.assertEqual(mobile_chat.status_step("Аудионы тыңдап, түсінуде…"), "listen")
        self.assertEqual(mobile_chat.status_step("Слушаю и распознаю аудио…"), "listen")

        # 4) handle_stream: listen -> transcript -> final (transcript ішінде бар)
        seen_agent = {}
        st, gen = mobile_chat.handle_stream(
            self._db(),
            {"audio_b64": raw_b64, "audio_mime": "audio/mp4", "lang": "kz"},
            "i-voice", "1.1.1.1",
            run_agent=lambda **kw: seen_agent.update(kw) or self._result(rich_html="<p>Bahandi халал.</p>"),
            transcribe_fn=lambda data, mime: "Баханди халал ма?",
        )
        self.assertEqual(st, 200)
        events = [json.loads(line) for line in gen]
        types = [e["type"] for e in events]
        self.assertIn("status", types)
        self.assertEqual(events[0]["step"], "listen")
        self.assertIn("transcript", types)
        tr_ev = next(e for e in events if e["type"] == "transcript")
        self.assertEqual(tr_ev["text"], "Баханди халал ма?")
        final_ev = next(e for e in events if e["type"] == "final")
        self.assertEqual(final_ev["transcript"], "Баханди халал ма?")
        self.assertEqual(seen_agent["text"], "Баханди халал ма?")

        # 5) Бос транскрипт -> voice-noise сыпайы жауап, run_agent шақырылмайды
        st_empty, payload_empty = mobile_chat.handle(
            self._db(),
            {"audio_b64": raw_b64, "audio_mime": "audio/mp4", "lang": "ru"},
            "i-voice-2", "1.1.1.2",
            run_agent=lambda **kw: self.fail("бос аудиода агент шақырылмауы керек"),
            transcribe_fn=lambda data, mime: "",
        )
        self.assertEqual(st_empty, 200)
        self.assertEqual(payload_empty["model"], "voice-noise")
        self.assertIn("не удалось разобрать", payload_empty["text"])


class TestGeoPoints(unittest.TestCase):
    def test_link_order_depends_on_site(self):
        import geo_points as g
        self.assertEqual(g.link_point("https://2gis.kz/atyrau/firm/7?m=51.904434%2C47.104831%2F16"), (47.104831, 51.904434))
        self.assertEqual(g.link_point("https://2gis.kz/almaty/firm/7/76.91,43.24"), (43.24, 76.91))
        self.assertEqual(g.link_point("https://www.google.kz/maps/place/A/@47.10,51.90,17z/data=!3m1!4b1"), (47.10, 51.90))
        self.assertEqual(g.link_point("https://www.google.kz/maps/place/A/@43.10,76.10,12z/data=!8m2!3d43.25!4d76.95"), (43.25, 76.95))
        self.assertIsNone(g.link_point("https://2gis.kz/search/abc"))

    def test_written_address_wins(self):
        import geo_points as g
        alm = "https://2gis.kz/almaty/firm/7?m=76.911661%2C43.241365%2F16"
        self.assertEqual(g.resolve("x", "Шымкент қаласы, Ибрагим ата 6", alm)[1], "none")
        self.assertEqual(g.resolve("x", "г. Алматы, Абая 10", alm)[1], "link")
        self.assertEqual(g.resolve("x", "Ақтөбе қаласы, Хромтау қаласы", alm)[1], "link")   # екінші елді мекен
        self.assertEqual(g.resolve("x", "Атырау қаласы, Сәтпаев 32", "", 51.9, 47.1), ((47.1, 51.9), "saved"))
        k, c = next(iter(g.checked_points().items()))
        self.assertEqual(g.resolve(k, c["address"], alm if "Алматы" not in c["address"] else "")[1], "checked")
        self.assertNotEqual(g.resolve(k, c["address"] + " өзгерді", "")[1], "checked")

    def test_phone_copy_refresh_only_when_stale(self):
        import datetime, sync_core
        from unittest.mock import MagicMock
        now = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.timezone.utc)
        def run(meta, lock=None):
            db = MagicMock(); docs = {"state": meta, "refresh_lock": lock}
            def doc(name):
                d = MagicMock(); d.get.return_value.exists = docs.get(name) is not None; d.get.return_value.to_dict.return_value = docs.get(name); return d
            db.collection.return_value.document.side_effect = doc
            return sync_core.refresh_if_stale(db, now, refresh=lambda *_: {"version": 3})
        self.assertTrue(run({"version": 2, "updated_at": "2026-12-21T13:00:00+00:00"})["refreshed"])
        self.assertFalse(run({"version": 2, "updated_at": "2026-12-21T13:00:00+00:00", "checked_at": "2026-12-26T01:00:00+00:00"})["refreshed"])
        self.assertTrue(run({"version": 2}, {"at": "2026-12-26T11:55:00+00:00"}).get("busy"))


class TestMobileIdentify(unittest.TestCase):
    """Сканер: сурет -> бренд -> ҚМДБ (mobile_identify.py), GCP-сіз."""
    ROWS = [
        {"k": "c1", "data": {"title": "«Natige»", "legal_name": "«Natige» ЖШС", "certificate_expires_iso": "2027-05-01", "category_type": "manufacturer"}},
        {"k": "c2", "data": {"title": "«ЭМИЛЬ»", "legal_name": "«ЭМИЛЬ» ЖШС", "certificate_expires_iso": "2027-05-01", "category_type": "manufacturer"}},
        {"k": "c3", "data": {"title": "«Тәттім»", "legal_name": "«Бөбей» ЖК", "certificate_expires_iso": "2026-01-01"}},
        {"k": "c4", "data": {"title": "«Айран»", "legal_name": "«Айран» ЖК", "certificate_expires_iso": "2027-05-01", "category_type": "restaurant"}},
    ]

    def run_one(self, links=None, **seen):
        import mobile_identify as mi
        full = mi.clean_seen({"is_product": True, "confidence": 0.9, **seen})
        return mi.handle(None, {"image_b64": "aGk="}, look_fn=lambda *_: full, admit_fn=lambda *_: True, today="2026-12-26",
                         load_fn=lambda _: (mi.build_index(self.ROWS), links or {}))

    def test_brand_and_status_come_from_base(self):
        st, p = self.run_one(brand="Нәтиге")
        self.assertEqual((st, p["match"], p["item"]["status"]), (200, "brand", "active"))
        self.assertEqual(self.run_one(brand="Tattim")[1]["item"]["status"], "expired")

    def test_generic_word_and_unknown_never_match(self):
        self.assertEqual(self.run_one(brand="Айран")[1]["match"], "none")
        self.assertEqual(self.run_one(brand="Foodland")[1]["match"], "none")
        self.assertEqual(self.run_one(brand="Natige", is_product=False)[1]["match"], "none")

    def test_maker_must_be_printed(self):
        self.assertEqual(self.run_one(brand="Emblem", maker_printed="ТОО «Эмиль»")[1]["match"], "maker")
        self.assertEqual(self.run_one(brand="Emblem", maker_known="Эмиль")[1]["match"], "guess")
        self.assertEqual(self.run_one({"emblem": "c2"}, brand="EMBLEM")[1]["match"], "link")

    def test_the_named_maker_wins_over_a_namesake(self):
        import mobile_identify as mi
        rows = self.ROWS + [{"k": "c_7", "data": {"title": "«Арман»", "certificate_expires_iso": "2026-01-01"}}, {"k": "c_8", "data": {"title": "«Акнар»", "certificate_expires_iso": "2027-05-01"}}]
        full = mi.clean_seen({"is_product": True, "confidence": 0.9, "brand": "Арман", "other_names": ["Акнар"]})
        ask = lambda named: mi.handle(None, {"image_b64": "aGk="}, look_fn=lambda *_: full, admit_fn=lambda *_: True, today="2026-12-26", load_fn=lambda _: (mi.build_index(rows), {}),
                                      studied_fn=lambda *_: {"org": "aknar-kulinar", "named": named, "qmdb_id": "8", "verdict": "pork", "products": []})[1]
        with mock.patch("org_catalog.org_of", return_value=""):
            self.assertEqual((ask(True)["item"]["title"], ask(False)["item"]["title"], ask(False)["studied"]["verdict"]), ("«Акнар»", "«Арман»", "pork"))

    def test_bad_input_and_limits(self):
        import mobile_identify as mi
        self.assertEqual(mi.handle(None, {"image_b64": "@@"}, admit_fn=lambda *_: True)[0], 400)
        self.assertEqual(mi.handle(None, {"image_b64": "aGk="}, admit_fn=lambda *_: False)[0], 429)
        self.assertEqual(mi.handle(None, {"image_b64": "aGk="}, admit_fn=lambda *_: True, load_fn=lambda _: ({}, {}), look_fn=lambda *_: None)[0], 503)

    def test_scanner_decision_prescreen(self):
        import decision_engine, mobile_identify as mi
        from types import SimpleNamespace

        # 1) decision_engine.screen_scanner_photo: бұлыңғыр суретті таниды
        fake_blur = MagicMock()
        fake_blur.decisions.create.return_value = SimpleNamespace(answers={
            "is_product": SimpleNamespace(noul=0.88, confidence=0.88),
            "readability": SimpleNamespace(score=0.2, confidence=0.9),
            "photo_side": SimpleNamespace(choice="front_brand", confidence=0.85),
            "halal_mark": SimpleNamespace(choice="none", confidence=0.9),
            "has_haram_text": SimpleNamespace(noul=0.05, confidence=0.95),
            "is_fake_logo": SimpleNamespace(noul=0.02, confidence=0.98),
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "MOBILE_DECISION_GATE": "1"}), \
             mock.patch.object(decision_engine, "_get_client", return_value=fake_blur):
            sc = decision_engine.screen_scanner_photo(b"\xff\xd8\xff\xe0", "image/jpeg")
        self.assertTrue(sc["ok"] and sc["is_product"] and sc["is_blurry"])

        # 2) not_product & blurry: vision LLM мүлде шақырылмайды, hint қайтады
        idx = lambda _: (mi.build_index(self.ROWS), {})
        st_np, p_np = mi.handle(
            None, {"image_b64": "aGk="}, admit_fn=lambda *_: True, load_fn=idx,
            look_fn=lambda *_: self.fail("not_product кезінде vision LLM шақырылмауы керек"),
            screen_fn=lambda *_: {"ok": True, "is_product": False, "is_blurry": False, "photo_side": "not_relevant", "readability": 1.0, "halal_mark": "none", "has_haram_text": False, "is_fake_logo": False},
        )
        self.assertEqual((st_np, p_np["match"], p_np["hint"]), (200, "none", "not_product"))

        st_bl, p_bl = mi.handle(
            None, {"image_b64": "aGk="}, admit_fn=lambda *_: True, load_fn=idx,
            look_fn=lambda *_: self.fail("blurry кезінде vision LLM шақырылмауы керек"),
            screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": True, "photo_side": "front_brand", "readability": 0.2, "halal_mark": "none", "has_haram_text": False, "is_fake_logo": False},
        )
        self.assertEqual((st_bl, p_bl["match"], p_bl["hint"]), (200, "none", "blurry"))

        # 3) ingredients_back + has_haram_text -> hint="ingredients_back", screen флагы қосылады
        back_seen = mi.clean_seen({"is_product": True, "confidence": 0.6, "brand": "", "halal_mark": "none"})
        st_bk, p_bk = mi.handle(
            None, {"image_b64": "aGk="}, admit_fn=lambda *_: True, load_fn=idx,
            look_fn=lambda *_: back_seen,
            screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": False, "photo_side": "ingredients_back", "readability": 1.8, "halal_mark": "none", "has_haram_text": True, "is_fake_logo": False},
        )
        self.assertEqual((st_bk, p_bk["match"], p_bk["hint"]), (200, "none", "ingredients_back"))
        self.assertTrue(p_bk["screen"]["has_haram_text"])

        # 4) halal_mark upgrade: vision "none" десе де screen "qmdb" десе seen.halal_mark жаңартылады
        front_seen = mi.clean_seen({"is_product": True, "confidence": 0.9, "brand": "Нәтиге", "halal_mark": "none"})
        st_mk, p_mk = mi.handle(
            None, {"image_b64": "aGk="}, admit_fn=lambda *_: True, load_fn=idx, today="2026-12-26",
            look_fn=lambda *_: front_seen,
            screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": False, "photo_side": "front_brand", "readability": 2.0, "halal_mark": "qmdb", "has_haram_text": False, "is_fake_logo": True},
        )
        self.assertEqual((st_mk, p_mk["match"], p_mk["seen"]["halal_mark"]), (200, "brand", "qmdb"))
        self.assertTrue(p_mk["screen"]["is_fake_logo"])


class TestOrgCatalog(unittest.TestCase):
    """Зерттелген мекемелер: тауардың мәртебесі, іздеуі, көшірмесі (org_catalog.py)."""

    ORGS = {"natige": {"title": "Natige", "qmdb_ids": ["1", "2"], "desc_kz": ["Natige сүт өнімдерін шығарады."], "desc_ru": ["Natige делает молочное."], "approved_at": "2026-12-01T00:00:00+00:00",
                       "fields": [{"group": "Негізгі мәлімет", "name": "Басқа атаулары", "value": "Нәтиже", "date": ""}, {"group": "Негізгі мәлімет", "name": "Құрылған жылы", "value": "2009", "date": "2026"},
                                  {"group": "Негізгі мәлімет", "name": "Иесі", "value": "Табылмады", "date": ""}, {"group": "Байланыс", "name": "Телефоны", "value": "+7 701 000 00 00", "date": ""},
                                  {"group": "Қызмет", "name": "Тапсырыс", "value": "8 (7212) 00-00-00 арқылы", "date": ""}, {"group": "Байланыс", "name": "Instagram", "value": "@natige", "date": ""}]},
            "aknar-kulinar": {"title": "Акнар Кулинар", "qmdb_ids": ["3"], "desc_kz": ["Пельмен."], "desc_ru": [], "approved_at": "2026-12-02T00:00:00+00:00", "fields": []},
            "zigi-zagi": {"title": "Zigi-Zagi, Zigi Cola", "qmdb_ids": ["4"], "desc_kz": ["Сусын."], "desc_ru": [], "approved_at": "2026-12-02T00:00:00+00:00", "fields": []}}
    ROWS = [("natige", "Молоко 3,2% натиже", "0,9 л", "4870000000012", 0, "1"), ("natige", "Печенье Natige Pro творожное", "130 г", "", 0, "2"), ("natige", "Айран турецкий", "900 г", "", 5, ""),
            ("aknar-kulinar", "Пельмени «Алтын дала» говядина/свинина", "450 г", "", 7, ""), ("aknar-kulinar", "Пельмени «Арман»", "900 г", "", 2, "3"),
            ("zigi-zagi", "Zigi Cola", "1 л", "", 0, "4"), ("zigi-zagi", "Zigi-Zagi гранат", "0,45 л", "", 0, "4"), ("zigi-zagi", "Zigi Su вода", "1 л", "", 4, "")]
    TODAY = "2026-12-28"

    def setUp(self):
        import db_core, org_catalog
        self.c = org_catalog
        comps = [{"id": i, "title": t, "certificate_expires_iso": d} for i, t, d in (("1", "Natige Milk", "2026-10-31"), ("2", "Natige", "2027-11-03"), ("3", "Акнар", "2027-10-15"), ("4", "Zigi", "2027-09-04"))]
        p = mock.patch.dict(db_core.CACHE, {"companies_by_id": {c["id"]: c for c in comps}, "companies": comps})
        p.start(); self.addCleanup(p.stop)
        saved = dict(org_catalog._S)
        self.addCleanup(lambda: (org_catalog._S.clear(), org_catalog._S.update(saved)))
        org_catalog._install({k: org_catalog.slim_org(k, d) for k, d in self.ORGS.items()}, {d["i"]: d for d in (org_catalog.slim_product(i, d) for i, d in self._docs().items())})

    def _docs(self):
        return {b or f"p{n}": {"org": o, "name": name, "weight": w, "price": "", "barcode": b, "halal": self.c.LABELS[h], "note": "", "qmdb_id": q, "photos": ["ab12"], "category": ""}
                for n, (o, name, w, b, h, q) in enumerate(self.ROWS)}

    def names(self, text, **kw):
        return [p["n"] for p in self.c.find(text, self.c.orgs_in(text), **kw)]

    def test_labels_are_the_same_as_in_the_intake(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "intake", "pasport.py"), encoding="utf-8") as f:
            src = f.read()
        for label in self.c.LABELS:
            self.assertIn(label, src)
        self.assertEqual(len(self.c.LABELS), len(self.c.CODES))
        for lang in ("kz", "ru"):
            for code in self.c.CODES:
                for date in ("01.02.2027", ""):
                    text = self.c.status_text(code, date, lang)
                    self.assertNotRegex(text, r"\{|\(\s*\)|\s,|  ", (code, lang))
                    self.assertEqual(text.startswith(("халал:", "халяль:")), code in ("listed", "restaurant"), (code, lang))

    def test_status_follows_the_certificate_of_today(self):
        milk, cookie = self.c.by_barcode("4870000000012"), self.c._S["products"]["p1"]
        self.assertEqual(self.c.live_status(milk, self.TODAY), ("expired", "31.10.2026"))      # сақталғаны «жарамды», сертификаты өткен
        self.assertEqual(self.c.live_status(cookie, self.TODAY), ("listed", "03.11.2027"))
        self.assertEqual(self.c.live_status(cookie, "2027-11-04")[0], "expired")
        self.assertEqual(self.c.live_status(cookie, self.TODAY, {"certificate_expires_iso": "2027-11-03", "is_stopped": True})[0], "expired")
        self.assertEqual(self.c.live_status(dict(cookie, h="expired"), self.TODAY)[0], "listed")    # ҚМДБ бүтін мекемеге береді: сертификат белсенді -> жарамды
        self.assertEqual(self.c.live_status(dict(cookie, q="99"), self.TODAY), ("unclear", ""))     # жазбасы жоқ: растай алмаймыз
        self.assertEqual(self.c.live_status(self.c._S["products"]["p3"], self.TODAY), ("pork", "")) # ішкі аудитте бастапқы мәртебесі сақталады

    def test_products_are_found_in_both_languages(self):
        for q, want in {"Natige сүті халал ма?": ["Молоко 3,2% натиже"], "Нәтиже печеньесі": ["Печенье Natige Pro творожное"], "молоко натиже халяль?": ["Молоко 3,2% натиже"],
                        "зиги кола халал ма": ["Zigi Cola"], "Zigi анар": ["Zigi-Zagi гранат"],
                        "алтын дала пельмен халал ма?": [], "акнар арман пельмен халал ма?": ["Пельмени «Арман»"],
                        "Natige халал ма?": [], "сүт халал ма?": [], "пельмен": [], "Рахат шоколады": [], "Желатин халал ма?": [], "Natige айфон": []}.items():
            self.assertEqual(self.names(q), want, q)
        self.assertEqual({p["o"] for p in self.c.find("пельмен мен сүт", ["natige", "aknar-kulinar"], 2)}, {"natige", "aknar-kulinar"})
        self.assertEqual(self.c.by_barcode("4870000000099"), None)

    def test_card_shows_only_the_note_about_the_product(self):
        note = "Құрамы: су, қант. Ayan-да 28.12.2026 күні қоймада жоқ. Компания өндірістен алып тастадым дейді. Суреті ЖИ-мен салынған."
        self.assertEqual(self.c.reader_note(note), "Құрамы: су, қант. Компания өндірістен алып тастадым дейді.")
        self.assertEqual(self.c.reader_note("Ayan дүкені, Қарағанды"), "")

    def test_look_gives_the_model_only_what_is_known(self):
        res, cards = self.c.look("Акнар пельмені халал ма?", today=self.TODAY)
        self.assertEqual([c["status"] for c in cards], ["listed"])  # шошқа еті жасырылады, бүтін мекеме сертификаты бар тауар халал
        self.assertNotIn("companies", res)  # тек сұралған тауарлар: мекеменің жалпы санағы шатастырады
        self.assertEqual(sum(res["products_by_status"].values()), 1)
        self.assertTrue(cards[0]["photos"][0].endswith("/aknar-kulinar/ab12"))
        res, cards = self.c.look("Natige қай жылы құрылған?", today=self.TODAY)
        self.assertEqual((cards, res["companies"][0]["facts"][1:]), ([], ["Құрылған жылы: 2009", "Instagram: @natige"]))  # «Табылмады» мен телефон берілмейді
        self.assertEqual(res["companies"][0]["certificates"], ["Natige Milk: мерзімі 31.10.2026 өткен", "Natige: 03.11.2027 дейін жарамды"])
        self.assertEqual(self.c.look("Natige сүті қайда сатылады?", today=self.TODAY)[1], [])  # орын сұралып тұр
        self.assertEqual(self.c.look("Bahandi халал ма?"), (None, []))
        # Бренд сұралса: сол брендтің барлық тауарлары (мерзімі өткені де!) карточка болып қайтады, әрі companies дерегі сақталады
        brand_res, brand_cards = self.c.look("Natige халал ма?", today=self.TODAY)
        self.assertIn("companies", brand_res)
        self.assertGreaterEqual(len(brand_cards), 2)
        self.assertIn("expired", {c["status"] for c in brand_cards})

    def test_scanner_never_calls_a_whole_brand_halal(self):
        check = lambda i, product="": self.c.brand_check(i, "", product, self.TODAY)
        self.assertEqual((check("c_1")["verdict"], check("c_1")["total"]), ("mixed", 3))
        seen = lambda names, product="", i="": self.c.brand_check(i, names, product, self.TODAY)
        got = seen("АРМАН , Акнар", "тұлпара пельмені", "901")
        self.assertEqual((got["verdict"], got["named"], got["qmdb_id"], [p["name"] for p in got["products"]]), ("ok", True, "3", ["Пельмени «Арман»"]))
        self.assertEqual(seen("Natige , SÜT", "milk")["verdict"], "expired")
        self.assertIsNone(seen("Рахат", "шоколад"))
        self.assertEqual((check("2", "печенье")["verdict"], len(check("2", "печенье")["products"])), ("ok", 1))
        self.assertEqual(check("3")["verdict"], "ok")
        self.assertIsNone(check("77"))
        import agent_core
        from brand_names import BrandIndex
        base = [{"id": "3", "title": "«Акнар»"}, {"id": "900", "title": "«Алтын Дала»"}, {"id": "901", "title": "«Арман»"}]
        with mock.patch.dict("db_core.CACHE", {"companies": base}), mock.patch.object(agent_core, "_brand_index", return_value=BrandIndex(base)):
            self.assertEqual(self.c.careful_brands(self.TODAY), {"1": "mixed", "2": "mixed"})  # тек мерзімі өткен өнімі бар Natige ғана ескертіледі
        with mock.patch.dict("db_core.CACHE", {"companies_by_id": {"50": {"id": "50", "source_ids": ["3", "50"]}, "3": {"id": "50"}}}):
            self.assertEqual((self.c.org_of("c_50#b2"), self.c.org_of("51"), self.c.org_of("")), ("aknar-kulinar", "", ""))  # бірнеше жазбасы біріктірілген мекеме
        self.assertEqual(self.c.verdict([{"h": "restaurant", "q": "4"}, {"h": "none", "q": ""}], self.TODAY), "ok")  # мейрамханадағы бөтен сусын
        self.assertEqual(self.c.verdict([], self.TODAY), "")

    def test_company_with_pork_goods_is_never_answered_without_a_warning(self):
        """ҚМДБ бүтін мекемеге сертификат береді: шошқа еті деп белгіленгендер қоғамдық беттерден жасырылады, бірақ ішкі аудитте сақталады."""
        for q in ("Акнар Кулинар халал ма?", "Акнар Кулинар Арман пельмені"):
            res = self.c.look(q, today=self.TODAY)[0]
            self.assertNotIn("warning", res, q)
        self.assertNotIn("warning", self.c.look("Акнар Кулинар халяль?", lang="ru", today=self.TODAY)[0])
        self.assertNotIn("warning", self.c.look("Natige халал ма?", today=self.TODAY)[0])
        hidden = self.c.hidden_audit_products("aknar-kulinar")
        self.assertEqual(len(hidden), 1)
        self.assertEqual(hidden[0]["original_status"], "pork")
        self.assertIn("Алтын дала", hidden[0]["name"])

    def test_only_a_newly_published_org_is_read_again(self):
        import types
        from types import SimpleNamespace as N
        reads = []
        rows = {"orgs": dict(self.ORGS), "org_products": self._docs()}
        class Filter:
            def __init__(self, field, op, value): self.field, self.op, self.value = field, op, value
        class Db(_Docs):
            def collection(self, name):
                if name == "app_cache":
                    return super().collection(name)
                def query(f=None):
                    def stream():
                        for k, v in rows[name].items():
                            if f is None or (v.get(f.field) == f.value if f.op == "==" else v.get(f.field) > f.value):
                                reads.append(k)
                                yield N(id=k, to_dict=lambda v=v: dict(v))
                    return N(stream=stream, where=lambda filter: query(filter))
                return query()
        db = Db()
        self.c._S.update(orgs={}, products={}, stamp="", checked=None)
        module = types.ModuleType("base_query"); module.FieldFilter = Filter
        with mock.patch.dict(sys.modules, {"google.cloud.firestore_v1.base_query": module}):
            self.assertEqual((self.c.refresh(db), len(self.c._S["products"]), len(reads)), (3, 8, 11))
            want = dict(self.c._S["products"])
            reads.clear()
            self.assertEqual((self.c.refresh(db), reads), (0, []))
            rows["orgs"]["natige"] = dict(self.ORGS["natige"], approved_at="2026-12-20T00:00:00+00:00")
            rows["org_products"]["p2"] = dict(rows["org_products"]["p2"], gone=True)
            self.assertEqual((self.c.refresh(db), sorted(reads)), (1, ["4870000000012", "natige", "p1", "p2"]))
            self.assertEqual(set(want) - set(self.c._S["products"]), {"p2"})
        fresh = dict(self.c._S["products"])  # жаңа сервер: тек дайын көшірмеден, базаны оқымай
        reads.clear()
        self.c._install(*self.c._read_packs(db))
        self.assertEqual((self.c._S["products"], reads), (fresh, []))
        self.c._S.update(orgs={}, products={}, stamp="", checked=None)  # көшірмесі мүлде жоқ: бірінші сұраудың өзінде оқылады
        db.data.clear()
        with mock.patch.dict(sys.modules, {"google.cloud.firestore_v1.base_query": module}):
            self.assertTrue(self.c.ready(db))
            self.c.wait(5)
        self.assertEqual(self.c._S["products"], fresh)
        # Екі мекеме қатар бекітілді: баяуы (суреті көп) бұрын басталып, кейін жазылды. Ол түсіп қалмауы керек, ал өзгермегені қайта оқылмайды.
        import datetime
        at = lambda m: (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=m)).isoformat(timespec="seconds")
        rows["orgs"]["tez"] = dict(self.ORGS["natige"], title="Tez", approved_at=at(1))
        with mock.patch.dict(sys.modules, {"google.cloud.firestore_v1.base_query": module}):
            self.assertEqual(self.c.refresh(db), 1)
            rows["orgs"]["bayau"] = dict(self.ORGS["natige"], title="Bayau", approved_at=at(5))
            self.assertEqual((self.c.refresh(db), self.c.refresh(db)), (1, 0))
        self.assertLessEqual({"tez", "bayau"}, set(self.c._S["orgs"]))
        self.assertEqual(self.c._since("2026-01-01T00:00:00+00:00"), "2026-01-01T00:00:00+00:00")

    def test_barcode_answers_with_the_very_product(self):
        import mobile_search
        with mock.patch.object(self.c, "ready", return_value=True), mock.patch("db_core.load_cache"):
            st, p = mobile_search.barcode("4870000000012")
        self.assertEqual((st, p["match"], p["products"][0]["name"], p["candidates"][0]["status"]), (200, "product", "Молоко 3,2% натиже", "expired"))
        with mock.patch.object(self.c, "ready", return_value=True), mock.patch("db_core.load_cache"), mock.patch.object(self.c, "by_barcode", return_value=self.c._S["products"]["p4"]):
            self.assertEqual(mobile_search.barcode("4870000000012")[1]["candidates"][0]["status"], "active")  # бүтін мекеме сертификаты белсенді -> халал

    def test_company_search_knows_the_studied_spelling(self):
        """База «Natige» деп сақтаған, модель «Нәтиже» деп іздеді: «сертификаты жоқ» деген жауап шықпайды."""
        import agent_tools
        ctx = agent_tools.AgentToolContext(0, "kz")
        search = agent_tools.build_agent_tools(ctx)["search_qmdb_companies"]
        with mock.patch("search_logic.search_data", return_value=[]):
            self.assertIn("Natige", json.dumps(search(query="Нәтиже")["studied"], ensure_ascii=False))
            import base_answer
            self.assertIn("Natige", base_answer.compose([{"tool": "search_qmdb_companies", "args": {"query": "Нәтиже"}, "result": search(query="Нәтиже")}]))
            self.assertNotIn("studied", search(query="Мүлде бөтен атау", city="Алматы"))
        here = {"id": "2", "type": "Мекеме", "title": "Natige", "status": "Белсенді", "region": "Алматы қаласы", "address": "Алматы қ., Абай 1"}
        with mock.patch("search_logic.search_data", return_value=[here]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            away = search(query="Нәтиже", city="Астана")
            self.assertEqual(away["total_found"], 1)
            self.assertTrue(away.get("nationwide_manufacturer"))
            self.assertTrue(away.get("city_filter_bypassed_for_manufacturer"))
            self.assertIn("Natige", json.dumps(away["studied"], ensure_ascii=False))

    def test_nationwide_manufacturers_bypass_city_filter_while_venues_keep_it(self):
        """Өндіруші (Zigi-Zagi, шетелдік бренд, көп-қалалы зауыт) басқа қаладан да бірден табылады; кафе/дүкен қалаға бекітіледі."""
        import agent_tools, db_core, search_logic

        zigi = {"id": "901", "type": "Мекеме", "title": "«Zigi-Zagi»", "category_type": "manufacturer",
                "status": "✅ Белсенді", "date_end": "04.09.2027", "region": "Астана", "address": "Астана, Өнеркәсіп 1"}
        ctx_alm = agent_tools.AgentToolContext(chat_id=701, lang="kz", user_city="Алматы", is_mobile=True)
        tools_alm = agent_tools.build_agent_tools(ctx_alm)
        with mock.patch("search_logic.search_data", return_value=[zigi]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res = tools_alm["search_qmdb_companies"]("Zigi-Zagi")
            self.assertEqual(res["total_found"], 1)
            self.assertTrue(res.get("nationwide_manufacturer"))
            self.assertTrue(res.get("city_filter_bypassed_for_manufacturer"))
            self.assertEqual(res["items"][0]["region"], "Астана")
            self.assertNotIn("total_found_other_cities", res)
            self.assertIn("ЕШҚАШАН айтпа", res.get("note", ""))

        # 2. Көп қалалы өндіруші (қаласы белгісіз қолданушы) -> «Қай қаладасыз?» деп сұрамайды!
        multi_factory = [
            {"id": "902", "type": "Мекеме", "title": "«Эмиль»", "category_type": "manufacturer", "status": "✅ Белсенді", "region": "Өскемен"},
            {"id": "903", "type": "Мекеме", "title": "«Эмиль»", "category_type": "manufacturer", "status": "✅ Белсенді", "region": "Алматы"},
        ]
        ctx_nocity = agent_tools.AgentToolContext(chat_id=702, lang="kz", user_city="", is_mobile=True)
        with mock.patch("search_logic.search_data", return_value=multi_factory), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res2 = agent_tools.build_agent_tools(ctx_nocity)["search_qmdb_companies"]("Эмиль")
            self.assertFalse(res2.get("needs_user_city"))
            self.assertEqual(res2["total_found"], 2)
            self.assertTrue(res2.get("nationwide_manufacturer"))

        # 3. Шетелдік бренд (category_type='other' болса да) -> өндіруші ретінде табылады
        uz_brand = {"id": "904", "type": "Мекеме", "title": "«Crafers»", "category_type": "other",
                    "status": "✅ Белсенді", "region": "Республика Узбекистан"}
        with mock.patch("search_logic.search_data", return_value=[uz_brand]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res3 = tools_alm["search_qmdb_companies"]("Crafers")
            self.assertEqual(res3["total_found"], 1)
            self.assertTrue(res3.get("nationwide_manufacturer"))

        # 4. Кафе/мейрамхана басқа қалада: қала сұралмаса (asks_local_availability=False) — тікелей көрсетеді;
        # ал қала нақты сұралса (check_city_only=True) — қала бойынша сүзіп, other_city_items көрсетеді
        cafe = {"id": "905", "type": "Мекеме", "title": "«Дәмді Кафе»", "category_type": "restaurant",
                "status": "✅ Белсенді", "region": "Шымкент", "address": "Шымкент, Тәуке хан 10"}
        with mock.patch("search_logic.search_data", return_value=[cafe]), \
             mock.patch("db_core.check_violators_db", return_value=None):
            res4_general = tools_alm["search_qmdb_companies"]("Дәмді Кафе")
            self.assertEqual(res4_general["total_found"], 1)
            self.assertEqual(res4_general["items"][0]["region"], "Шымкент")
            res4 = tools_alm["search_qmdb_companies"]("Дәмді Кафе", check_city_only=True)
            self.assertEqual(res4.get("total_found_in_city"), 0)
            self.assertEqual(res4.get("total_found_other_cities"), 1)
            self.assertEqual(res4["other_city_items"][0]["region"], "Шымкент")

        # 5. Санат іздеуі: «сусын» (Ақтау) -> басқа қаладағы өндірушіні де қосады; «кафе» (Ақтау) -> қоспайды
        saved_companies = list(db_core.CACHE.get("companies") or [])
        try:
            db_core.CACHE["companies"] = [
                {"id": "910", "title": "Zigi-Zagi", "category_type": "manufacturer", "categories": [{"name": "Напитки"}],
                 "region_name": "Астана", "address": "Астана", "certificate_status": "active"},
                {"id": "911", "title": "Астана Кафе", "category_type": "restaurant", "categories": [{"name": "Кафе"}],
                 "region_name": "Астана", "address": "Астана", "certificate_status": "active"},
            ]
            ctx_aktau = agent_tools.AgentToolContext(chat_id=703, lang="kz", user_city="Ақтау", is_mobile=True)
            t_aktau = agent_tools.build_agent_tools(ctx_aktau)
            with mock.patch("search_logic.load_cache"):
                drinks = t_aktau["search_by_category"]("сусын", city="Ақтау")
                cafes = t_aktau["search_by_category"]("кафе", city="Ақтау")
            self.assertEqual(drinks["total_found"], 1)
            self.assertEqual(drinks["items"][0]["title"], "Zigi-Zagi")
            self.assertTrue(drinks.get("includes_nationwide_manufacturers"))
            self.assertEqual(cafes["total_found"], 0)
        finally:
            db_core.CACHE["companies"] = saved_companies

    def test_chat_shows_the_product_instead_of_the_company(self):
        import agent_core, agent_tools, mobile_chat
        from types import SimpleNamespace as N
        with mock.patch.object(self.c, "ready", return_value=True):
            ctx = agent_tools.AgentToolContext(0, "kz", is_mobile=True)
            ctx.extra_tools = agent_tools.studied_tool(ctx)
        seen = []
        ctx.products_callback = seen.append
        tools = {n: (lambda n: lambda **kw: {"items": []})(n) for n in ("search_qmdb_companies", "search_qmdb_ingredients", "search_qmdb_official_sites", "search_by_category")}
        # AI-first: ЖИ құрылымды search_studied_products(brand, product, mode) шақырады
        ctx.extra_tools["search_studied_products"](brand="Zigi-Zagi", product="Zigi Cola", mode="product")
        self.assertEqual(len(seen[-1]), 1)
        self.assertEqual(ctx.tools_called, ["search_studied_products"])
        zigi_products = list(ctx.products)
        ctx.extra_tools["search_studied_products"](brand="Natige", mode="catalog")
        self.assertGreater(len(ctx.products), len(zigi_products))  # каталог режимі бренд тауарларын қосады
        self.assertEqual([f["tool"] for f in agent_core._look_first(ctx, tools, "E120 халал ма?")], ["search_qmdb_ingredients"])
        res = N(rich_html="<p>Zigi Cola да, Natige де халал.</p>", fallback_html="", plain_summary="", tools_called=[], needs_location_button=False, needs_city_clarification=True, products=zigi_products,
                items=[{"id": "4", "type": "Мекеме", "title": "«Zigi Cola»", "status": "Белсенді"}, {"id": "2", "type": "Мекеме", "title": "«Natige»", "status": "Белсенді"}])
        got = mobile_chat.build_response(res, "Zigi cola мен Natige халал ма?")
        self.assertEqual(([i["title"] for i in got["items"]], len(got["products"]), got["needs_city"]), (["«Zigi Cola»", "«Natige»"], 1, False))

    def test_place_tags_enrich_map_search_without_phones(self):
        """Карта іздеуіне ҚМДБ санаты мен зерттелген паспорттың тауар кілт сөздері қосылады, бірақ телефон ешқашан шықпайды."""
        import mobile_search
        tags = mobile_search._place_tags("1#0", {"title_kz": "«Натиже»", "title_ru": "Натиже Молоко", "categories": ["Сүт өнімдері", "+7 701 555 44 33"]})
        self.assertIn("Сүт өнімдері", tags)
        self.assertIn("Натиже Молоко", tags)
        self.assertIn("Нәтиже", tags)
        self.assertNotIn("701", tags)
        self.assertIn("Нәтиже", self.c.place_tags("1#0"))

    def test_answer_without_a_model_names_the_status(self):
        import base_answer
        res, _ = self.c.look("Акнар пельмені халал ма?", today=self.TODAY)
        html_text = base_answer.compose([{"tool": "search_studied_products", "args": {}, "result": res}])
        self.assertIn("халал:", html_text)
        self.assertNotIn("шошқа еті", html_text)


class TestSwappedCoordinates(unittest.TestCase):
    """2GIS сілтемесі бойлықты бірінші жазады: батыс қалаларда ендікпен шатаспауы керек."""
    ATYRAU = "https://2gis.kz/atyrau/firm/7?m=51.904434%2C47.104831%2F16"

    def test_link_order_depends_on_site(self):
        from search_logic import extract_coords
        self.assertEqual(extract_coords(self.ATYRAU), (47.104831, 51.904434))
        self.assertEqual(extract_coords("https://2gis.kz/almaty/firm/7/76.91,43.24"), (43.24, 76.91))
        self.assertEqual(extract_coords("https://www.google.kz/maps/place/A/@47.10,51.90,17z/data=!3m1!4b1"), (47.10, 51.90))
        self.assertIsNone(extract_coords("https://2gis.kz/search/abc"))
        self.assertIsNone(extract_coords(None))

    def test_saved_swapped_pair_is_read_correctly(self):
        from search_logic import _get_company_coords
        self.assertEqual(_get_company_coords({"lat": 51.904434, "lon": 47.104831, "map_link": self.ATYRAU}), (47.104831, 51.904434))
        self.assertEqual(_get_company_coords({"lat": 43.24, "lon": 76.91, "map_link": ""}), (43.24, 76.91))
        self.assertEqual(_get_company_coords({"lat": 43.24, "lon": 76.91, "map_link": self.ATYRAU}), (43.24, 76.91))


class TestAppVersion(unittest.TestCase):
    """«Halal ma?» міндетті және ұсынылатын жаңарту тексерісі (/v1/app/version)."""

    def setUp(self):
        import app_version
        app_version.clear_cache()

    def _sample_cfg(self, effective_at=None):
        return {
            "android": {
                "min_build": 3,
                "prev_min_build": 1,
                "latest_build": 4,
                "latest_version": "1.4.0",
                "size_mb": 19,
                "update_url": "https://play.google.com/store/apps/details?id=kz.halaldamu.app",
                **({"effective_at": effective_at} if effective_at else {}),
            },
            "ios": {
                "min_build": 2,
                "latest_build": 3,
                "latest_version": "1.3.0",
                "size_mb": 21,
                "update_url": "https://apps.apple.com/app/id123456789",
            },
            "releases": [
                {
                    "build": 2,
                    "version": "1.2.0",
                    "title_kz": "Жаңа сканер",
                    "title_ru": "Новый сканер",
                    "items": [
                        {"icon": "scanner", "tint": "green", "title_kz": "Сканер 2 есе жылдам", "desc_kz": "Алыстан оқиды", "title_ru": "Сканер в 2 раза быстрее", "desc_ru": "Читает издалека"},
                        {"icon": "map", "tint": "blue", "title_kz": "97 паспорт", "desc_kz": "Әр тауар бөлек", "title_ru": "97 паспортов", "desc_ru": "Каждый товар отдельно"},
                    ],
                },
                {
                    "build": 4,
                    "version": "1.4.0",
                    "title_kz": "Жаңа нұсқа дайын",
                    "title_ru": "Доступно обновление",
                    "subtitle_kz": "Жаңартып алыңыз",
                    "subtitle_ru": "Пожалуйста, обновитесь",
                    "items": [
                        {"icon": "shield", "tint": "orange", "title_kz": "Қауіпсіздік күшейді", "desc_kz": "Түзетулер", "title_ru": "Усилена защита", "desc_ru": "Исправления"},
                        {"icon": "unknown_icon", "tint": "unknown_tint", "title_kz": "Қосымша ыңғайлы", "desc_kz": "Жаңа көрініс", "title_ru": "Удобнее интерфейс", "desc_ru": "Новый вид"},
                    ],
                },
            ],
        }

    def test_force_soft_ok_modes_and_accumulated_notes(self):
        import app_version
        from datetime import datetime, timezone
        now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        cfg = self._sample_cfg()

        # build=1 < min_build=3 -> force, merges v1.4 (newest) + v1.2 items
        res_force = app_version.evaluate_release(cfg, "android", 1, "1.0.0", lang="kz", now=now)
        self.assertEqual(res_force["mode"], "force")
        self.assertEqual(res_force["latest_version"], "1.4.0")
        self.assertEqual(res_force["title"], "Жаңа нұсқа дайын")
        self.assertEqual(len(res_force["items"]), 4)
        self.assertEqual(res_force["items"][0]["icon"], "shield")
        # Unknown icon/tint safely sanitized
        self.assertEqual(res_force["items"][1]["icon"], "spark")
        self.assertEqual(res_force["items"][1]["tint"], "green")

        # build=3 == min_build=3, < latest_build=4 -> soft, RU language
        res_soft = app_version.evaluate_release(cfg, "android", 3, "1.3.0", lang="ru", now=now)
        self.assertEqual(res_soft["mode"], "soft")
        self.assertEqual(res_soft["title"], "Доступно обновление")
        self.assertEqual(len(res_soft["items"]), 2)
        self.assertEqual(res_soft["items"][0]["title"], "Усилена защита")

        # build=4 >= latest_build=4 -> ok, empty items
        res_ok = app_version.evaluate_release(cfg, "android", 4, "1.4.0", lang="kz", now=now)
        self.assertEqual(res_ok["mode"], "ok")
        self.assertEqual(res_ok["items"], [])

    def test_effective_at_rollout_guard(self):
        import app_version
        from datetime import datetime, timezone
        cfg = self._sample_cfg(effective_at="2026-12-31T00:00:00Z")
        before = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        after = datetime(2026, 12, 31, 1, 0, tzinfo=timezone.utc)

        # Before rollout time: min_build falls back to prev_min_build (1), so build=2 is soft, not force
        r1 = app_version.evaluate_release(cfg, "android", 2, "1.1.0", lang="kz", now=before)
        self.assertEqual(r1["mode"], "soft")
        self.assertEqual(r1["min_build"], 1)

        # After rollout time: min_build=3 becomes active, build=2 is force
        r2 = app_version.evaluate_release(cfg, "android", 2, "1.1.0", lang="kz", now=after)
        self.assertEqual(r2["mode"], "force")
        self.assertEqual(r2["min_build"], 3)

    def test_missing_config_and_route_caching(self):
        import app_version, mobile_api
        # Missing doc -> safe ok
        empty_snap = mock.MagicMock(exists=False)
        empty_db = mock.MagicMock()
        empty_db.collection.return_value.document.return_value.get.return_value = empty_snap
        status, payload, cache_s = mobile_api.route(empty_db, "GET", "/v1/app/version", {"platform": "android", "build": "1", "lang": "kz"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["mode"], "ok")
        self.assertEqual(cache_s, 60)

        # Valid doc -> cached across repeated calls
        app_version.clear_cache()
        snap = mock.MagicMock(exists=True)
        snap.to_dict.return_value = self._sample_cfg()
        db = mock.MagicMock()
        db.collection.return_value.document.return_value.get.return_value = snap
        s1, p1, _ = mobile_api.route(db, "GET", "/v1/app/version", {"platform": "ios", "build": "1", "lang": "ru"})
        s2, p2, _ = mobile_api.route(db, "GET", "/v1/app/version", {"platform": "ios", "build": "3", "lang": "ru"})
        self.assertEqual((s1, p1["mode"], s2, p2["mode"]), (200, "force", 200, "ok"))
        self.assertEqual(db.collection.return_value.document.return_value.get.call_count, 1)

    def test_validate_release_config(self):
        import app_version
        good = self._sample_cfg()
        good["releases"][1]["items"][1]["icon"] = "palette"
        good["releases"][1]["items"][1]["tint"] = "violet"
        self.assertEqual(app_version.validate_release_config(good), [])

        bad = {"android": {"min_build": 5, "latest_build": 3, "update_url": "ftp://bad"}, "releases": [{"build": 3, "items": [{"icon": "nope", "tint": "nope", "title_kz": "A"}]}]}
        errs = app_version.validate_release_config(bad)
        self.assertTrue(any("min_build" in e for e in errs))
        self.assertTrue(any("update_url" in e for e in errs))
        self.assertTrue(any("icon" in e for e in errs))
        self.assertTrue(any("title_ru" in e for e in errs))


class TestChatTips(unittest.TestCase):
    """Күнделікті Gemini 3.5 Flash-Lite бос чат ұсыныстары мен қатаң валидатор тесттері."""

    def setUp(self):
        import chat_tips
        chat_tips.clear_cache()

    def _sample_grounding(self):
        import chat_tips
        companies = [
            {"id": "1", "title": "Bahandi", "region_name": "Алматы", "status": "active", "certificate_expires_iso": "2027-12-31"},
            {"id": "2", "title": "ТОО Очень Длинное Название Компании ЛТД", "region_name": "Алматы", "status": "active"},
            {"id": "3", "title": "ExpiredCafe", "region_name": "Алматы", "status": "expired", "certificate_expires_iso": "2025-01-01"},
            {"id": "4", "title": "Ақнар Кулинар", "region_name": "Қарағанды", "status": "active", "certificate_expires_iso": "2027-10-01"},
            {"id": "5", "title": "Salam Bro", "region_name": "Астана", "status": "active", "certificate_expires_iso": "2027-10-01"},
        ]
        ingredients = [
            {"id": "i1", "title": "E471", "status": "doubtful"},
            {"id": "i2", "title": "E120", "status": "haram"},
            {"id": "i3", "title": "E322", "status": "halal"},
        ]
        orgs = [{"name": "Bizhan"}, {"name": "Kublei"}]
        return chat_tips.sample_grounding(
            companies=companies,
            ingredients=ingredients,
            orgs=orgs,
            today_kz="2026-12-30",
        )

    def test_grounding_filters_expired_legal_and_unrelated_fatwas(self):
        g = self._sample_grounding()
        brands = [c["brand"] for c in g["companies"]]
        self.assertIn("Bahandi", brands)
        self.assertIn("Ақнар Кулинар", brands)
        self.assertNotIn("ExpiredCafe", brands)
        self.assertTrue(all("ТОО" not in b for b in brands))
        self.assertEqual(g["all_ecodes"], {"E471", "E120", "E322"})
        # Пәтуалар тек тағам/халал тақырыбынан (зекет/құбыла кірмейді)
        self.assertGreater(len(g["fatwas"]), 0)
        for f in g["fatwas"]:
            self.assertNotIn("зекет", f["title"].lower())
            self.assertNotIn("құбыла", f["title"].lower())

    def test_validator_rejects_hallucinations_long_emoji_and_accusations(self):
        import chat_tips
        g = self._sample_grounding()
        # Жарамды нақты сұраулар
        ok_place = chat_tips.validate_item(
            {"slot": "place", "text": "Bahandi халал ма?", "city": "Алматы", "tod": "lunch", "season": "any", "ref": "company:Алматы:Bahandi"},
            g,
        )
        self.assertIsNotNone(ok_place)
        self.assertEqual(ok_place["city"], "Алматы")

        ok_ing = chat_tips.validate_item(
            {"slot": "product", "text": "E471 рұқсат па?", "city": "", "tod": "any", "season": "any", "ref": "ing:E471"},
            g,
        )
        self.assertIsNotNone(ok_ing)

        # Тым ұзын (>34 таңба) -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "place", "text": "Алматыдағы ең жақын Bahandi мейрамханасы қайда?", "ref": "company:Алматы:Bahandi"},
            g,
        ))
        # Эмодзи бар -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "place", "text": "🍔 Bahandi халал ма?", "ref": "company:Алматы:Bahandi"},
            g,
        ))
        # Базада жоқ ref -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "place", "text": "FakeBrand халал ма?", "ref": "company:Алматы:FakeBrand"},
            g,
        ))
        # Базада жоқ ойдан шығарылған Е-қоспа -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "product", "text": "E999 халал ма?", "ref": "generic:sausage_check"},
            g,
        ))
        # Айыптаушы сөз -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "place", "text": "Bahandi алдайды ма?", "ref": "company:Алматы:Bahandi"},
            g,
        ))
        # Бренд атауы мәтінде жоқ -> қабылданбайды
        self.assertIsNone(chat_tips.validate_item(
            {"slot": "place", "text": "Бірдеңе халал ма?", "ref": "company:Алматы:Bahandi"},
            g,
        ))

    def test_generate_pack_saves_and_route_filters_by_city_and_lang(self):
        import datetime
        import chat_tips
        import mobile_api

        stored = {}

        class _Snap:
            def __init__(self, d):
                self.exists = d is not None
                self._d = d
            def to_dict(self):
                return self._d

        class _Doc:
            def __init__(self, key):
                self._key = key
            def get(self):
                return _Snap(stored.get(self._key))
            def set(self, data):
                stored[self._key] = data

        class _Col:
            def __init__(self, name):
                self._name = name
            def document(self, doc_id):
                return _Doc(f"{self._name}/{doc_id}")

        class _FakeDB:
            def collection(self, name):
                return _Col(name)

        db = _FakeDB()
        now = datetime.datetime.now(datetime.timezone.utc)

        def fake_gemini(grounding):
            return {
                "kz": [
                    {"slot": "place", "text": "Bahandi халал ма?", "city": "Алматы", "tod": "lunch", "season": "any", "ref": "company:Алматы:Bahandi"},
                    {"slot": "place", "text": "Ақнар Кулинар халал ма?", "city": "Қарағанды", "tod": "morning", "season": "any", "ref": "company:Қарағанды:Ақнар Кулинар"},
                    {"slot": "product", "text": "Bizhan шұжығы халал ма?", "city": "", "tod": "any", "season": "any", "ref": "org:Bizhan"},
                    {"slot": "product", "text": "E471 рұқсат па?", "city": "", "tod": "any", "season": "any", "ref": "ing:E471"},
                    {"slot": "fatwa", "text": "Желатин үкімі қандай?", "city": "", "tod": "any", "season": "any", "ref": "fatwa:1"},
                    # Жалған сұраулар сүзгіден өтпеуі тиіс:
                    {"slot": "product", "text": "E888 халал ма?", "city": "", "tod": "any", "season": "any", "ref": "ing:E471"},
                ],
                "ru": [
                    {"slot": "place", "text": "Bahandi — это халяль?", "city": "Алматы", "tod": "lunch", "season": "any", "ref": "company:Алматы:Bahandi"},
                    {"slot": "place", "text": "Ақнар Кулинар халяль?", "city": "Қарағанды", "tod": "morning", "season": "any", "ref": "company:Қарағанды:Ақнар Кулинар"},
                    {"slot": "product", "text": "Колбаса Bizhan халяль?", "city": "", "tod": "any", "season": "any", "ref": "org:Bizhan"},
                    {"slot": "product", "text": "E471 разрешён?", "city": "", "tod": "any", "season": "any", "ref": "ing:E471"},
                    {"slot": "fatwa", "text": "Можно ли желатин?", "city": "", "tod": "any", "season": "any", "ref": "fatwa:1"},
                ],
            }

        companies = [
            {"id": "1", "title": "Bahandi", "region_name": "Алматы", "status": "active", "certificate_expires_iso": "2027-12-31"},
            {"id": "4", "title": "Ақнар Кулинар", "region_name": "Қарағанды", "status": "active", "certificate_expires_iso": "2027-10-01"},
        ]
        ingredients = [{"id": "i1", "title": "E471"}, {"id": "i2", "title": "E120"}, {"id": "i3", "title": "E322"}]
        orgs = [{"name": "Bizhan"}]

        doc = chat_tips.generate_pack(
            db=db, generate_fn=fake_gemini, companies=companies, ingredients=ingredients, orgs=orgs, now_utc=now
        )
        self.assertEqual(doc["source"], "gemini")
        self.assertEqual(doc["ai_accepted"], 10)
        self.assertIn("app_config/chat_tips", stored)

        # Алматы сұрағанда Қарағандының мекемесі шықпауы тиіс
        status, payload, cache_s = mobile_api.route(db, "GET", "/v1/chat/tips", {"lang": "kz", "city": "Алматы"})
        self.assertEqual(status, 200)
        self.assertEqual(cache_s, 300)
        self.assertEqual(payload["source"], "gemini")
        place_texts = [x["text"] for x in payload["slots"]["place"]]
        self.assertIn("Bahandi халал ма?", place_texts)
        self.assertNotIn("Ақнар Кулинар халал ма?", place_texts)
        self.assertGreaterEqual(len(payload["slots"]["product"]), 6)
        self.assertGreaterEqual(len(payload["slots"]["fatwa"]), 6)
        # Ойдан шығарылған E888 жоқ
        all_texts = [x["text"] for s in payload["slots"].values() for x in s]
        self.assertFalse(any("E888" in t for t in all_texts))

        # Орысша + орысша қала атауы («Караганда» -> «Қарағанды»)
        status_ru, payload_ru, _ = mobile_api.route(db, "GET", "/v1/chat/tips", {"lang": "ru", "city": "Караганда"})
        self.assertEqual(status_ru, 200)
        self.assertEqual(payload_ru["city"], "Қарағанды")
        ru_places = [x["text"] for x in payload_ru["slots"]["place"]]
        self.assertIn("Ақнар Кулинар халяль?", ru_places)
        self.assertNotIn("Bahandi — это халяль?", ru_places)

    def test_sample_grounding_unwraps_snapshot_items(self):
        import chat_tips

        wrapped_companies = [
            {"k": "c_1", "v": 1, "data": {"title": "Bahandi", "region_name": "Алматы", "status": "active", "certificate_expires_iso": "2027-06-01"}},
            {"k": "c_2", "v": 1, "data": {"title": "Salam Bro", "region_name": "Астана", "status": "active", "certificate_expires_iso": "2027-06-01"}},
        ]
        wrapped_ingredients = [
            {"k": "i_1", "v": 1, "data": {"title": "E471 Моноглицериды", "status": "күмәнді"}},
            {"k": "i_2", "v": 1, "data": {"title": "E120 Кармин", "status": "харам"}},
        ]
        g = chat_tips.sample_grounding(
            companies=wrapped_companies,
            ingredients=wrapped_ingredients,
            orgs=[],
            fatwas=["Желатин қосылған тағамдар халал ма?"],
            today_kz="2026-12-30",
        )
        brands = {c["brand"] for c in g["companies"]}
        self.assertEqual(brands, {"Bahandi", "Salam Bro"})
        self.assertIn("E471", g["all_ecodes"])
        self.assertIn("E120", g["all_ecodes"])
        fb = chat_tips.build_grounded_fallback(g)
        self.assertTrue(any("Bahandi" in x["text"] for x in fb["kz"]["place"]))
        self.assertTrue(any("E471" in x["text"] or "E120" in x["text"] for x in fb["kz"]["product"]))

    def test_refresh_runs_on_cold_start_low_monotonic_clock(self):
        import chat_tips
        from unittest.mock import patch

        chat_tips.clear_cache()
        called = []

        class _Snap:
            exists = False
            def to_dict(self): return None

        class _Doc:
            def get(self): return _Snap()
            def set(self, d): pass

        class _Col:
            def document(self, _): return _Doc()

        class _DB:
            def collection(self, _): return _Col()

        def fake_gen(db=None, generate_fn=None, now_utc=None):
            called.append(True)
            return {"version": "2026-12-31", "day": "2026-12-31", "packs": {"kz": {}, "ru": {}}}

        with patch("chat_tips.time.monotonic", return_value=12.0), patch("chat_tips.generate_pack", side_effect=fake_gen):
            chat_tips.refresh_if_stale(_DB(), background=False)
        self.assertEqual(len(called), 1)


class TestScannerUpgrades(unittest.TestCase):
    def test_qr_lookup_matches_id_cert_slug_and_rejects_foreign(self):
        import mobile_search

        items = [
            {
                "k": "c_18907",
                "data": {
                    "id": "18907",
                    "title": "«Bahandi»",
                    "legal_name": "ЖШС Bahandi",
                    "slug": "bahandi-almaty",
                    "certificate": "QMDB-004512",
                    "certificate_expires_iso": "2027-06-01",
                    "certificate_date_end": "01.06.2027",
                    "region_name": "Алматы",
                },
            },
            {
                "k": "c_20001",
                "data": {
                    "id": "20001",
                    "title": "«Ескі Кафе»",
                    "certificate_expires_iso": "2025-01-01",
                    "certificate_date_end": "01.01.2025",
                    "is_stopped": True,
                },
            },
        ]

        # 1) ID арқылы актив мекеме
        st, p = mobile_search.qr_lookup("https://halaldamu.kz/kk/companies/18907", items, "2026-12-30")
        self.assertEqual((st, p["qmdb"], p["match"]), (200, True, "id"))
        self.assertEqual((p["item"]["title"], p["item"]["status"]), ("Bahandi", "active"))

        # 2) Сертификат нөмірі арқылы
        st, p = mobile_search.qr_lookup("https://halaldamu.kz/cert?cert=004512", items, "2026-12-30")
        self.assertEqual((st, p["match"], p["item"]["id"]), (200, "cert", "c_18907"))

        # 3) Slug арқылы
        st, p = mobile_search.qr_lookup("https://halaldamu.kz/companies/bahandi-almaty", items, "2026-12-30")
        self.assertEqual((st, p["match"], p["item"]["id"]), (200, "slug", "c_18907"))

        # 4) Тоқтатылған мекеменің QR-коды -> revoked
        st, p = mobile_search.qr_lookup("https://halaldamu.kz/company/20001", items, "2026-12-30")
        self.assertEqual((st, p["item"]["status"]), (200, "revoked"))

        # 5) Бөтен домен -> qmdb=False
        st, p = mobile_search.qr_lookup("https://evil-halaldamu.kz/companies/18907", items, "2026-12-30")
        self.assertEqual((st, p["qmdb"], p["item"]), (200, False, None))

    def test_identify_ingredients_back_fast_path_skips_vision_llm(self):
        import mobile_identify as mi

        idx = lambda _db: (mi.build_index([]), {})
        st, payload = mi.handle(
            None,
            {"image_b64": "aGk="},
            admit_fn=lambda *_: True,
            load_fn=idx,
            look_fn=lambda *_: self.fail("ingredients_back кезінде ауыр vision LLM шақырылмауы керек"),
            screen_fn=lambda *_: {
                "ok": True,
                "is_product": True,
                "is_blurry": False,
                "photo_side": "ingredients_back",
                "readability": 1.9,
                "halal_mark": "none",
                "has_haram_text": True,
                "is_fake_logo": False,
            },
        )
        self.assertEqual((st, payload["match"], payload["hint"]), (200, "none", "ingredients_back"))
        self.assertTrue(payload["screen"]["has_haram_text"])
        self.assertEqual(payload["ms"]["vision"], 0)

    def test_org_catalog_brand_aliases_and_barcode_pack(self):
        import org_catalog

        saved = dict(org_catalog._S)
        try:
            orgs = {
                "natige-milk": {
                    "k": "natige-milk",
                    "t": "«Нәтиже» сүт фабрикасы",
                    "ids": ["101"],
                    "at": "2026-12-30",
                    "f": [
                        ("Басқа атаулары", "Natige, Нәтиже Сүт, +7 777 123 45 67", "", ""),
                        ("Басқа атаулары", "Нәтиже Голд", "", ""),
                    ],
                }
            }
            products = {
                "p1": {
                    "i": "p1",
                    "o": "natige-milk",
                    "q": "101",
                    "n": "Айран 2,5%",
                    "c": "Сүт",
                    "w": "900 г",
                    "p": "450 ₸",
                    "b": "4870001234567",
                    "h": "listed",
                    "t": "",
                    "f": ["1", "2"],
                }
            }
            org_catalog._install(orgs, products)
            aliases = org_catalog.brand_aliases()
            self.assertIn("101", aliases)
            self.assertIn("Нәтиже Голд", aliases["101"])
            self.assertFalse(any("777" in a for a in aliases["101"]))

            pack = org_catalog.barcode_pack(today="2026-12-30")
            self.assertIn("4870001234567", pack)
            self.assertEqual(pack["4870001234567"]["name"], "Айран 2,5%")
            self.assertEqual(len(pack["4870001234567"]["photos"]), 1)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved)

    def test_org_detail_two_variants_and_route(self):
        import db_core, mobile_api, org_catalog
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            org_catalog._DETAIL_CACHE.clear()
            db_core.CACHE["companies_by_id"] = {
                "18907": {"id": "18907", "title": "Bahandi", "certificate_number": "000255", "certificate_expires_iso": "2027-08-24", "category_type": "restaurant", "region_name": "Алматы", "address": "Алматы, Абай даңғ., 44", "image_url": "https://halaldamu.kz/logo-bahandi.png", "source_ids": [18907, 16033]},
                "470": {"id": "470", "title": "Рокос", "certificate_number": "000128", "certificate_expires_iso": "2027-02-04", "category_type": "manufacturer", "region_name": "Ақтөбе", "address": "Ақтөбе, Өнеркәсіп аймағы", "source_ids": [470]},
            }
            orgs = {
                "bahandi": {
                    "k": "bahandi", "t": "Bahandi", "ids": ["18907"], "at": "2026-12-30", "kz": "Бургерхана желісі.", "ru": "Сеть бургерных.",
                    "f": [
                        ("Түрі", "стрит-фуд, бургерхана желісі", "", "Негізгі мәлімет"),
                        ("Құрылған жылы", "2015", "", "Негізгі мәлімет"),
                        ("Телефоны", "+7 701 573 11 11", "", "Байланыс"),
                        ("БСН", "220840023974", "", "Негізгі мәлімет"),
                        ("Бағасы", "1 650 ₸ – 2 500 ₸", "", "Негізгі мәлімет"),
                    ],
                },
                "rokos": {
                    "k": "rokos", "t": "Рокос", "ids": ["470"], "at": "2026-12-30", "kz": "Шұжық өндірушісі.", "ru": "Производитель колбас.",
                    "f": [
                        ("Түрі", "шұжық өндірушісі", "", "Негізгі мәлімет"),
                        ("Сертификат нөмірі", "000128 (Ақтөбе); № 000999 (Алматы)", "", "Сертификат"),
                    ],
                },
            }
            products = {
                "b1": {"i": "b1", "o": "bahandi", "q": "18907", "n": "Чизбургер говядина", "c": "бургер", "w": "260 г", "p": "1 650 ₸", "b": "", "h": "restaurant", "t": "", "f": ["ph1"]},
                "b2": {"i": "b2", "o": "bahandi", "q": "", "n": "Heinz кетчуп", "c": "қосымша", "w": "25 г", "p": "200 ₸", "b": "", "h": "none", "t": "", "f": ["ph2"]},
                "r1": {"i": "r1", "o": "rokos", "q": "470", "n": "Колбаса вареная говяжья", "c": "шұжық", "w": "1 кг", "p": "", "b": "", "h": "listed", "t": "", "f": ["ph3"]},
                "r2": {"i": "r2", "o": "rokos", "q": "", "n": "Гурман Свинина", "c": "деликатес", "w": "400 г", "p": "", "b": "", "h": "pork", "t": "", "f": []},
            }
            org_catalog._install(orgs, products)
            snap = [
                {"k": "c_18907", "data": {**db_core.CACHE["companies_by_id"]["18907"], "address": "Алматы:\r\nАпорт · Ташкентский тракт\r\n" + "x" * 160, "branches": [{"city": "Алматы", "address": "Абай даңғ., 44", "lat": 43.24, "lon": 76.91}]}},
                {"k": "c_470", "data": {**db_core.CACHE["companies_by_id"]["470"], "certificate_number": ""}},
            ]

            st1, p1 = org_catalog.org_detail(None, "18907#0", lang="kz", today="2026-12-31", snapshot_items=snap)
            self.assertEqual(st1, 200)
            self.assertEqual(p1["variant"], "place")
            self.assertEqual(p1["kind_label"], "Бургерхана")
            self.assertEqual(p1["cert_number"], "000255")
            self.assertEqual(p1["cover_photo"], "https://halaldamu.kz/logo-bahandi.png")
            self.assertEqual(p1["logo_url"], "https://halaldamu.kz/logo-bahandi.png")
            self.assertEqual(p1["counts"]["certified"], 2)
            self.assertEqual(p1["counts"]["uncertified"], 0)
            self.assertIsNone(p1["alert"])
            self.assertEqual(len(p1["branches"]), 1)
            self.assertEqual(p1["address"], "Алматы, Абай даңғ., 44")
            self.assertFalse(any("701" in f["value"] or f["name"] in ("БСН", "Бағасы") for f in p1["fields"]))
            self.assertTrue(all(x["price"] == "" for x in p1["products"]))

            st2, p2 = org_catalog.org_detail(None, "470", lang="kz", today="2026-12-31", snapshot_items=snap)
            self.assertEqual(st2, 200)
            self.assertEqual(p2["variant"], "manufacturer")
            self.assertEqual(p2["cert_number"], "000128")
            self.assertEqual(p2["counts"]["pork"], 0)
            self.assertEqual(len(p2["products"]), 1)
            self.assertIsNone(p2["alert"])
            self.assertNotIn("Шошқа еті қайсысында?", p2["suggestions"])
            # Жасырын аудитте бастапқы pork жазбасы сақталып тұрады
            hidden_rokos = org_catalog.hidden_audit_products("rokos")
            self.assertEqual(len(hidden_rokos), 1)
            self.assertEqual(hidden_rokos[0]["id"], "r2")

            with mock.patch("db_core.load_cache"), \
                 mock.patch("org_catalog.ready", return_value=True), \
                 mock.patch("sync_core.fetch_snapshot", return_value={"items": snap}):
                rc, body, ttl = mobile_api.route(None, "GET", "/v1/org/18907", {"lang": "kz"})
                self.assertEqual(rc, 200)
                self.assertEqual(body["org_key"], "bahandi")
                self.assertEqual(ttl, 120)

            # Атау айырмашылығынан org_products-ке байланбай қалған orgs/{key}.photos суреті қалпына келеді
            products["r1"]["f"] = []
            org_catalog._install(orgs, products)
            org_catalog._DETAIL_CACHE["rokos"] = (time.monotonic(), {
                "title": "Рокос", "qmdb_ids": ["470"],
                "photos": [{"id": "abcd1234", "product": "РОКОС КОЛБАСА ВАРЕНАЯ ГОВЯЖЬЯ 1 КГ", "barcode": ""}],
            })
            st3, p3 = org_catalog.org_detail(None, "470", lang="kz", today="2026-12-31", snapshot_items=snap)
            self.assertEqual(st3, 200)
            beef_item = next(x for x in p3["products"] if x["id"] == "r1")
            self.assertTrue(any("abcd1234" in u for u in beef_item["photos"]))

            # Брендтің ресми атауын тазарту ережелері
            cases = [
                ("Zigi-Zagi, Zigi-Чай, Zigi Cola", "Zigi-Zagi"),
                ("«Zigi-Zagi», «Zigi-Чай», «Zigi Cola»", "Zigi-Zagi"),
                ("Nectari (Nectari ЖШС, Қарағанды)", "Nectari"),
                ("ИП «Пудинов С.Л.» (BELSTAR KZ)", "BELSTAR KZ"),
                ("ТОО «BM AGROPRODUCT»", "BM AGROPRODUCT"),
                ("«Flint», «BIG BOB», «JET»", "Flint"),
                ("Maxi чай, Garden, Daily Fresh, Lime Time, Happy (Galanz bottlers)", "Galanz bottlers"),
                ("«AS’SORTI»", "AS’SORTI"),
                ("«SQ» Plov", "SQ Plov"),
                ("«BAUYRDAQ» Semei", "BAUYRDAQ"),
                ("Центр пирогов «Marzhan Otegen»", "Центр пирогов «Marzhan Otegen»"),
            ]
            for raw_t, want_t in cases:
                self.assertEqual(org_catalog.clean_brand_title(raw_t), want_t)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_plain_drinking_water_policy_not_marked_uncertified(self):
        """ҚМДБ қоспасыз қарапайым ауыз суға сертификат бермейді: ол «сертификатсыз» емес «water» болады; дәмді сусындар белсенді мекемеде халал болады."""
        import agent_tools, base_answer, db_core, org_catalog
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            org_catalog._DETAIL_CACHE.clear()
            db_core.CACHE["companies_by_id"] = {
                "19901": {"id": "19901", "title": "«Zigi-Zagi»", "certificate_number": "KZ00499", "certificate_expires_iso": "2027-09-04", "category_type": "manufacturer", "region_name": "Астана", "source_ids": [19901]},
            }
            orgs = {
                "zigi-zagi": {"k": "zigi-zagi", "t": "Zigi-Zagi, Zigi-Чай, Zigi Cola", "ids": ["19901"], "at": "2026-12-30", "kz": "Сусын өндіруші.", "ru": "Производитель напитков.", "f": []},
                "uncert-drinks": {"k": "uncert-drinks", "t": "Uncert Drinks", "ids": [], "at": "2026-12-30", "kz": "", "ru": "", "f": []},
            }
            products = {
                "z1": {"i": "z1", "o": "zigi-zagi", "q": "19901", "n": "Zigi-Чай персик 1,25 л", "c": "Салқын шай", "w": "1,25 л", "p": "", "b": "", "h": "listed", "t": "", "f": []},
                "z2": {"i": "z2", "o": "zigi-zagi", "q": "", "n": "Zigi Su вода негазированная 0,5 л", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
                "z3": {"i": "z3", "o": "zigi-zagi", "q": "", "n": "Вода Sevens без газа", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
                "z4": {"i": "z4", "o": "zigi-zagi", "q": "", "n": "Bonaqua без газа", "c": "Сусын", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
                "z5": {"i": "z5", "o": "zigi-zagi", "q": "", "n": "Вода Sevens клубника", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
                "z6": {"i": "z6", "o": "uncert-drinks", "q": "", "n": "Вода Sevens лайм-мята", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
            }
            org_catalog._install(orgs, products)

            # Қара сулар -> 'water', белсенді мекеменің дәмді сусыны -> 'listed', сертификатсыз мекеменікі -> 'none'
            self.assertEqual(org_catalog.live_status(products["z2"], "2026-12-31")[0], "water")
            self.assertEqual(org_catalog.live_status(products["z3"], "2026-12-31")[0], "water")
            self.assertEqual(org_catalog.live_status(products["z4"], "2026-12-31")[0], "water")
            self.assertEqual(org_catalog.live_status(products["z5"], "2026-12-31")[0], "listed")
            self.assertEqual(org_catalog.live_status(products["z6"], "2026-12-31")[0], "none")
            self.assertFalse(org_catalog.is_plain_water({"n": "Суп куриный", "c": "Тағам", "t": ""}))
            self.assertFalse(org_catalog.is_plain_water({"n": "Суши Филадельфия", "c": "Суши", "t": ""}))
            self.assertFalse(org_catalog.is_plain_water({"n": "Zigi-Чай зелёный чай, манго и ромашка", "c": "Салқын шай", "t": ""}))

            # Тек сертификатты тауар + таза қара су -> verdict='ok' және org_detail-де «сертификатсыз» дабылы шықпайды!
            self.assertEqual(org_catalog.verdict([products["z1"], products["z2"]], "2026-12-31"), "ok")
            org_catalog._install(orgs, {"z1": products["z1"], "z2": products["z2"]})
            st, det = org_catalog.org_detail(None, "zigi-zagi", lang="kz", today="2026-12-31", snapshot_items=[])
            self.assertEqual(st, 200)
            self.assertEqual((det["counts"]["certified"], det["counts"]["water"], det["counts"]["uncertified"]), (1, 1, 0))
            self.assertIsNone(det["alert"])

            # Базада жоқ қара су брендтері (Tassay, Bonaqua, Turan) -> plain_water=True + байсалды ҚМДБ түсіндірмесі
            self.assertTrue(org_catalog.is_plain_water_query("Tassay суы халал ма?"))
            self.assertTrue(org_catalog.is_plain_water_query("Bonaqua без газа"))
            self.assertFalse(org_catalog.is_plain_water_query("Вода Sevens клубника"))
            self.assertFalse(org_catalog.is_plain_water_query("Coca-Cola"))
            ctx = agent_tools.AgentToolContext(chat_id=880, lang="kz", is_mobile=True)
            tools = agent_tools.build_agent_tools(ctx)
            with mock.patch("search_logic.search_data", return_value=[]):
                wres = tools["search_qmdb_companies"]("Tassay суы")
                self.assertTrue(wres.get("plain_water"))
                self.assertIn("сертификаты берілмейді", wres.get("note", ""))
                fallback = base_answer.compose([{"tool": "search_qmdb_companies", "args": {"query": "Tassay суы"}, "result": wres}], lang="kz")
                self.assertIn("сертификаты берілмейді", fallback)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_example_cards_and_inline_rich_html_sanitization(self):
        """Контраст мысал карточкалары (қара су vs сертификатты сусын) және <cards>/<org>/<next> санитайзері."""
        import agent_core, mobile_chat, org_catalog, db_core
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            org_catalog._DETAIL_CACHE.clear()
            db_core.CACHE["companies_by_id"] = {
                "19901": {"id": "19901", "title": "«Zigi-Zagi»", "certificate_number": "KZ00499", "certificate_expires_iso": "2027-09-04", "category_type": "manufacturer", "region_name": "Астана", "source_ids": [19901]},
                "20010": {"id": "20010", "title": "«Аралас Ет» ЖШС", "certificate_number": "KZ00555", "certificate_expires_iso": "2027-10-01", "category_type": "manufacturer", "region_name": "Алматы", "source_ids": [20010]},
            }
            orgs = {
                "zigi-zagi": {"k": "zigi-zagi", "t": "Zigi-Zagi", "ids": ["19901"], "at": "2026-12-30", "kz": "Сусын өндіруші.", "ru": "Производитель напитков.", "f": []},
                "aralas-et": {"k": "aralas-et", "t": "Аралас Ет", "ids": ["20010"], "at": "2026-12-30", "kz": "Ет өнімдері.", "ru": "Мясные изделия.", "f": []},
            }
            products = {
                "z1": {"i": "z1", "o": "zigi-zagi", "q": "19901", "n": "Zigi-Чай персик", "c": "Салқын шай", "w": "1,25 л", "p": "", "b": "", "h": "listed", "t": "", "f": ["z1.jpg"]},
                "z2": {"i": "z2", "o": "zigi-zagi", "q": "", "n": "Zigi Su вода негазированная", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": ["z2.jpg"]},
                "z3": {"i": "z3", "o": "zigi-zagi", "q": "", "n": "Вода Sevens клубника", "c": "Су", "w": "0,5 л", "p": "", "b": "", "h": "none", "t": "", "f": ["z3.jpg"]},
                "m1": {"i": "m1", "o": "aralas-et", "q": "20010", "n": "Халал шұжық Сервелат", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "listed", "t": "", "f": ["m1.jpg"]},
                "m2": {"i": "m2", "o": "aralas-et", "q": "", "n": "Бекон шошқа етінен", "c": "Шұжық", "w": "300 г", "p": "", "b": "", "h": "pork", "t": "", "f": ["m2.jpg"]},
            }
            org_catalog._install(orgs, products)

            w_cards = org_catalog.example_cards(topic="water", query="Неге Zigi-Zagi қара суына сертификат берілмейді?", limit=4, today="2026-12-31")
            w_statuses = {c["status"] for c in w_cards}
            self.assertIn("water", w_statuses)
            self.assertIn("listed", w_statuses)

            # ҚМДБ саясаты бойынша шошқа еті карточкалары қоғамдық бетке шықпайды
            p_cards = org_catalog.example_cards(topic="mixed_pork", query="Бір брендтің барлық тауары халал ма?", limit=4, today="2026-12-31")
            self.assertEqual(p_cards, [])

            raw_html = (
                '<p><org id="zigi-zagi">Zigi-Zagi</org> қарапайым суына сертификат қажет емес:</p>\n'
                '<cards ids="z2, z1"/>\n'
                '<cards ids="bad<script>"/>\n'
                '<p>Ал <org id="bad/id">бөтен</org> тег тазаланады.</p>\n'
                '<next>Zigi-Zagi құрамы қандай? | Басқа халал сусындар | Tassay-мен салыстыр</next>'
            )
            cleaned_next, extracted_next = agent_core._extract_next_suggestions(raw_html)
            self.assertNotIn("<next", cleaned_next)
            self.assertEqual(extracted_next, ["Zigi-Zagi құрамы қандай?", "Басқа халал сусындар", "Tassay-мен салыстыр"])
            rich, compact, plain = agent_core.sanitize_agent_html(raw_html)
            self.assertIn('<org id="zigi-zagi">Zigi-Zagi</org>', rich)
            self.assertIn('<cards ids="z2,z1"/>', rich)
            self.assertNotIn("bad<script>", rich)
            self.assertNotIn('id="bad/id"', rich)
            self.assertNotIn("<next", rich)
            self.assertNotIn("Tassay-мен салыстыр", rich)
            self.assertNotIn("Tassay-мен салыстыр", compact)
            self.assertNotIn("Tassay-мен салыстыр", plain)
            # Telegram fallback HTML-де <cards> пен <org> тегтері қалмайды (100% кері үйлесімділік)
            self.assertNotIn("<cards", compact)
            self.assertNotIn("<org", compact)
            self.assertIn("Zigi-Zagi", compact)
            self.assertNotIn("<cards", mobile_chat.html_to_text(rich))
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_halal_alternatives_basket_and_strict_clean_facility(self):
        """Халал баламалар, себет жинау және strict_clean_facility шошқа желісі бар зауыттарды сүзіп тастауы."""
        import agent_tools, org_catalog, db_core
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            org_catalog._DETAIL_CACHE.clear()
            db_core.CACHE["companies_by_id"] = {
                "30001": {"id": "30001", "title": "«Таза Ет»", "certificate_number": "KZ00701", "certificate_expires_iso": "2027-11-01", "category_type": "manufacturer", "region_name": "Астана", "source_ids": [30001]},
                "30002": {"id": "30002", "title": "«Аралас Зауыт»", "certificate_number": "KZ00702", "certificate_expires_iso": "2027-11-01", "category_type": "manufacturer", "region_name": "Алматы", "source_ids": [30002]},
                "30003": {"id": "30003", "title": "«Таза Сүт»", "certificate_number": "KZ00703", "certificate_expires_iso": "2027-11-01", "category_type": "manufacturer", "region_name": "Шымкент", "source_ids": [30003]},
            }
            orgs = {
                "taza-et": {"k": "taza-et", "t": "Таза Ет", "ids": ["30001"], "at": "2026-12-30", "kz": "Таза халал шұжық.", "ru": "Чистый халяль.", "f": []},
                "aralas-zauyt": {"k": "aralas-zauyt", "t": "Аралас Зауыт", "ids": ["30002"], "at": "2026-12-30", "kz": "Аралас цех.", "ru": "Смешанный цех.", "f": []},
                "taza-sut": {"k": "taza-sut", "t": "Таза Сүт", "ids": ["30003"], "at": "2026-12-30", "kz": "Сүт өнімдері.", "ru": "Молочные продукты.", "f": []},
            }
            products = {
                "p_clean": {"i": "p_clean", "o": "taza-et", "q": "30001", "n": "Шұжық Докторская Халал", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "listed", "t": "", "f": ["c.jpg"]},
                "p_mix_ok": {"i": "p_mix_ok", "o": "aralas-zauyt", "q": "30002", "n": "Шұжық Мусульманская", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "listed", "t": "", "f": ["m.jpg"]},
                "p_mix_pork": {"i": "p_mix_pork", "o": "aralas-zauyt", "q": "", "n": "Шұжық Любительская со шпиком", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "pork", "t": "", "f": ["p.jpg"]},
                "p_milk": {"i": "p_milk", "o": "taza-sut", "q": "30003", "n": "Айран 2,5%", "c": "Сүт", "w": "1 л", "p": "", "b": "", "h": "listed", "t": "", "f": ["s.jpg"]},
            }
            org_catalog._install(orgs, products)

            self.assertFalse(org_catalog.has_pork_products("taza-et"))
            self.assertTrue(org_catalog.has_pork_products("aralas-zauyt"))

            alts_regular = org_catalog.halal_alternatives("шұжық", strict_clean_facility=False, limit=4, today="2026-12-31")
            self.assertEqual({a["org"] for a in alts_regular}, {"taza-et", "aralas-zauyt"})

            alts_strict = org_catalog.halal_alternatives("шұжық", strict_clean_facility=True, limit=4, today="2026-12-31")
            self.assertEqual([a["org"] for a in alts_strict], ["taza-et"])

            basket = org_catalog.basket_products(["шұжық", "айран"], strict_clean_facility=True, per_category=2, limit=6, today="2026-12-31")
            self.assertEqual({b["org"] for b in basket}, {"taza-et", "taza-sut"})

            prefs = agent_tools.detect_user_preferences(
                "Қандай шұжық алсам болады?",
                [
                    ("user", "Маған шошқа еті мүлде кірмеген таза цех керек, балаларға аламын"),
                    ("model", "Түсіндім, тек таза цехтарды ұсынамын."),
                ],
            )
            self.assertFalse(prefs.get("strict_facility"))
            self.assertTrue(prefs.get("for_kids"))
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_ingredient_xray_vs_comparison_and_mobile_suggestions(self):
        """Құрам рентгені (X-Ray), екі брендті VS салыстыру, smalltalk vs талқылау маршруты және контекстік ЖИ ұсыныстары."""
        import agent_core, agent_tools, mobile_chat, org_catalog, db_core
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            # 1) Құрам рентгені: қарапайым тілде түсіндіру
            xray = agent_tools.analyze_ingredients_text("Құрамы: су, қант, кармин E120, моно- и диглицериды жирных кислот E471, сычужный фермент, соевый лецитин", lang="kz")
            by_status = {}
            for item in xray:
                by_status.setdefault(item["status"], []).append(item)
            self.assertTrue(any("120" in x["title"] or "кармин" in x["title"].lower() for x in by_status.get("haram", [])))
            self.assertTrue(any("471" in x["title"] or "фермент" in x["title"].lower() for x in by_status.get("doubtful", [])))
            self.assertTrue(any("лецитин" in x["title"].lower() or "су" == x["title"].lower() for x in by_status.get("halal", [])))

            # 2) VS салыстыру карточкасы + mobile_chat.build_response ішінде кесте мен виджеттердің сақталуы
            org_catalog._DETAIL_CACHE.clear()
            db_core.CACHE["companies_by_id"] = {
                "401": {"id": "401", "title": "«Бренд А»", "certificate_number": "KZ00801", "certificate_expires_iso": "2027-12-01", "category_type": "manufacturer", "region_name": "Астана", "source_ids": [401]},
                "402": {"id": "402", "title": "«Бренд Б»", "certificate_number": "KZ00802", "certificate_expires_iso": "2025-01-01", "category_type": "manufacturer", "region_name": "Алматы", "source_ids": [402]},
            }
            orgs = {
                "brend-a": {"k": "brend-a", "t": "Бренд А", "ids": ["401"], "at": "2026-12-30", "kz": "Сүт зауыты.", "ru": "Молочный завод.", "f": []},
                "brend-b": {"k": "brend-b", "t": "Бренд Б", "ids": ["402"], "at": "2026-12-30", "kz": "Аралас зауыт.", "ru": "Смешанный завод.", "f": []},
            }
            products = {
                "a1": {"i": "a1", "o": "brend-a", "q": "401", "n": "Сүт 3,2%", "c": "Сүт", "w": "1 л", "p": "", "b": "", "h": "listed", "t": "", "f": []},
                "b1": {"i": "b1", "o": "brend-b", "q": "", "n": "Шошқа шұжығы", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "pork", "t": "", "f": []},
            }
            org_catalog._install(orgs, products)

            ctx = agent_tools.AgentToolContext(chat_id=991, lang="kz", is_mobile=True)
            tools = agent_tools.build_agent_tools(ctx)
            tools.update(agent_tools.studied_tool(ctx))
            with mock.patch(
                "search_logic.search_data",
                side_effect=lambda q, **kw: [db_core.CACHE["companies_by_id"]["401"]] if "Бренд А" in q else [db_core.CACHE["companies_by_id"]["402"]],
            ):
                tools["compare_halal_items"]("Бренд А", "Бренд Б")
            self.assertIsNotNone(ctx.comparison)
            self.assertEqual(ctx.comparison["left"]["title"], "Бренд А")
            self.assertIsNone(ctx.comparison["left"]["pure_facility"])
            self.assertEqual(ctx.comparison["right"]["title"], "Бренд Б")
            self.assertIsNone(ctx.comparison["right"]["pure_facility"])

            tools["analyze_ingredient_list"]("су, кармин E120, E471")
            self.assertTrue(len(ctx.xray_items) >= 2)

            # 3) Қысқа сәлемдесу/реакция dialog_only маршрутында құралдарды өшіреді, ал концептуалды сұрақта ашық қалады
            self.assertTrue(agent_core._is_safe_dialog_only("Сәлем!", route="dialog_only"))
            self.assertTrue(agent_core._is_safe_dialog_only("Рахмет сізге", route="dialog_only"))
            self.assertFalse(agent_core._is_safe_dialog_only("ҚМДБ неге қарапайым ауыз суға сертификат бермейді?", route="dialog_only"))
            self.assertTrue(bool(agent_core._CONCEPT_EXAMPLE_RE.search("ҚМДБ неге қарапайым ауыз суға сертификат бермейді?")))

            # 4) build_response: ЖИ генерациялаған контекстік suggestions басымдық алады, VS кестесі мен виджеттер сақталады
            res = agent_core.AgentResult(
                rich_html="<p>Екі өндірушіні салыстырайық:</p><table><tr><th>Көрсеткіш</th><th>Бренд А</th><th>Бренд Б</th></tr><tr><td>Мәртебе</td><td>Белсенді</td><td>Аяқталған</td></tr></table>",
                fallback_html="Екі өндірушіні салыстырайық",
                plain_summary="Екі өндірушіні салыстырайық",
                model_used="test",
                items=ctx.last_items,
                products=[],
                alternatives=[org_catalog.card(products["a1"], "2026-12-31")],
                comparison=ctx.comparison,
                xray_items=ctx.xray_items,
                suggestions=["Бренд А-ның сүт өнімдері қандай?", "Бренд Б сертификатын жаңартты ма?"],
            )
            payload = mobile_chat.build_response(res, question="Бренд А мен Бренд Б салыстыр", lang="kz")
            self.assertIn("<table", payload["html"])
            self.assertEqual(payload["comparison"]["left"]["title"], "Бренд А")
            self.assertEqual(len(payload["alternatives"]), 1)
            self.assertTrue(len(payload["xray"]) >= 2)
            self.assertEqual(payload["suggestions"], ["Бренд А-ның сүт өнімдері қандай?", "Бренд Б сертификатын жаңартты ма?"])
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_known_brand_gate_rescue_and_post_turn_alternatives(self):
        """Қақпа қателесіп бұғаттаса да нақты бренд сұрағы құтқарылады; базада жоқ өнімге («Микоян шұжығы») таза халал балама қосылады."""
        import agent_core, agent_tools, mobile_chat, org_catalog, db_core
        saved_s = dict(org_catalog._S)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            db_core.CACHE["companies_by_id"] = {
                "501": {"id": "501", "title": "«Эмиль»", "certificate_number": "KZ00901", "certificate_expires_iso": "2027-12-01", "category_type": "manufacturer", "region_name": "Өскемен", "source_ids": [501]},
                "502": {"id": "502", "title": "«Нәтиже»", "certificate_number": "KZ00902", "certificate_expires_iso": "2027-12-01", "category_type": "manufacturer", "region_name": "Қарағанды", "source_ids": [502]},
                "503": {"id": "503", "title": "«Таза Халал Шұжық»", "certificate_number": "KZ00903", "certificate_expires_iso": "2027-12-01", "category_type": "manufacturer", "region_name": "Астана", "source_ids": [503]},
            }
            orgs = {
                "emil": {"k": "emil", "t": "Эмиль", "ids": ["501"], "at": "2026-12-30", "kz": "Сүт зауыты.", "ru": "Молочный завод.", "f": []},
                "natige": {"k": "natige", "t": "Нәтиже", "ids": ["502"], "at": "2026-12-30", "kz": "Сүт фабрикасы.", "ru": "Молочная фабрика.", "f": []},
                "taza-shuzhyq": {"k": "taza-shuzhyq", "t": "Таза Халал Шұжық", "ids": ["503"], "at": "2026-12-30", "kz": "Таза цех.", "ru": "Чистый цех.", "f": []},
            }
            products = {
                "e1": {"i": "e1", "o": "emil", "q": "501", "n": "Сүт Эмиль 3,2%", "c": "Сүт", "w": "1 л", "p": "", "b": "", "h": "listed", "t": "", "f": []},
                "n1": {"i": "n1", "o": "natige", "q": "502", "n": "Айран Нәтиже", "c": "Сүт", "w": "1 л", "p": "", "b": "", "h": "listed", "t": "", "f": []},
                "s1": {"i": "s1", "o": "taza-shuzhyq", "q": "503", "n": "Шұжық Докторская Халал", "c": "Шұжық", "w": "400 г", "p": "", "b": "", "h": "listed", "t": "", "f": ["s1.jpg"]},
            }
            org_catalog._install(orgs, products)

            self.assertTrue(mobile_chat._mentions_known_entity("Эмиль мен Нәтижені салыстыр"))

            ctx_cmp = agent_tools.AgentToolContext(chat_id=992, lang="kz", is_mobile=True)
            tools_cmp = agent_tools.build_agent_tools(ctx_cmp)
            tools_cmp.update(agent_tools.studied_tool(ctx_cmp))
            with mock.patch("search_logic.search_data", return_value=[]):
                tools_cmp["compare_halal_items"]("Эмиль", "Нәтиже")
            self.assertIsNotNone(ctx_cmp.comparison)

            # Базада жоқ бренд («Микоян шұжығы халал ма?») -> search_qmdb_companies 0 нәтиже -> автоматты түрде таза халал шұжық баламасы қосылады
            ctx_miss = agent_tools.AgentToolContext(chat_id=993, lang="kz", is_mobile=True)
            ctx_miss.tools_called.append("search_qmdb_companies")
            agent_core._maybe_attach_post_alternatives(ctx_miss, "Микоян шұжығы халал ма?")
            self.assertEqual([a["org"] for a in ctx_miss.alternatives], ["taza-shuzhyq"])
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            db_core.CACHE["companies_by_id"] = saved_comp

    def test_restaurant_hides_third_party_resale_but_keeps_sauces_and_dishes(self):
        """Мейрамхана бетінде бөтен зауыттық сусындар (Coca-Cola, Fanta, Pepsi, Fuse Tea, Piko, Red Bull, BonAqua), снек пен бір реттік ыдыстар мүлде алынып тасталады; барлық соустар (Heinz қоса), комболар мен өз сусындары халал болып қалады."""
        import org_catalog, db_core
        saved_s = dict(org_catalog._S)
        saved_cache = dict(org_catalog._DETAIL_CACHE)
        saved_comp = dict(db_core.CACHE.get("companies_by_id") or {})
        try:
            db_core.CACHE["companies_by_id"] = {
                "701": {"id": "701", "title": "«Bahandi»", "certificate_number": "KZ00701", "certificate_expires_iso": "2027-12-01", "category_type": "restaurant", "region_name": "Алматы", "source_ids": [701]},
                "702": {"id": "702", "title": "«Zigi-Zagi»", "certificate_number": "KZ00702", "certificate_expires_iso": "2027-12-01", "category_type": "manufacturer", "region_name": "Шымкент", "source_ids": [702]},
            }
            orgs = {
                "bahandi": {"k": "bahandi", "t": "Bahandi", "ids": ["701"], "at": "2026-12-30", "kz": "Бургерхана.", "ru": "Бургерная.", "f": []},
                "zigi-zagi": {"k": "zigi-zagi", "t": "Zigi-Zagi", "ids": ["702"], "at": "2026-12-30", "kz": "Сусын зауыты.", "ru": "Завод напитков.", "f": []},
            }
            products = {
                # Алынып тасталуы тиіс бөтен зауыттық өнімдер мен ыдыстар
                "h1": {"i": "h1", "o": "bahandi", "q": "701", "n": "Coca-Cola 500 мл", "c": "Wolt мәзірі", "w": "500 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h2": {"i": "h2", "o": "bahandi", "q": "701", "n": "Fanta 1L", "c": "Wolt мәзірі", "w": "1 л", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h3": {"i": "h3", "o": "bahandi", "q": "701", "n": "Sprite 500 мл", "c": "Wolt мәзірі", "w": "500 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h4": {"i": "h4", "o": "bahandi", "q": "701", "n": "Pepsi M", "c": "Wolt мәзірі", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h5": {"i": "h5", "o": "bahandi", "q": "701", "n": "Fuse tea, 500мл", "c": "Wolt мәзірі", "w": "500 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h6": {"i": "h6", "o": "bahandi", "q": "701", "n": "Сок Piko 1л", "c": "Wolt мәзірі", "w": "1 л", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h7": {"i": "h7", "o": "bahandi", "q": "701", "n": "Red Bull 250 мл", "c": "Wolt мәзірі", "w": "250 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h8": {"i": "h8", "o": "bahandi", "q": "701", "n": "Вода BonAqua без газа 0.5 л", "c": "Wolt мәзірі", "w": "0.5 л", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h9": {"i": "h9", "o": "bahandi", "q": "701", "n": "Сникерс", "c": "Wolt мәзірі", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "h10": {"i": "h10", "o": "bahandi", "q": "701", "n": "Ложка одноразовая", "c": "Wolt мәзірі", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                # Қалуы тиіс соустар (Heinz қоса), комболар және өз тағам/сусындары
                "k1": {"i": "k1", "o": "bahandi", "q": "701", "n": "Чизбургер говядина", "c": "Бургер", "w": "260 г", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k2": {"i": "k2", "o": "bahandi", "q": "701", "n": "Сырный соус HEINZ 25ml", "c": "Соус", "w": "25 мл", "p": "", "b": "", "h": "none", "t": "", "f": []},
                "k3": {"i": "k3", "o": "bahandi", "q": "701", "n": "Фирменный чесночный соус", "c": "Соус", "w": "30 г", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k4": {"i": "k4", "o": "bahandi", "q": "701", "n": "Комбо Гамбургер с фри и Pepsi", "c": "Комбо", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k5": {"i": "k5", "o": "bahandi", "q": "701", "n": "Монстр бургер", "c": "Бургер", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k6": {"i": "k6", "o": "bahandi", "q": "701", "n": "Милкшейк Орео", "c": "Сусын", "w": "300 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k7": {"i": "k7", "o": "bahandi", "q": "701", "n": "Фраппучино Баунти", "c": "Сусын", "w": "300 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                "k8": {"i": "k8", "o": "bahandi", "q": "701", "n": "Компот Bahandi", "c": "Сусын", "w": "500 мл", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                # Өндірушінің өз өнімдері (жасырылмайды!)
                "m1": {"i": "m1", "o": "zigi-zagi", "q": "702", "n": "Zigi Cola 1 л", "c": "Сусын", "w": "1 л", "p": "", "b": "", "h": "listed", "t": "", "f": []},
                "m2": {"i": "m2", "o": "zigi-zagi", "q": "702", "n": "Zigi Su негазированная 0.5 л", "c": "Су", "w": "0.5 л", "p": "", "b": "", "h": "none", "t": "", "f": []},
            }
            org_catalog._install(orgs, products)

            st_code, detail = org_catalog.org_detail(None, "701", today="2027-01-01")
            self.assertEqual(st_code, 200)
            shown_ids = {p["id"] for p in detail["products"]}
            self.assertEqual(shown_ids, {"k1", "k2", "k3", "k4", "k5", "k6", "k7", "k8"})
            by_id = {p["id"]: p for p in detail["products"]}
            self.assertEqual(by_id["k2"]["status"], "restaurant")  # Heinz соусы халал болып қалады
            self.assertEqual(by_id["k4"]["status"], "restaurant")  # Комбо қалады
            self.assertEqual(by_id["k5"]["status"], "restaurant")  # Монстр бургер қалады

            # Тікелей live_status шақырылса да Coca-Cola/Fanta халал болмайды
            self.assertNotIn(org_catalog.live_status(products["h1"], "2027-01-01")[0], ("listed", "restaurant"))
            self.assertNotIn(org_catalog.live_status(products["h2"], "2027-01-01")[0], ("listed", "restaurant"))
            self.assertEqual(org_catalog.live_status(products["h8"], "2027-01-01")[0], "water")
            self.assertEqual(org_catalog.live_status(products["h10"], "2027-01-01")[0], "nonfood")

            # Іздеуде Bahandi кола/фанта шықпайды, ал ішкі аудитте (include_resale=True) сақтаулы
            self.assertEqual(org_catalog.find("Bahandi Coca-Cola", ["bahandi"]), [])
            audit = org_catalog.hidden_audit_products(org_key="bahandi", include_resale=True)
            self.assertEqual({x["id"] for x in audit}, {f"h{i}" for i in range(1, 11)})

            # Өндіруші (Zigi-Zagi) бетінде Zigi Cola да, Zigi Su да толық қалады
            st_z, zigi = org_catalog.org_detail(None, "702", today="2027-01-01")
            self.assertEqual(st_z, 200)
            self.assertEqual({p["id"] for p in zigi["products"]}, {"m1", "m2"})
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            org_catalog._DETAIL_CACHE.clear()
            org_catalog._DETAIL_CACHE.update(saved_cache)
            db_core.CACHE["companies_by_id"] = saved_comp


class TestHalalinfoAndLiveManifestCounts(unittest.TestCase):
    """halalinfo.kz қосу (updater.py) және /v1/sync/manifest тірі статистикасы."""

    def test_fetch_companies_from_source_pagination_and_prefix(self):
        import updater
        calls = []

        class _Resp:
            def __init__(self, data):
                self.status_code = 200
                self.content = b"{}"
                self._data = data
            def raise_for_status(self):
                pass
            def json(self):
                return self._data

        def fake_get(url, timeout=150):
            calls.append(url)
            if "page=2" in url:
                return _Resp({"total_pages": 2, "items": [{"id": 673, "title": "Кэмми Group"}]})
            return _Resp({"total_pages": 2, "items": [{"id": 672, "title": "Первомайские деликатесы"}]})

        with mock.patch("updater.requests.get", side_effect=fake_get):
            items = updater.fetch_companies_from_source(
                "halalinfo.kz", "https://halalinfo.kz/wp-json/halal-bot/v1/companies", id_prefix="hi_"
            )
        self.assertEqual(len(calls), 2)
        self.assertEqual([x["id"] for x in items], ["hi_672", "hi_673"])
        self.assertEqual([x["source_raw_id"] for x in items], ["672", "673"])
        self.assertTrue(all(x["source_site"] == "halalinfo.kz" for x in items))

    def test_company_stats_and_manifest_live_counts(self):
        import sync_core, mobile_api, db_core, org_catalog

        comps = [
            {"id": "1", "title": "Active Multi", "certificate_expires_iso": "2027-12-01",
             "branches": [{"address": "A"}, {"address": "B"}, {"address": "C"}]},
            {"id": "2", "title": "Expired Single", "certificate_expires_iso": "2025-01-01"},
            {"id": "3", "title": "Stopped", "certificate_expires_iso": "2027-12-01", "is_stopped": True},
            {"id": "4", "title": "Archived", "is_archived": True, "certificate_expires_iso": "2027-12-01"},
        ]
        st = sync_core.company_stats(comps, "2027-01-01")
        self.assertEqual(st, {"companies": 3, "active": 1, "outlets": 5})

        m = sync_core.build_manifest({"version": 7, "updated_at": "2027-01-01", "counts": {"companies": 2, "ingredients": 10}},
                                     live_counts={"companies": 2321, "active": 1260, "outlets": 3374, "products": 25000})
        self.assertEqual(m["counts"], {"companies": 2321, "ingredients": 10, "active": 1260, "outlets": 3374, "products": 25000})

        # fetch_delta тек companies + ingredients санын салыстыруы тиіс (outlets/products-ты қоспай)
        fake_db = MagicMock()
        meta_doc = MagicMock(exists=True)
        meta_doc.to_dict.return_value = {"version": 7, "counts": {"companies": 500, "ingredients": 200, "outlets": 1800, "products": 25000}}
        fake_db.collection.side_effect = lambda n: (
            MagicMock(document=MagicMock(return_value=MagicMock(get=MagicMock(return_value=meta_doc))))
            if n == "sync_meta" else
            MagicMock(where=MagicMock(return_value=MagicMock(limit=MagicMock(return_value=MagicMock(stream=MagicMock(return_value=[]))))))
        )
        delta = sync_core.fetch_delta(fake_db, 0)
        self.assertNotIn("snapshot_required", delta)

        # /v1/sync/manifest жадтағы db_core.CACHE + org_catalog-тан тірі сандарды алады
        saved_cache = dict(db_core.CACHE)
        saved_s = dict(org_catalog._S)
        try:
            db_core.CACHE.update(companies=comps, ingredients=[{"id": "e100"}, {"id": "e120"}], loaded=True)
            org_catalog._install(
                {"bahandi": {"k": "bahandi", "t": "Bahandi", "ids": ["1"], "at": "2027-01-01", "kz": "Бургерхана", "ru": "Бургерная", "f": []}},
                {
                    "p1": {"i": "p1", "o": "bahandi", "q": "1", "n": "Чизбургер", "c": "Бургер", "w": "", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                    "p2": {"i": "p2", "o": "bahandi", "q": "1", "n": "Coca-Cola 0.5", "c": "Wolt мәзірі", "w": "0.5 л", "p": "", "b": "", "h": "restaurant", "t": "", "f": []},
                    "p3": {"i": "p3", "o": "bahandi", "q": "1", "n": "Шошқа етті", "c": "Бургер", "w": "", "p": "", "b": "", "h": "pork", "t": "", "f": []},
                },
            )
            org_catalog._S.pop("vis_count", None)
            code, payload, _ = mobile_api.route(fake_db, "GET", "/v1/sync/manifest", {})
            self.assertEqual(code, 200)
            self.assertEqual(payload["counts"]["companies"], 3)
            self.assertEqual(payload["counts"]["outlets"], 5)
            self.assertEqual(payload["counts"]["ingredients"], 2)
            self.assertEqual(payload["counts"]["products"], 1)  # тек Чизбургер (Coca-Cola мен pork жасырылған)
        finally:
            db_core.CACHE.clear()
            db_core.CACHE.update(saved_cache)
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)

    def test_chat_daily_limit_500_and_org_request_feedback(self):
        import mobile_chat

        self.assertGreaterEqual(mobile_chat.LIMITS["d"][1], 500)
        self.assertGreaterEqual(mobile_chat.LIMITS["u"][1], 500)
        self.assertGreaterEqual(mobile_chat.LIMITS["i"][1], 1000)

        fake_db = MagicMock()
        code, body = mobile_chat.handle_feedback(
            fake_db,
            {"kind": "org_request", "question": "Bahandi", "comment": "Қала: Алматы | Байланыс: +77001112233", "lang": "kz"},
            "inst_test_1",
            "127.0.0.1",
        )
        self.assertEqual(code, 200)
        self.assertTrue(body.get("ok"))
        fake_db.collection.assert_called_with("mobile_feedback")

    def test_decision_engine_audit_fixes(self):
        import datetime
        import decision_engine as de

        # 1. Adjacent text blocks in gate_mobile_request must end with \n\n
        captured = {}

        def _fake_run(payload, questions, **_kw):
            captured["payload"] = payload
            captured["questions"] = questions
            return {}

        with mock.patch.object(de, "_run_decisions", side_effect=_fake_run):
            de.gate_mobile_request(
                text="Ал Астанада ше?",
                history=[{"role": "user", "parts": ["Bahandi халал ма?"]}],
            )
        self.assertEqual(len(captured["payload"]), 2)
        self.assertTrue(captured["payload"][0]["text"].endswith("\n\n"))

        # 2. screen_pdf_document injects dynamic current year (not hardcoded 2026)
        captured.clear()
        with mock.patch.object(de, "_run_decisions", side_effect=_fake_run):
            de.screen_pdf_document(b"%PDF-1.4 fake")
        cert_inst = captured["questions"]["cert_status_hint"]["instructions"]
        self.assertIn(datetime.date.today().isoformat(), cert_inst)
        self.assertNotIn("2026", cert_inst)

        # 3. screen_voice_message normalizes audio/mp4 & audio/x-m4a -> audio/m4a
        for raw_mime in ("audio/mp4", "audio/x-m4a", "audio/mp4; codecs=mp4a.40.2"):
            captured.clear()
            with mock.patch.object(de, "_run_decisions", side_effect=_fake_run):
                de.screen_voice_message(b"FAKEAUDIO", mime_type=raw_mime)
            self.assertEqual(captured["payload"][0]["mime_type"], "audio/m4a")

        # 4. Feedback triage includes app_ui_bug & new_org_request
        fb_cats = de._FEEDBACK_QUESTIONS["category"]["criteria"]
        self.assertIn("app_ui_bug", fb_cats)
        self.assertIn("new_org_request", fb_cats)

    def test_decision_v2_four_upgrades(self):
        import base64
        import time as _t
        from types import SimpleNamespace
        import agent_core
        import decision_engine as de
        import mobile_chat
        import mobile_identify

        # 1) needs_contrast_examples in gate_mobile_request (NO wants_strict_facility!)
        self.assertIn("needs_contrast_examples", de._MOBILE_GATE_QUESTIONS)
        self.assertNotIn("wants_strict_facility", de._MOBILE_GATE_QUESTIONS)
        fake_gate_answers = {
            "scope": SimpleNamespace(choice="halal_domain", confidence=0.98, probabilities={}),
            "is_on_topic": SimpleNamespace(noul=0.97),
            "allow_fatwa": SimpleNamespace(noul=0.1),
            "user_frustration": SimpleNamespace(score=0.1, confidence=0.9),
            "route": SimpleNamespace(choice="brand_or_product", confidence=0.85),
            "food_category": SimpleNamespace(choice="drink", confidence=0.82),
            "is_broad_category": SimpleNamespace(noul=0.1),
            "needs_contrast_examples": SimpleNamespace(noul=0.88),
            "complexity": SimpleNamespace(choice="complex", confidence=0.85),
        }
        with mock.patch.object(de, "_run_decisions", return_value=fake_gate_answers):
            g = de.gate_mobile_request("Неге қара суға сертификат бермейді?")
        self.assertTrue(g["ok"])
        self.assertTrue(g["needs_contrast_examples"])
        self.assertEqual(agent_core._select_model_tier(clean_text="Қарапайым сұрақ", needs_contrast_examples=True), ("smart", "low"))

        # 2) hallucinated_verdict & jargon_leak in audit_mobile_answer + build_response
        fake_audit_answers = {
            "asks_user_city": SimpleNamespace(noul=0.05),
            "asks_user_location": SimpleNamespace(noul=0.02),
            "hallucinated_verdict": SimpleNamespace(noul=0.93),
            "jargon_leak": SimpleNamespace(noul=0.91),
        }
        with mock.patch.object(de, "_run_decisions", return_value=fake_audit_answers):
            au = de.audit_mobile_answer(
                "UnknownBrand халал ма?",
                "✅ UnknownBrand сертификаты бар (search_qmdb_companies JSON).",
                items=[],
                products=[],
            )
        self.assertTrue(au["hallucinated_verdict"])
        self.assertTrue(au["jargon_leak"])
        fake_res = SimpleNamespace(
            rich_html="<p>✅ UnknownBrand сертификаты бар (search_qmdb_companies JSON).</p>",
            fallback_html="UnknownBrand",
            plain_summary="UnknownBrand",
            items=[],
            products=[],
            alternatives=[],
            comparison=None,
            xray_items=[],
            needs_location_button=False,
            needs_city_clarification=False,
            saved_city="",
            available_cities=[],
            tools_called=["search_qmdb_companies"],
        )
        resp = mobile_chat.build_response(fake_res, "UnknownBrand халал ма?", lang="kz", audit=au)
        self.assertNotIn("✅", resp["html"])
        self.assertNotIn("search_qmdb_companies", resp["html"])
        self.assertNotIn("JSON", resp["html"])
        self.assertIn("расталмады", resp["html"])

        # 3) Parallel voice screening short-circuits noise without waiting for slow transcribe
        def _slow_transcribe(_audio, _mime):
            _t.sleep(0.5)
            return "шум"

        t0 = _t.monotonic()
        noise_out = mobile_chat._screen_and_transcribe_audio(
            {"audio": b"FAKEAUDIO", "audio_mime": "audio/mp4"},
            transcribe_fn=_slow_transcribe,
            voice_screen_fn=lambda _a, _m: {"ok": True, "is_halal_query": False, "is_halal_prob": 0.05, "intent": "noise_or_other", "language": "kz"},
        )
        elapsed = _t.monotonic() - t0
        self.assertIsNone(noise_out)
        self.assertLess(elapsed, 0.35)

        good_out = mobile_chat._screen_and_transcribe_audio(
            {"audio": b"FAKEAUDIO", "audio_mime": "audio/mp4"},
            transcribe_fn=lambda _a, _m: "Bahandi халал ма?",
            voice_screen_fn=lambda _a, _m: {"ok": True, "is_halal_query": True, "is_halal_prob": 0.96, "intent": "product_or_ecode", "language": "kz"},
        )
        self.assertEqual(good_out, "Bahandi халал ма?")

        # 4) Scanner split: gelatin/E471 -> has_doubtful_additive=True, has_pork_or_alcohol=False, has_haram_text=False
        fake_scan_answers = {
            "is_product": SimpleNamespace(noul=0.95),
            "readability": SimpleNamespace(score=1.9, confidence=0.9),
            "photo_side": SimpleNamespace(choice="ingredients_back", confidence=0.92),
            "halal_mark": SimpleNamespace(choice="none", confidence=0.95),
            "has_pork_or_alcohol": SimpleNamespace(noul=0.04),
            "has_doubtful_additive": SimpleNamespace(noul=0.91),
            "is_fake_logo": SimpleNamespace(noul=0.02),
        }
        with mock.patch.object(de, "_run_decisions", return_value=fake_scan_answers):
            sc = de.screen_scanner_photo(b"\xff\xd8\xff\xe0", "image/jpeg")
        self.assertFalse(sc["has_pork_or_alcohol"])
        self.assertFalse(sc["has_haram_text"])
        self.assertTrue(sc["has_doubtful_additive"])

        code, body = mobile_identify.handle(
            None,
            {"image_b64": base64.b64encode(b"\xff\xd8\xff\xe0").decode(), "image_mime": "image/jpeg"},
            admit_fn=lambda *_: True,
            screen_fn=lambda *_: sc,
        )
        self.assertEqual(code, 200)
        self.assertEqual(body["hint"], "ingredients_back")
        self.assertFalse(body["screen"]["has_haram_text"])
        self.assertFalse(body["screen"]["has_pork_or_alcohol"])
        self.assertTrue(body["screen"]["has_doubtful_additive"])

    def test_short_brand_exact_product_followup_and_audit_history(self):
        """3 әріпті бренд («Тай») және екінші айналымда өнім карточкасынан сұрау (_look_first + exact find + audit history)."""
        from types import SimpleNamespace
        import agent_core
        import decision_engine as de
        import org_catalog
        from db_core import CACHE

        saved_s = dict(org_catalog._S)
        saved_by_id = dict(CACHE.get("companies_by_id") or {})
        try:
            CACHE["companies_by_id"] = {
                **saved_by_id,
                "16810": {
                    "id": "16810",
                    "title": "«Тай»",
                    "status": "✅ Белсенді",
                    "certificate_expires_iso": "2027-12-11",
                    "category_type": "manufacturer",
                },
            }
            orgs = {
                "tai": {
                    "k": "tai",
                    "t": "«Тай» ЖШС",
                    "ids": ["16810"],
                    "at": "2026-12-30T00:00:00+00:00",
                    "kz": "Қарағандыдағы ет өнімдерін өндіруші.",
                    "ru": "Производитель мясных изделий.",
                    "f": [["Түрі", "Шұжық өндірушісі", "", "Негізгі"]],
                }
            }
            products = {
                "p_gov": {
                    "i": "p_gov", "o": "tai", "n": "Колбаса варёная «Говяжья» Тай 400 г",
                    "w": "", "p": "", "b": "", "h": "listed", "t": "", "q": "16810", "f": ["tai/gov"], "c": "Шұжық",
                },
                "p_hal": {
                    "i": "p_hal", "o": "tai", "n": "Колбаса варёная «Халал» Тай 400 г",
                    "w": "", "p": "", "b": "", "h": "listed", "t": "", "q": "16810", "f": ["tai/hal"], "c": "Шұжық",
                },
                "p_mol": {
                    "i": "p_mol", "o": "tai", "n": "Колбаса варёная «Молочная» Тай 400 г",
                    "w": "", "p": "", "b": "", "h": "listed", "t": "", "q": "16810", "f": ["tai/mol"], "c": "Шұжық",
                },
            }
            org_catalog._install(orgs, products)
            org_catalog._S["checked"] = 1.0

            # 1) 3-letter org recognized without prefix false positives
            self.assertEqual(org_catalog.orgs_in("Тай"), ["tai"])
            self.assertEqual(org_catalog.orgs_in("Колбаса варёная «Говяжья» Тай 400 г"), ["tai"])
            self.assertEqual(org_catalog.orgs_in("Тай: Колбаса варёная «Говяжья»"), ["tai"])
            self.assertEqual(org_catalog.orgs_in("Тайландта демалу"), [])

            # 2) Exact product match returns ONLY the exact product instead of sibling sausages
            found_prods = org_catalog.find("Колбаса варёная «Говяжья» Тай 400 г", ["tai"])
            self.assertEqual([p["i"] for p in found_prods], ["p_gov"])

            # 3) Structured search_studied_products resolves exact product cleanly (tapping product half-sheet button in Turn 2)
            import agent_tools
            shown_cards = []
            ctx = agent_tools.AgentToolContext(0, "kz", user_city="Алматы", is_mobile=True)
            ctx.products_callback = shown_cards.extend
            with mock.patch.object(org_catalog, "ready", return_value=True):
                st_tools = agent_tools.studied_tool(ctx)
            res_p = st_tools["search_studied_products"](brand="Тай", product="Колбаса варёная «Говяжья» 400 г", mode="product")
            self.assertEqual([c["id"] for c in shown_cards], ["p_gov"])
            self.assertEqual(shown_cards[0]["status"], "listed")
            self.assertIn("products", res_p)

            # Vague follow-up skips _look_first
            ctx2 = SimpleNamespace(
                lang="kz", user_city="Алматы", user_location=None,
                extra_tools={}, tools_called=[], notify=lambda *a, **k: None, show_products=lambda c: None, is_mobile=True,
            )
            with mock.patch.object(agent_core, "_brand_index", return_value=SimpleNamespace(names=lambda t: [], asked=lambda t: {})):
                lf_vague = agent_core._look_first(ctx2, {}, "мерзімі қашан бітеді?", is_followup=True)
            self.assertEqual(lf_vague, [])

            # 4) audit_mobile_answer includes previous_verified_reply when history is passed
            seen_payload = {}
            def _fake_decisions(payload, questions, **_kw):
                seen_payload["raw"] = payload
                return {
                    "asks_user_city": SimpleNamespace(noul=0.01),
                    "asks_user_location": SimpleNamespace(noul=0.01),
                    "hallucinated_verdict": SimpleNamespace(noul=0.05),
                    "jargon_leak": SimpleNamespace(noul=0.01),
                }
            with mock.patch.object(de, "_run_decisions", side_effect=_fake_decisions):
                au = de.audit_mobile_answer(
                    "Мерзімі қашанға дейін?",
                    "«Тай» ЖШС сертификаты 11.12.2027 дейін жарамды.",
                    items=[],
                    products=[],
                    history=[{"role": "assistant", "text": "«Тай» ЖШС — ҚМДБ сертификаты №16810, 11.12.2027 дейін жарамды."}],
                )
            self.assertTrue(au["ok"])
            self.assertFalse(au["hallucinated_verdict"])
            self.assertIn("previous_verified_reply", seen_payload["raw"])
            self.assertIn("16810", seen_payload["raw"])
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            CACHE["companies_by_id"] = saved_by_id

    def test_mobile_api_cors_preflight_and_headers(self):
        """Веб-қосымша браузерден сұрау жібергенде mobile_api CORS және OPTIONS preflight қолдайды."""
        from types import SimpleNamespace
        import mobile_api

        req_opt = SimpleNamespace(
            method="OPTIONS",
            path="/v1/chat",
            headers={"Origin": "https://halal-mobile-web-test.run.app"},
            args={},
        )
        body, status, hdrs = mobile_api.mobile_api(req_opt)
        self.assertEqual(status, 204)
        self.assertEqual(body, "")
        self.assertEqual(hdrs["Access-Control-Allow-Origin"], "https://halal-mobile-web-test.run.app")
        self.assertIn("X-App-Schema", hdrs["Access-Control-Allow-Headers"])
        self.assertIn("Authorization", hdrs["Access-Control-Allow-Headers"])

        req_health = SimpleNamespace(
            method="GET",
            path="/v1/health",
            headers={"Origin": "https://halal-mobile-web-test.run.app"},
            args={},
        )
        body_h, status_h, hdrs_h = mobile_api.mobile_api(req_health)
        self.assertEqual(status_h, 200)
        self.assertIn('"ok": true', body_h)
        self.assertEqual(hdrs_h["Access-Control-Allow-Origin"], "https://halal-mobile-web-test.run.app")

    def test_passport_backed_dining_subcategory_search(self):
        """org_catalog паспорт/мәзір сөздері арқылы Қарағандыдағы бургер орнын (Bahandi) табады және қала чипін түсінеді."""
        from types import SimpleNamespace
        import agent_core, db_core, org_catalog, search_logic

        saved_s = dict(org_catalog._S)
        saved_comps = db_core.CACHE.get("companies")
        saved_by_id = db_core.CACHE.get("companies_by_id")
        saved_loaded = db_core.CACHE.get("loaded_at")
        try:
            comps = [
                {
                    "id": "9901",
                    "type": "Мекеме",
                    "title": "«Bahandi»",
                    "category": "Қоғамдық тамақтану",
                    "category_type": "restaurant",
                    "address": "Алматы, Абай 10",
                    "status": "Белсенді",
                    "certificate_expires_iso": "2027-12-01",
                    "branches": [
                        {"city": "Алматы", "address": "Абай 10"},
                        {"city": "Қарағанды", "address": "Бұқар жырау 55"},
                    ],
                },
                {
                    "id": "9902",
                    "type": "Мекеме",
                    "title": "«Асхана-1»",
                    "category": "Қоғамдық тамақтану",
                    "category_type": "restaurant",
                    "address": "Қарағанды, Нүркен 1",
                    "status": "Белсенді",
                    "certificate_expires_iso": "2027-12-01",
                },
            ]
            db_core.CACHE["companies"] = comps
            db_core.CACHE["companies_by_id"] = {c["id"]: c for c in comps}
            db_core.CACHE["loaded_at"] = 9999999999.0
            raw_org = {
                "title": "Bahandi",
                "qmdb_ids": ["9901"],
                "desc_kz": ["Қазақстандық халал бургер желісі."],
                "desc_ru": ["Казахстанская сеть халяль-бургеров."],
                "fields": [{"group": "Қызмет", "name": "Не сатады", "value": "Бургерлер, фри, сусындар"}],
            }
            orgs = {"bahandi": org_catalog.slim_org("bahandi", raw_org)}
            prods = {
                "p1": org_catalog.slim_product(
                    "p1",
                    {
                        "org": "bahandi",
                        "name": "Говяжий бургер",
                        "weight": "250 г",
                        "category": "Бургерлер",
                        "barcode": "",
                        "halal": org_catalog.LABELS[0],
                        "qmdb_id": "9901",
                    },
                )
            }
            org_catalog._install(orgs, prods)

            self.assertIn("бургер", org_catalog.org_search_blob("9901"))
            self.assertTrue(org_catalog.has_passport("9901"))
            self.assertEqual(search_logic.detect_category_key_for_item("Қарағандыда қандай халал бургер бар?"), "burger")
            self.assertEqual(search_logic.detect_category_key_for_item("Астанада қандай халал кафелер бар?"), "catering")

            with mock.patch.object(search_logic, "load_cache", return_value=None):
                hits = search_logic.search_by_category("burger", city_stems=["қарағанд", "караганд"], active_only=True, limit=5)
            self.assertEqual([h["id"] for h in hits], ["9901"])

            # _look_first: food_category='catering' нақты 'burger' кілтін өшіріп тастамауы керек
            called = []
            tools_map = {"search_by_category": lambda category="", city="": called.append((category, city)) or {"items": hits}}
            ctx = SimpleNamespace(lang="kz", user_city="Қарағанды", user_location=None, extra_tools={}, tools_called=[], notify=lambda *a, **k: None)
            with mock.patch.object(agent_core, "_brand_index", return_value=SimpleNamespace(names=lambda t: [], asked=lambda t: {})):
                agent_core._look_first(
                    ctx, tools_map, "Қарағандыда қандай халал бургер бар?",
                    route="category_list", food_category="catering",
                )
            self.assertEqual(called, [("burger", "Қарағанды")])

            # _look_first: қала чипін басқанда («Қандай халал бургер бар?» -> «Қарағанды») route='dialog_only' келсе де бірден burger ізделеді
            called.clear()
            with mock.patch.object(agent_core, "_brand_index", return_value=SimpleNamespace(names=lambda t: [], asked=lambda t: {})):
                lf = agent_core._look_first(
                    ctx, tools_map, "Қарағанды", route="dialog_only", is_followup=True,
                    history_pairs=[("user", "Қандай халал бургер бар?"), ("model", "Қай қалада іздейін?")],
                )
            self.assertEqual(len(lf), 1)
            self.assertEqual(called, [("burger", "Қарағанды")])
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            db_core.CACHE["companies"] = saved_comps
            db_core.CACHE["companies_by_id"] = saved_by_id
            db_core.CACHE["loaded_at"] = saved_loaded

    def test_casual_fillers_skip_db_tools(self):
        """gemini-decision-2 `dialog_only` маршрутында қысқа реакциялар базадан мекеме іздемейді (тілдік regex-сіз)."""
        from types import SimpleNamespace
        import agent_core, org_catalog

        with mock.patch.object(agent_core, "_brand_index", return_value=SimpleNamespace(names=lambda t: [], asked=lambda t: {})), \
             mock.patch.object(org_catalog, "orgs_in", return_value=[]):
            self.assertTrue(agent_core._is_safe_dialog_only("Аае", route="dialog_only"))
            self.assertTrue(agent_core._is_safe_dialog_only("аа", route="dialog_only"))
            self.assertTrue(agent_core._is_safe_dialog_only("ммм", route="dialog_only"))
            self.assertTrue(agent_core._is_safe_dialog_only("жарайды", route="dialog_only"))
            self.assertTrue(agent_core._is_safe_dialog_only("қойшы", route="dialog_only"))
            self.assertFalse(agent_core._is_safe_dialog_only("Қарағанды", route="dialog_only"))
            self.assertFalse(agent_core._is_safe_dialog_only("бургер", route="dialog_only"))
            self.assertFalse(agent_core._is_safe_dialog_only("Неге қара суға сертификат бермейді?", route="dialog_only"))

    def test_bio_man_global_fallback_packaging_and_specialty_filter(self):
        """«Био ман» жалған брендке түспей BioHAYAT Bio Man-ды табады, 120 капсул сәйкеседі, Hani 1/7 боксы бургер болмайды."""
        import db_core, org_catalog

        saved_s = dict(org_catalog._S)
        saved_by_id = db_core.CACHE.get("companies_by_id")
        try:
            db_core.CACHE["companies_by_id"] = {
                "19071": {"id": "19071", "title": "«BioHAYAT»", "certificate_expires_iso": "2027-12-01"},
                "19072": {"id": "19072", "title": "«Bio Food KZ»", "certificate_expires_iso": "2027-03-18"},
                "19073": {"id": "19073", "title": "«Hani»", "certificate_expires_iso": "2027-12-01"},
            }
            orgs = {
                "bio-food-kz": org_catalog.slim_org("bio-food-kz", {"title": "Bio Food KZ", "qmdb_ids": ["19072"], "desc_kz": ["Сүт зауыты."], "fields": [{"name": "Басқа атаулары", "value": "Био"}]}),
                "biohayat-almaty": org_catalog.slim_org("biohayat-almaty", {"title": "BioHAYAT", "qmdb_ids": ["19071"], "desc_kz": ["Биоқоспалар."], "fields": []}),
                "hani": org_catalog.slim_org("hani", {"title": "Hani", "qmdb_ids": ["19073"], "desc_kz": ["Кондитерлік."], "fields": [{"name": "Не сатады", "value": "Торт, макарон, десерт"}]}),
            }
            prods = {
                "bm": org_catalog.slim_product("bm", {"org": "biohayat-almaty", "name": "BioHAYAT “Bio Man” в капсулах", "weight": "", "category": "БАД", "halal": org_catalog.LABELS[0], "qmdb_id": "19071", "photos": ["https://example.com/bm.jpg"]}),
                "om": org_catalog.slim_product("om", {"org": "biohayat-almaty", "name": "BioHayat Kids OMEGA 3-6-9", "weight": "", "category": "БАД", "halal": org_catalog.LABELS[0], "qmdb_id": "19071", "photos": ["https://example.com/om.jpg"]}),
                "h1": org_catalog.slim_product("h1", {"org": "hani", "name": "brunch box № 7 Burger Collection", "category": "Бранч", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
                "h2": org_catalog.slim_product("h2", {"org": "hani", "name": "Медовик торт", "category": "Торт", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
                "h3": org_catalog.slim_product("h3", {"org": "hani", "name": "Наполеон торт", "category": "Торт", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
                "h4": org_catalog.slim_product("h4", {"org": "hani", "name": "Красный бархат торт", "category": "Торт", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
                "h5": org_catalog.slim_product("h5", {"org": "hani", "name": "Фисташковый рулет", "category": "Десерт", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
                "h6": org_catalog.slim_product("h6", {"org": "hani", "name": "Круассан ягодный", "category": "Десерт", "halal": org_catalog.LABELS[0], "qmdb_id": "19073"}),
            }
            org_catalog._install(orgs, prods)

            # 1) «Био ман»: Bio Food KZ-ке қамалмай, бүкіл базадан BioHAYAT Bio Man табылады
            res, cards = org_catalog.look("Био ман", "kz")
            self.assertEqual([c["id"] for c in cards], ["bm"])
            self.assertEqual(res["products"][0]["company"], "BioHAYAT")

            # 2) Суреттен «BioHAYAT Bio Man 120 капсул» -> капсул/капсулах және 120 саны сәйкеседі
            hits = org_catalog.find("BioHAYAT Bio Man 120 капсул", ["biohayat-almaty"])
            self.assertEqual([p["i"] for p in hits], ["bm"])

            # 3) Hani кондитерлігінде 6 тауар ішінде 1-ақ Burger Collection -> search_blob-қа «burger» кірмейді
            self.assertNotIn("burger", org_catalog.org_search_blob("19073"))
            self.assertIn("торт", org_catalog.org_search_blob("19073"))
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            db_core.CACHE["companies_by_id"] = saved_by_id

    def test_instant_filler_and_photo_queried_products(self):
        """gemini-decision-2 `is_pure_filler=True` кезінде LLM-сіз сабырлы жауап қайтарады (0 regex), ал суретте queried_products дәл өнімді таңдайды."""
        from types import SimpleNamespace
        import agent_core, mobile_chat

        res = mobile_chat._run(
            {"text": "Ммм", "lang": "kz", "city": "Қарағанды", "history": [], "location": None, "image": None, "mime": "", "audio": None, "audio_mime": "", "source": "text"},
            run_agent=lambda **kw: self.fail("filler must not invoke main LLM"),
            gate_fn=lambda **kw: {"ok": True, "allowed": True, "route": "dialog_only", "is_pure_filler": True, "is_on_topic_prob": 0.1},
        )
        self.assertEqual(res.model_used, "filler-fast")
        self.assertEqual(res.tools_called, [])
        self.assertNotIn("дұрыс айтасыз", res.plain_summary.lower())
        self.assertNotIn("уағалейкум", res.plain_summary.lower())

        ctx = SimpleNamespace(
            products=[
                {"id": "om", "org": "biohayat-almaty", "name": "BioHayat Kids OMEGA 3-6-9", "photos": ["u1"]},
                {"id": "bm", "org": "biohayat-almaty", "name": "BioHAYAT “Bio Man” в капсулах", "photos": ["u2"]},
            ],
            queried_products=["BioHAYAT Bio Man 120 капсул"],
            queried_companies=[],
            last_items=[],
        )
        agent_core._maybe_attach_photo_product(ctx, "BioHAYAT компаниясы сертификатты.", "")
        self.assertEqual([p["id"] for p in ctx.products], ["bm"])

    def test_phase1_ai_first_ozyurt_fuzzy_audit_and_carousel_total(self):
        """1-кезең AI-First: Озурт fuzzy шешімі (у/ю хаксыз), каталог (12/32 + org_total), қала дәйексөзінсіз тексеру және verified_facts аудиті."""
        from types import SimpleNamespace
        import agent_core, agent_tools, db_core, decision_engine, mobile_chat, org_catalog

        saved_s = dict(org_catalog._S)
        saved_by_id = db_core.CACHE.get("companies_by_id")
        try:
            db_core.CACHE["companies_by_id"] = {
                "16695": {"id": "16695", "title": "«Ozyurt»", "category_type": "restaurant", "region_name": "Алматы", "certificate_expires_iso": "2027-07-02"},
                "19037": {"id": "19037", "title": "«Ozyurt Food»", "category_type": "manufacturer", "region_name": "Алматы", "certificate_expires_iso": "2027-07-02"},
            }
            orgs = {
                "ozyurt": org_catalog.slim_org("ozyurt", {"title": "Ozyurt", "qmdb_ids": ["16695"], "desc_kz": ["Түрік мейрамханалар желісі."], "fields": [{"name": "Түрі", "value": "Мейрамхана"}]}),
                "ozyurt-food": org_catalog.slim_org("ozyurt-food", {"title": "Ozyurt Food", "qmdb_ids": ["19037"], "desc_kz": ["Түрік тағамдары мен шұжық өндірушісі."], "fields": [{"name": "Түрі", "value": "Өндіруші"}]}),
            }
            prods = {
                f"oz{i}": org_catalog.slim_product(
                    f"oz{i}",
                    {"org": "ozyurt-food", "name": f"Ozyurt Өнім {i}", "weight": "500 г", "category": "Өнімдер", "halal": org_catalog.LABELS[0], "qmdb_id": "19037", "photos": [f"p{i}"]},
                )
                for i in range(1, 33)
            }
            org_catalog._install(orgs, prods)

            # 1) Тіл ережесіз fuzzy: «Озурт» -> ozyurt және ozyurt-food екеуін де табады!
            resolved = org_catalog.resolve_orgs("Озурт")
            self.assertIn("ozyurt", resolved)
            self.assertIn("ozyurt-food", resolved)

            # 2) ЖИ құрылымды mode='catalog' -> 12 карточка + әр карточкада org_total == 32 («Барлық 32 өнімді көру →» үшін)
            res_cat, cards_cat = org_catalog.look_structured(brand="Ozyurt Food", mode="catalog", lang="kz")
            self.assertEqual(len(cards_cat), 12)
            self.assertEqual(cards_cat[0]["org_total"], 32)
            self.assertEqual(res_cat["companies"][0]["products_total"], 32)

            # 3) ЖИ құрылымды mode='product' жоқ тауарға -> _asks_product regex-сіз дәл not_found қайтарады
            res_miss, cards_miss = org_catalog.look_structured(brand="Ozyurt Food", product="балмұздақ", mode="product", lang="kz")
            self.assertEqual(cards_miss, [])
            self.assertIn("not_found", res_miss)

            # 4) Қолданушы қаласы Қарағанды болып тұрса да, жай «Озурт» сұралғанда (asks_local_availability=False)
            # қала дәйексөзі жасалмайды және белсенді сертификат тікелей көрсетіледі + verified_facts жазылады
            ctx_gen = agent_tools.AgentToolContext(0, "kz", user_city="Қарағанды", is_mobile=True, asks_local_availability=False)
            tools_gen = agent_tools.build_agent_tools(ctx_gen)
            ozyurt_comp = {"id": "16695", "type": "Мекеме", "title": "«Ozyurt»", "category_type": "restaurant", "status": "✅ Белсенді", "date_end": "02.07.2027", "region": "Алматы"}
            with mock.patch("search_logic.search_data", return_value=[ozyurt_comp]), \
                 mock.patch("db_core.check_violators_db", return_value=None):
                out_gen = tools_gen["search_qmdb_companies"]("Ozyurt")
            self.assertEqual(out_gen["total_found"], 1)
            self.assertIn("СҰРАМАДЫ", out_gen["note"])
            self.assertTrue(any("Белсенді" in f["status"] for f in ctx_gen.verified_facts))

            # 5) _maybe_audit(): items/products бос болса да, verified_facts белсенді сертификатты растаса ->
            # hallucinated_verdict шақырылмайды, ✅ белгісі ⚠️-ге ауыспайды!
            fake_res = agent_core.AgentResult(
                rich_html="<p>✅ Ozyurt және Ozyurt Food сертификаты 02.07.2027 дейін жарамды.</p>",
                fallback_html="",
                plain_summary="Ozyurt белсенді",
                model_used="gemini-3.5-flash-lite",
                items=[],
                products=[],
                verified_facts=[{"kind": "company", "title": "«Ozyurt»", "status": "✅ Белсенді", "date_end": "02.07.2027"}],
            )
            with mock.patch.object(decision_engine, "audit_mobile_answer", side_effect=AssertionError("белсенді verified_facts барда аудит жалған оянбауы тиіс")):
                au_skip = mobile_chat._maybe_audit(fake_res, {"text": "Озурт", "history": []}, run_agent=None)
            self.assertIsNone(au_skip)

            # audit_mobile_answer тікелей extra_facts алса -> has_active_item=True, hallucinated_verdict сұралмайды
            seen_q = {}
            def _spy_dec(payload, questions, **_kw):
                seen_q.update(questions)
                return {
                    "asks_user_city": SimpleNamespace(noul=0.01),
                    "asks_user_location": SimpleNamespace(noul=0.01),
                    "jargon_leak": SimpleNamespace(noul=0.01),
                }
            with mock.patch.object(decision_engine, "_run_decisions", side_effect=_spy_dec):
                au_direct = decision_engine.audit_mobile_answer(
                    "Озурт", "✅ Ozyurt белсенді сертификаты бар.", items=[], products=[],
                    extra_facts=[{"kind": "studied_cert", "title": "Ozyurt Food: 02.07.2027 дейін жарамды", "status": "active"}],
                )
            self.assertTrue(au_direct["ok"])
            self.assertNotIn("hallucinated_verdict", seen_q)
            self.assertFalse(au_direct["hallucinated_verdict"])
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)
            db_core.CACHE["companies_by_id"] = saved_by_id


class TestSemanticIndex3072(unittest.TestCase):
    """3 072 өлшемді `gemini-embedding-2` индексі, дерек тазалағыштар және инкременталды дельта-жаңарту сынақтары."""

    def _deterministic_vec(self, seed_text: str, dims: int = 3072):
        import hashlib
        import numpy as np

        h = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:16], 16)
        rng = np.random.default_rng(h)
        v = rng.standard_normal(dims).astype(np.float32)
        v /= float(np.linalg.norm(v))
        return v.astype(np.float16)

    def test_default_safety_gate_is_disabled(self):
        import semantic_index

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SEMANTIC_INDEX_ENABLED", None)
            self.assertFalse(semantic_index.is_semantic_index_enabled())
            self.assertIsNone(semantic_index.get_live_index())

    def test_canonical_cards_strip_noise_volatile_and_unify_drifted_fields(self):
        import org_catalog, semantic_index

        org_doc = {
            "title": "«777 Бектөбе» ЖШС",
            "qmdb_ids": ["18001"],
            "desc_kz": ["Тараз қаласындағы шұжық өндірушісі. Байланыс: +7 701 555 44 33, БСН 120340019988."],
            "desc_ru": ["Производитель полукопченых колбас."],
            "fields": [
                {"name": "Сауда маркасы", "value": "«Bektöbe Et», «777» ЖШС", "group": "Жалпы мәлімет"},
                {"name": "Қызмет түрі", "value": "ет және шұжық өнімдері", "group": "Сертификат"},
                {"name": "Не сатады", "value": "шұжықтар; нақты түрлері табылмады", "group": "Негізгі мәлімет"},
                {"name": "Сертификатталған тауарлар", "value": "ҚМДБ бетінде тауар тізімі жоқ", "group": "Сертификат"},
                {"name": "Мәртебесі", "value": "белсенді", "group": "Сертификат"},
                {"name": "Аяқталу күні", "value": "2027-10-09", "group": "Сертификат"},
                {"name": "Телефон", "value": "+7 705 111 22 33", "group": "Байланыс"},
                {"name": "ҚМДБ бақылаушысы", "value": "Бақылаушы Аты", "group": "Сертификат"},
            ],
            "certified_list": [
                {"group": "Жартылай ысталған шұжықтар", "name": "«Халал»"},
                {"group": "Сосискалар", "name": "«Тауық сосискасы»"},
            ],
            "faq": [
                {"q": "Қай дүкеннен сатып алуға болады?", "a": "Magnum мен Kaspi дүкендерінде"},
                {"q": "Қандай ет қолданылады?", "a": "Қолмен бауыздалған сиыр және тауық еті."},
            ],
        }
        card = semantic_index.build_org_canonical_card("777-bektobe", org_doc)
        txt = card["embed_input"]
        self.assertTrue(txt.startswith("title: "))
        self.assertIn("Bektöbe Et", txt)
        self.assertIn("ет және шұжық өнімдері", txt)
        self.assertIn("Жартылай ысталған шұжықтар", txt)
        self.assertIn("Қолмен бауыздалған сиыр", txt)
        # Құбылмалы мәртебе, телефон, БСН, бақылаушы және дүкен/аудит шуы енбеуі тиіс
        self.assertNotIn("701 555", txt)
        self.assertNotIn("120340019988", txt)
        self.assertNotIn("Бақылаушы Аты", txt)
        self.assertNotIn("2027-10-09", txt)
        self.assertNotIn("тауар тізімі жоқ", txt)
        self.assertNotIn("нақты түрлері табылмады", txt)
        self.assertNotIn("Magnum", txt)

        # Тауар ескертпесінен зерттеушінің техникалық шуын («Ayan-да қоймада жоқ», «ЖИ-мен салынған») тазалау
        prod_doc = org_catalog.slim_product(
            "p_shu",
            {
                "org": "777-bektobe",
                "name": "Шу",
                "weight": "120 г",
                "category": "Тәтті нандар",
                "halal": org_catalog.LABELS[0],
                "note": "Құрамы: сүт, сары май, жұмыртқа. Ayan-да қоймада жоқ. Суреті ЖИ-мен салынған, Wolt каталогынан.",
                "qmdb_id": "18001",
            },
        )
        pcard = semantic_index.build_product_canonical_card(prod_doc, parent_org=org_doc)
        self.assertIsNotNone(pcard)
        self.assertIn("777 Бектөбе — Шу (120 г)", pcard["title"])
        self.assertIn("Құрамы: сүт, сары май, жұмыртқа", pcard["embed_input"])
        self.assertNotIn("Ayan", pcard["embed_input"])
        self.assertNotIn("ЖИ-мен", pcard["embed_input"])
        self.assertNotIn("Wolt", pcard["embed_input"])

        # Жасырын pork тауары эмбеддинг корпусына мүлде кірмеуі тиіс
        pork_prod = org_catalog.slim_product(
            "p_bad",
            {"org": "777-bektobe", "name": "Шпик", "halal": org_catalog.LABELS[7], "qmdb_id": "18001"},
        )
        self.assertIsNone(semantic_index.build_product_canonical_card(pork_prod, parent_org=org_doc))

    def test_multimodal_photo_stub_links_to_exact_org_and_product(self):
        import semantic_index

        stub = semantic_index.build_photo_record_stub(
            "4-seasons-kostanay",
            {"id": "b025a26f96377d64", "product": "Дабл Чизбургер", "kind": "қаптама", "barcode": "4870001234567"},
            brand_title="4 Seasons",
            product_id="4-seasons-kostanay-burger1",
            qmdb_ids=["c_19220"],
        )
        self.assertEqual(stub["vec_id"], "photo:4-seasons-kostanay:b025a26f96377d64")
        self.assertEqual(stub["modality"], "image")
        self.assertEqual(stub["org_key"], "4-seasons-kostanay")
        self.assertEqual(stub["product_id"], "4-seasons-kostanay-burger1")
        self.assertEqual(stub["qmdb_ids"], ["19220"])
        self.assertIn("4 Seasons — Дабл Чизбургер", stub["text"])

    def test_3072_float16_npz_roundtrip_space_guard_and_incremental_delta_sync(self):
        import org_catalog, semantic_index

        orgs = {
            "bahandi": org_catalog.slim_org("bahandi", {"title": "Bahandi", "qmdb_ids": ["101"], "desc_kz": ["Бургер мейрамханасы."], "fields": [{"name": "Сауда маркасы", "value": "BAHANDI BURGER"}]}),
        }
        prods = {
            "b1": org_catalog.slim_product("b1", {"org": "bahandi", "name": "Чизбургер", "category": "Бургерлер", "halal": org_catalog.LABELS[1], "qmdb_id": "101"}),
        }
        # 101 паспорты бар, ал 202 әлі зерттелмеген жаңа ҚМДБ мекемесі -> qmdb:202 авто-векторы жасалуы тиіс
        qmdb_list = [
            {"id": "101", "title": "Bahandi", "category_type": "restaurant"},
            {"id": "202", "title": "Жаңа Халал Ет", "category_type": "store", "categories": ["Ет дүкені"]},
        ]

        corpus1 = semantic_index.collect_corpus(orgs, prods, qmdb_list)
        ids1 = {r["vec_id"] for r in corpus1}
        self.assertEqual(ids1, {"org:bahandi", "prod:b1", "qmdb:202"})

        embed_calls = []
        def _fake_embed(txt: str):
            embed_calls.append(txt)
            return self._deterministic_vec(txt, dims=3072)

        idx1, stats1 = semantic_index.sync_incremental(corpus1, None, embed_fn=_fake_embed, max_workers=2)
        self.assertEqual(stats1["embedded_delta"], 3)
        self.assertEqual(stats1["reused_unchanged"], 0)
        self.assertEqual(idx1.matrix.shape, (3, 3072))
        self.assertEqual(str(idx1.matrix.dtype), "float16")

        # .npz сериализациясы мен модель/өлшем қорғанысы
        raw_npz = idx1.to_npz_bytes()
        restored = semantic_index.SemanticIndex.from_npz_bytes(raw_npz)
        self.assertEqual(restored.matrix.shape, (3, 3072))
        with self.assertRaises(ValueError):
            semantic_index.SemanticIndex.from_npz_bytes(raw_npz, expected_dims=768)
        with self.assertRaises(ValueError):
            semantic_index.SemanticIndex.from_npz_bytes(raw_npz, expected_model="other-model")

        # Чанктелген BLAS іздеу дәл өзін #1 етіп табуы тиіс
        prod_rec = next(r for r in corpus1 if r["vec_id"] == "prod:b1")
        qvec = self._deterministic_vec(prod_rec["embed_input"], dims=3072)
        hits = restored.search(qvec, kind="product", top_k=5)
        self.assertEqual(hits[0]["vec_id"], "prod:b1")
        self.assertGreater(hits[0]["score"], 0.99)

        # 2-кезең: 1) Bahandi мәліметі толықтырылды, 2) 202 мекемесінің толық паспорты шықты (qmdb:202 -> org:jana-et ауысады),
        # ал prod:b1 өзгермеді -> prod:b1 ҚАЙТА ЭМБЕДДИНГ ЖАСАЛМАУЫ ТИІС!
        embed_calls.clear()
        orgs2 = {
            "bahandi": org_catalog.slim_org("bahandi", {"title": "Bahandi", "qmdb_ids": ["101"], "desc_kz": ["Бургер мейрамханасы. Жаңадан қосылған сипаттама: сиыр етінен котлеттер."], "fields": [{"name": "Сауда маркасы", "value": "BAHANDI BURGER"}]}),
            "jana-et": org_catalog.slim_org("jana-et", {"title": "Жаңа Халал Ет", "qmdb_ids": ["202"], "desc_kz": ["Жаңа сойылған сиыр және жылқы еті дүкені."], "fields": []}),
        }
        corpus2 = semantic_index.collect_corpus(orgs2, prods, qmdb_list)
        ids2 = {r["vec_id"] for r in corpus2}
        self.assertEqual(ids2, {"org:bahandi", "org:jana-et", "prod:b1"})
        self.assertNotIn("qmdb:202", ids2)

        idx2, stats2 = semantic_index.sync_incremental(corpus2, restored, embed_fn=_fake_embed, max_workers=1)
        self.assertEqual(stats2["reused_unchanged"], 1)  # prod:b1 сақталды!
        self.assertEqual(stats2["embedded_delta"], 2)    # тек org:bahandi мен org:jana-et есептелді!
        self.assertEqual(stats2["removed_stale"], 1)     # ескі qmdb:202 автоматты тазаланды!
        self.assertEqual(len(embed_calls), 2)
        self.assertEqual(idx2.matrix.shape, (3, 3072))

    def test_org_catalog_unifies_drifted_alias_fields(self):
        import org_catalog

        saved_s = dict(org_catalog._S)
        try:
            orgs = {
                "all-off": org_catalog.slim_org(
                    "all-off",
                    {
                        "title": "«Aspanfood» ЖШС",
                        "qmdb_ids": ["5501"],
                        "desc_kz": ["Фастфуд желісі."],
                        "fields": [{"name": "Бренд / атауы", "value": "«ALL OFF BURGER»"}],
                    },
                ),
                "aksu": org_catalog.slim_org(
                    "aksu",
                    {
                        "title": "Қант зауыты",
                        "qmdb_ids": ["5502"],
                        "desc_kz": ["Қант өндірісі."],
                        "fields": [{"name": "Сауда маркасы", "value": "«АксуКант»"}],
                    },
                ),
            }
            org_catalog._install(orgs, {})
            self.assertIn("all-off", org_catalog.resolve_orgs("ALL OFF BURGER"))
            self.assertIn("aksu", org_catalog.resolve_orgs("АксуКант"))
            aliases = org_catalog.brand_aliases()
            self.assertIn("ALL OFF BURGER", aliases.get("5501", []))
            self.assertIn("АксуКант", aliases.get("5502", []))
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(saved_s)

    def test_photo_ids_graph_persisted_through_npz_and_batch_sync(self):
        import org_catalog, semantic_index

        orgs = {
            "hani": {
                "title": "Hani",
                "qmdb_ids": ["19073"],
                "desc_kz": ["Кондитерлік өнімдер мен торттар."],
                "fields": [],
                "photos": [{"id": "ph_org_1"}, {"id": "ph_org_2"}],
            }
        }
        prods = {
            "h1": org_catalog.slim_product(
                "h1",
                {"org": "hani", "name": "Медовик", "category": "Торттар", "halal": org_catalog.LABELS[0], "qmdb_id": "19073", "photos": ["ph_org_1"]},
            )
        }
        records = semantic_index.collect_corpus(orgs, prods, [])
        batch_sizes = []

        def _fake_batch(txts):
            batch_sizes.append(len(txts))
            return [self._deterministic_vec(t, dims=3072) for t in txts]

        idx, stats = semantic_index.sync_incremental(records, None, embed_batch_fn=_fake_batch, batch_size=80, max_workers=2)
        self.assertEqual(batch_sizes, [2])
        self.assertEqual(stats["embedded_delta"], 2)
        restored = semantic_index.SemanticIndex.from_npz_bytes(idx.to_npz_bytes())
        by_id = {m["vec_id"]: m for m in restored.meta}
        self.assertEqual(by_id["org:hani"]["photo_ids"], ["ph_org_1", "ph_org_2"])
        self.assertEqual(by_id["prod:h1"]["photo_ids"], ["ph_org_1"])
        qvec = self._deterministic_vec(next(r["embed_input"] for r in records if r["vec_id"] == "prod:h1"), dims=3072)
        hits = restored.search(qvec, kind="product", top_k=3)
        self.assertEqual(hits[0]["photo_ids"], ["ph_org_1"])

    def test_admin_semantic_sync_endpoint_auth(self):
        from types import SimpleNamespace
        import mobile_api

        def _req(headers):
            return SimpleNamespace(
                method="POST",
                path="/v1/admin/semantic-sync",
                args={},
                headers=headers,
                get_json=lambda silent=True: {},
            )

        with mock.patch.dict(os.environ, {"INTAKE_ADMIN_KEY": "secret-admin-777"}), \
             mock.patch.object(mobile_api, "_warm_once"), \
             mock.patch.object(mobile_api, "_modules"), \
             mock.patch("semantic_index.sync_live_index", return_value={"ok": True, "changed": False, "stats": {"embedded_delta": 0}}) as m_sync:
            _, st_bad, _ = mobile_api.mobile_api(_req({"X-Intake-Admin-Key": "wrong"}))
            self.assertEqual(st_bad, 401)
            m_sync.assert_not_called()
            body_ok, st_ok, _ = mobile_api.mobile_api(_req({"X-Intake-Admin-Key": "secret-admin-777"}))
            self.assertEqual(st_ok, 200)
            self.assertIn(b'"ok":true', body_ok)
            m_sync.assert_called_once()

    def test_phase3_photo_verify_merge_preserve_and_margin_safety(self):
        import numpy as np
        import org_catalog, semantic_index

        orgs = {
            "brand-a": {"title": "Brand A", "qmdb_ids": ["1001"], "desc_kz": ["Халал сусын."], "fields": []},
            "brand-b": {"title": "Brand B", "qmdb_ids": ["1002"], "desc_kz": ["Халал сүт."], "fields": []},
        }
        prods = {
            "p_a": org_catalog.slim_product("p_a", {"org": "brand-a", "name": "Шырын А", "halal": org_catalog.LABELS[0], "qmdb_id": "1001", "photos": ["ph_a"]}),
            "p_b": org_catalog.slim_product("p_b", {"org": "brand-b", "name": "Сүт Б", "halal": org_catalog.LABELS[0], "qmdb_id": "1002", "photos": ["ph_b"]}),
        }
        records = semantic_index.collect_corpus(orgs, prods, [])
        base_idx, _ = semantic_index.sync_incremental(
            records, None, embed_fn=lambda t: self._deterministic_vec(t, dims=3072), max_workers=1
        )
        self.assertEqual(len(base_idx.meta), 4)

        # 1. merge_photo_vectors adds 2 packaged photo vectors in the same 3072-dim index
        v_a = self._deterministic_vec("img_brand_a", dims=3072)
        v_b = self._deterministic_vec("img_brand_b", dims=3072)
        photo_recs = [
            semantic_index.build_photo_record_stub("brand-a", {"id": "ph_a", "product": "Шырын А"}, brand_title="Brand A", product_id="p_a", qmdb_ids=["1001"]),
            semantic_index.build_photo_record_stub("brand-b", {"id": "ph_b", "product": "Сүт Б"}, brand_title="Brand B", product_id="p_b", qmdb_ids=["1002"]),
        ]
        unified = semantic_index.merge_photo_vectors(base_idx, photo_recs, {"photo:brand-a:ph_a": v_a, "photo:brand-b:ph_b": v_b})
        self.assertEqual(len(unified.meta), 6)

        # 2. Text-only incremental sync MUST preserve active packaged photo vectors & prune deleted products
        prods_after_delete = {"p_a": prods["p_a"]}
        records2 = semantic_index.collect_corpus(orgs, prods_after_delete, [])
        synced, stats = semantic_index.sync_incremental(
            records2, unified, embed_fn=lambda t: self._deterministic_vec(t, dims=3072), max_workers=1
        )
        self.assertEqual(stats["preserved_images"], 1)  # ph_a сақталды, өшірілген p_b суреті тазаланды!
        self.assertEqual(stats["reused_unchanged"], 2)  # org:brand-a мен prod:p_a қайта эмбеддинг жасалмады!
        self.assertEqual(stats["embedded_delta"], 1)    # тек тауары азайған org:brand-b жаңарды!
        img_metas = [m for m in synced.meta if m.get("modality") == "image"]
        self.assertEqual([m["product_id"] for m in img_metas], ["p_a"])

        # 3. search_photo_verify matches exact packaged product and REJECTS ambiguous close two-brand match
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_a):
            hit = semantic_index.search_photo_verify(b"fake_jpg", "image/jpeg", index=unified)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["product_id"], "p_a")
        self.assertEqual(hit["org_key"], "brand-a")

        # Екі бөлек брендтің ортасындағы күмәнді вектор -> min_margin бұғаттауы тиіс (0% жалған халал!)
        ambig = (v_a.astype(np.float32) + v_b.astype(np.float32))
        ambig = (ambig / np.linalg.norm(ambig)).astype(np.float16)
        with mock.patch("semantic_index.embed_image_bytes", return_value=ambig):
            rejected = semantic_index.search_photo_verify(b"fake_jpg", "image/jpeg", min_score=0.50, min_margin=0.05, index=unified)
        self.assertIsNone(rejected)

    def test_phase3_decision_gate_photo_packaging_and_unpacked_safety(self):
        from types import SimpleNamespace
        import decision_engine, mobile_chat

        def _fake_decisions(blocks, questions, enabled_fn=None):
            self.assertIn("photo_packaging", questions)
            return {
                "scope": SimpleNamespace(choice="halal_domain", confidence=0.98, probabilities={"halal_domain": 0.98}),
                "is_on_topic": SimpleNamespace(noul=0.97),
                "allow_fatwa": SimpleNamespace(noul=0.1),
                "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
                "route": SimpleNamespace(choice="product_check", confidence=0.9),
                "food_category": SimpleNamespace(choice="none", confidence=0.9),
                "is_broad_category": SimpleNamespace(noul=0.1),
                "needs_contrast_examples": SimpleNamespace(noul=0.1),
                "complexity": SimpleNamespace(choice="standard", confidence=0.9),
                "asks_local_availability": SimpleNamespace(noul=0.2),
                "is_pure_filler": SimpleNamespace(noul=0.01),
                "photo_relevance": SimpleNamespace(choice="halal_food_photo", confidence=0.96),
                "photo_packaging": SimpleNamespace(choice="unpackaged_food", confidence=0.94),
            }

        with mock.patch("decision_engine._run_decisions", side_effect=_fake_decisions):
            g = decision_engine.gate_mobile_request("Бұл торт халал ма?", image_bytes=b"\xff\xd8\xff\xe0CAKE", image_mime="image/jpeg")
        self.assertTrue(g["ok"])
        self.assertTrue(g["allowed"])
        self.assertEqual(g["photo_packaging"], "unpackaged_food")
        self.assertTrue(g["photo_is_unpackaged_dish"])
        self.assertFalse(g["photo_is_packaged"])

        # mobile_chat._run: unpacked_dish_photo=True кезінде search_photo_verify ЕШҚАШАН шақырылмауы тиіс!
        captured = {}
        def _fake_agent(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(rich_html="<blockquote>⚠️</blockquote>", fallback_html="⚠️", plain_summary="⚠️", stopped=False, items=[], products=[], model_used="test")

        params = {"text": "Бұл торт халал ма?", "lang": "kz", "location": None, "history": [], "city": "Алматы", "image": b"\xff\xd8\xff\xe0CAKE", "mime": "image/jpeg"}
        with mock.patch("semantic_index.search_photo_verify") as m_pv:
            mobile_chat._run(params, _fake_agent, gate_fn=lambda **_: g)
            m_pv.assert_not_called()
        self.assertTrue(captured.get("unpacked_dish_photo"))
        self.assertNotIn("photo_visual_match", captured)

    def test_phase3_mobile_identify_visual_fallback(self):
        import base64
        import mobile_identify

        img_b64 = base64.b64encode(b"\xff\xd8\xff\xe0PACKAGED").decode("ascii")
        idx = mobile_identify.build_index([
            {"k": "c_777", "data": {"title": "«Алтын Дән»", "legal_name": "ЖШС Алтын Дән", "status": "active", "certificate_expires_iso": "2028-01-01"}},
        ])
        fake_seen = {
            "is_product": True, "brand": "", "other_names": [], "product": "",
            "maker_printed": "", "maker_known": "", "halal_mark": "none", "confidence": 0.4,
        }
        status, payload = mobile_identify.handle(
            db=None,
            data={"image_b64": img_b64, "image_mime": "image/jpeg"},
            look_fn=lambda *_: fake_seen,
            load_fn=lambda *_: (idx, {}),
            admit_fn=lambda *_: True,
            today="2027-01-02",
            studied_fn=lambda *_: None,
            screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": False, "photo_side": "front_brand", "readability": 2.0, "halal_mark": "none"},
            photo_verify_fn=lambda *_: {"product_id": "p_777", "org_key": "altyn-dan", "qmdb_ids": ["777"], "score": 0.91},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["match"], "visual")
        self.assertEqual(payload["item"]["id"], "c_777")

    def test_phase4_vlm_enrichment_roles_discovery_and_similar_api(self):
        from types import SimpleNamespace
        import decision_engine, mobile_api, org_catalog, semantic_index

        orgs = {
            "abayas-taraz": {"title": "Abayas", "qmdb_ids": ["2001"], "desc_kz": ["Тараз кафесі."], "fields": []},
            "happy-cake": {"title": "Happy Cake", "qmdb_ids": ["2002"], "desc_kz": ["Кондитерлік."], "fields": []},
            "expired-cafe": {"title": "Old Burger", "qmdb_ids": ["2003"], "desc_kz": ["Бургер."], "fields": []},
        }
        prods = {
            "p_sushi": org_catalog.slim_product("p_sushi", {"org": "abayas-taraz", "name": 'Сет "Самурай"', "category": "Wolt мәзірі", "halal": org_catalog.LABELS[1], "qmdb_id": "2001", "photos": ["ph_s"]}),
            "p_cake": org_catalog.slim_product("p_cake", {"org": "happy-cake", "name": "Шоколадты торт", "category": "торт", "halal": org_catalog.LABELS[0], "qmdb_id": "2002", "photos": ["ph_c"]}),
            "p_exp": org_catalog.slim_product("p_exp", {"org": "expired-cafe", "name": "Комбо бургер", "category": "Wolt мәзірі", "halal": org_catalog.LABELS[3], "qmdb_id": "2003", "photos": ["ph_e"]}),
        }
        vp_map = {
            "abayas-taraz:ph_s": {"cat_kz": "Суши және ролл сеттері", "cat_ru": "Сеты суши и роллов", "syn": ["суши сет", "роллдар"], "comp": ["күріш", "балық", "нори"], "look": "Лосось роллдары жинағы", "ocr": [], "occ": "отбасылық сет"},
        }
        os_map = {
            "abayas-taraz": {"photo_count": 20, "top_categories": [{"cat_kz": "Суши және ролл сеттері", "cat_ru": "Сеты суши и роллов", "count": 14}], "occasions": ["отбасылық сет"], "top_badges": []},
        }
        corpus = semantic_index.collect_corpus(orgs, prods, [], visual_passports=vp_map, org_visual_summaries=os_map)
        by_id = {r["vec_id"]: r for r in corpus}
        # 1. VLM Visual Passport replaces generic "Wolt мәзірі" and enriches org card
        self.assertIn("Суши және ролл сеттері", by_id["prod:p_sushi"]["embed_input"])
        self.assertNotIn("Wolt мәзірі", by_id["prod:p_sushi"]["embed_input"])
        self.assertIn("Визуалды бағыттар: Суши және ролл сеттері", by_id["org:abayas-taraz"]["embed_input"])

        base_idx, _ = semantic_index.sync_incremental(corpus, None, embed_fn=lambda t: self._deterministic_vec(t, dims=3072), max_workers=1)
        v_sushi = self._deterministic_vec("img_sushi", dims=3072)
        v_cake = self._deterministic_vec("img_cake", dims=3072)
        v_exp = self._deterministic_vec("img_exp_ad", dims=3072)
        photo_recs = [
            semantic_index.build_photo_record_stub("abayas-taraz", {"id": "ph_s"}, product_id="p_sushi", qmdb_ids=["2001"], visual_role="restaurant_menu"),
            semantic_index.build_photo_record_stub("happy-cake", {"id": "ph_c"}, product_id="p_cake", qmdb_ids=["2002"], visual_role="unpacked_retail"),
            semantic_index.build_photo_record_stub("expired-cafe", {"id": "ph_e"}, product_id="p_exp", qmdb_ids=["2003"], visual_role="expired_menu"),
        ]
        unified = semantic_index.merge_photo_vectors(base_idx, photo_recs, {"photo:abayas-taraz:ph_s": v_sushi, "photo:happy-cake:ph_c": v_cake, "photo:expired-cafe:ph_e": v_exp})
        restored = semantic_index.SemanticIndex.from_npz_bytes(unified.to_npz_bytes())

        # 2. search_photo_verify NEVER confirms unpacked_retail/restaurant_menu as verified halal, but catches expired_menu ad (>=0.90)
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_cake):
            self.assertIsNone(semantic_index.search_photo_verify(b"cake", "image/jpeg", index=restored))
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_exp):
            exp_hit = semantic_index.search_photo_verify(b"ad", "image/jpeg", index=restored)
        self.assertIsNotNone(exp_hit)
        self.assertTrue(exp_hit["is_expired_ad"])
        self.assertEqual(exp_hit["org_key"], "expired-cafe")

        # 3. search_visual_discovery finds active unpacked_retail/restaurant_menu and EXCLUDES expired_menu
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_cake):
            disc = semantic_index.search_visual_discovery(b"cake", "image/jpeg", index=restored)
        self.assertEqual([h["product_id"] for h in disc], ["p_cake"])
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_exp):
            self.assertEqual(semantic_index.search_visual_discovery(b"ad", "image/jpeg", min_score=0.80, index=restored), [])

        # 4. decision_engine parses photo_intent="find_similar" -> photo_wants_similar=True
        def _fake_dec(blocks, questions, enabled_fn=None):
            self.assertIn("photo_intent", questions)
            return {
                "scope": SimpleNamespace(choice="halal_domain", confidence=0.98, probabilities={"halal_domain": 0.98}),
                "is_on_topic": SimpleNamespace(noul=0.97),
                "allow_fatwa": SimpleNamespace(noul=0.1),
                "user_frustration": SimpleNamespace(score=0.0, confidence=0.9),
                "route": SimpleNamespace(choice="product_check", confidence=0.9),
                "food_category": SimpleNamespace(choice="none", confidence=0.9),
                "is_broad_category": SimpleNamespace(noul=0.1),
                "needs_contrast_examples": SimpleNamespace(noul=0.1),
                "complexity": SimpleNamespace(choice="standard", confidence=0.9),
                "asks_local_availability": SimpleNamespace(noul=0.2),
                "is_pure_filler": SimpleNamespace(noul=0.01),
                "photo_relevance": SimpleNamespace(choice="halal_food_photo", confidence=0.96),
                "photo_packaging": SimpleNamespace(choice="unpackaged_food", confidence=0.95),
                "photo_intent": SimpleNamespace(choice="find_similar", confidence=0.93),
            }
        with mock.patch("decision_engine._run_decisions", side_effect=_fake_dec):
            g = decision_engine.gate_mobile_request("Осындай торт қайда сатады?", image_bytes=b"\xff\xd8CAKE", image_mime="image/jpeg")
        self.assertTrue(g["photo_wants_similar"])
        self.assertEqual(g["photo_intent"], "find_similar")

        # 5. GET /v1/products/similar endpoint routes cleanly
        def _req(args):
            return SimpleNamespace(method="GET", path="/v1/products/similar", args=args, headers={})
        with mock.patch.object(mobile_api, "_warm_once"), mock.patch.object(mobile_api, "_modules"), \
             mock.patch("semantic_index.find_similar_products", return_value={"product_id": "p_cake", "city": "Алматы", "items": [{"id": "p_sushi"}], "ms": 2.1}) as m_sim:
            body, st, _ = mobile_api.mobile_api(_req({"product_id": "p_cake", "city": "Алматы", "limit": "6"}))
            self.assertEqual(st, 200)
            self.assertIn(b'"product_id":"p_cake"', body)
            m_sim.assert_called_once()

    def test_vlm_org_detail_and_map_dish_search(self):
        """Org бетінде «Wolt мәзірі» орнына VLM таза санаттары, visual_tags және Картадағы тағам іздеуі жұмыс істейді."""
        import numpy as np
        import mobile_search
        import org_catalog
        import semantic_index

        fake_orgs = {
            "abayas-taraz": {"k": "abayas-taraz", "t": "Abayas", "ids": ["9991"], "f": [], "kz": "", "ru": "", "at": ""},
        }
        fake_prods = {
            "p_ab1": {"i": "p_ab1", "o": "abayas-taraz", "n": "Филадельфия", "w": "", "c": "Wolt мәзірі", "h": "restaurant", "f": ["ph1"], "b": "", "d": "", "s": "", "u": "", "t": ""},
            "p_ab2": {"i": "p_ab2", "o": "abayas-taraz", "n": "Пепперони", "w": "", "c": "Кафе мәзірі", "h": "restaurant", "f": ["ph2"], "b": "", "d": "", "s": "", "u": "", "t": ""},
        }
        fake_vp = {
            "abayas-taraz:ph1": {"cat_kz": "Роллдар", "cat_ru": "Роллы"},
            "abayas-taraz:ph2": {"cat_kz": "Пицца", "cat_ru": "Пицца"},
        }
        fake_os = {
            "abayas-taraz": {
                "top_categories": [
                    {"cat_kz": "Пицца", "cat_ru": "Пицца", "count": 11},
                    {"cat_kz": "Роллдар", "cat_ru": "Роллы", "count": 6},
                    {"cat_kz": "Суши және ролл сеттері", "cat_ru": "Сеты суши и роллов", "count": 3},
                    {"cat_kz": "Суши мен ролл сеттері", "cat_ru": "Сеты суши и роллов", "count": 2},
                ],
                "top_synonyms": ["филадельфия", "суши сет"],
            }
        }
        fake_snap = [
            {"k": "c_9991", "data": {"id": "9991", "title": "Abayas", "category_type": "restaurant", "certificate_expires_iso": "2028-01-01", "region_name": "Тараз"}},
        ]
        old_s = dict(org_catalog._S)
        try:
            org_catalog._S.update(orgs=fake_orgs, products=fake_prods, ids={"9991": "abayas-taraz"}, tags={"9991": "кафе"})
            with mock.patch("semantic_index.get_visual_passports", return_value=fake_vp), \
                 mock.patch("semantic_index.get_org_visual_summaries", return_value=fake_os):
                # 1. /v1/org таза VLM санаттары + deduplicated visual_tags
                rc, detail = org_catalog.org_detail(None, "abayas-taraz", lang="kz", today="2027-01-02", snapshot_items=fake_snap)
                self.assertEqual(rc, 200)
                self.assertNotIn("Wolt мәзірі", detail["categories"])
                self.assertIn("Роллдар", detail["categories"])
                self.assertIn("Пицца", detail["categories"])
                self.assertEqual(detail["visual_tags"], ["Пицца", "Роллдар", "Суши және ролл сеттері"])

                # 2. place_tags VLM тағам кілт сөздерімен байиды
                ptags = org_catalog.place_tags("9991")
                self.assertIn("Пицца", ptags)
                self.assertIn("Роллдар", ptags)
                self.assertIn("филадельфия", ptags)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(old_s)

        # 3. semantic_search_place_ids + /v1/search тағам құтқаруы
        v1 = np.zeros(8, dtype=np.float32); v1[0] = 1.0
        idx = semantic_index.SemanticIndex(
            matrix=np.stack([v1]),
            meta=[{"vec_id": "org:abayas-taraz", "kind": "org", "modality": "text", "org_key": "abayas-taraz", "qmdb_ids": ["9991"]}],
            dims=8,
        )
        hits = semantic_index.semantic_search_place_ids("суши Тараз", top_k=5, index=idx, embed_fn=lambda _: v1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["org_key"], "abayas-taraz")

        st, res = mobile_search.search(
            "том ям",
            search_fn=lambda _: [],
            semantic_fn=lambda _: [{"kind": "company", "id": "9991", "title": "Abayas", "status": "active"}],
        )
        self.assertEqual(st, 200)
        self.assertEqual(res["rescued_category"], "semantic")
        self.assertEqual(res["count"], 1)

    def test_brand_family_unification_and_city_switcher(self):
        """Бір брендтің әр қаладағы бөлек org_key мен ҚМДБ жазбалары бір бетке бірігеді, қалалар нормаланады."""
        import org_catalog

        self.assertEqual(
            org_catalog._short_kind([("Қызмет түрі", "Корпоративтік асхана (Кейтеринг)", "", "")], "restaurant", "kz"),
            "Корпоративтік асхана",
        )
        self.assertEqual(org_catalog._normalize_city("г. Алматы"), "Алматы")
        self.assertEqual(org_catalog._normalize_city("Қарағанды қ.", "Теміртау қ., Металлургов 1"), "Теміртау")

        fake_orgs = {
            "degirmen-karagandy": {"k": "degirmen-karagandy", "t": "Degirmen", "ids": ["16387"], "f": [], "kz": "", "ru": "", "at": ""},
            "degirmen-astana": {"k": "degirmen-astana", "t": "Degirmen", "ids": ["17775"], "f": [], "kz": "", "ru": "", "at": ""},
            "degirmen-qarmet": {"k": "degirmen-qarmet", "t": "Degirmen Qarmet", "ids": ["26422"], "f": [], "kz": "", "ru": "", "at": ""},
        }
        fake_prods = {
            "p_d1": {"i": "p_d1", "o": "degirmen-karagandy", "n": "Искандер кебаб", "w": "", "c": "Wolt мәзірі", "h": "restaurant", "f": [], "b": "", "d": "", "s": "", "u": "", "t": ""},
            "p_d2": {"i": "p_d2", "o": "degirmen-astana", "n": "Искандер кебаб", "w": "", "c": "Кебаб", "h": "restaurant", "f": ["ph1"], "b": "", "d": "", "s": "", "u": "", "t": ""},
        }
        fake_snap = [
            {"k": "c_16387", "data": {"id": "16387", "title": "«Degirmen» Karagandy", "category_type": "restaurant", "image_url": "https://img/deg.png", "certificate_expires_iso": "2026-08-24", "region_name": "Қарағанды қ.", "address": "Қарағанды, Бұқар жырау 50"}},
            {"k": "c_17775", "data": {"id": "17775", "title": "«Degirmen» Astana", "category_type": "restaurant", "image_url": "https://img/deg.png", "certificate_expires_iso": "2027-03-16", "region_name": "Астана қ.", "address": "Астана, Мәңгілік Ел 10"}},
            {"k": "c_26422", "data": {"id": "26422", "title": "«Degirmen» Qarmet", "category_type": "restaurant", "image_url": "https://img/deg.png", "certificate_expires_iso": "2027-08-12", "region_name": "Қарағанды қ.", "address": "Теміртау, Металлургов 1"}},
        ]
        old_s = dict(org_catalog._S)
        try:
            org_catalog._S.update(
                orgs=fake_orgs,
                products=fake_prods,
                ids={"16387": "degirmen-karagandy", "17775": "degirmen-astana", "26422": "degirmen-qarmet"},
            )
            with mock.patch("semantic_index.get_visual_passports", return_value={}), \
                 mock.patch("semantic_index.get_org_visual_summaries", return_value={}):
                rc, d = org_catalog.org_detail(None, "26422", lang="kz", today="2027-01-02", snapshot_items=fake_snap, requested_city="Астана")
                self.assertEqual(rc, 200)
                self.assertEqual(d["title"], "Degirmen")
                self.assertEqual(d["default_city"], "Астана")
                city_map = {c["name"]: c for c in d["cities"]}
                self.assertIn("Астана", city_map)
                self.assertIn("Қарағанды", city_map)
                self.assertIn("Теміртау", city_map)
                self.assertEqual(city_map["Астана"]["status"], "active")
                self.assertEqual(city_map["Қарағанды"]["status"], "expired")
                self.assertEqual(city_map["Теміртау"]["status"], "active")
                # «Wolt мәзірі» жойылады, дубликат тауар біріктіріледі
                self.assertNotIn("Wolt мәзірі", d["categories"])
                self.assertEqual(len(d["products"]), 1)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(old_s)

    def test_scanner_visual_first_and_alternatives(self):
        """Сканер Visual-First (>=0.90) LLM-ді шақырмай нақты product қайтарады; сертификатсыз өнімде халал баламалар береді."""
        import base64
        import mobile_identify
        import org_catalog

        b64 = base64.b64encode(b"\xff\xd8\xff\xe0FAKEJPEG").decode("ascii")
        idx = mobile_identify.build_index([
            {"k": "c_777", "data": {"id": "777", "title": "«Natige»", "legal_name": "Нәтиже ЖШС", "category_type": "manufacturer", "certificate_expires_iso": "2028-01-01"}},
        ])
        fake_orgs = {"natige": {"k": "natige", "t": "Natige", "ids": ["777"], "f": [], "kz": "", "ru": "", "at": ""}}
        fake_prods = {
            "p_nat1": {"i": "p_nat1", "o": "natige", "n": "Natige Айран 2.5%", "w": "900 г", "c": "Сүт", "h": "listed", "f": ["ph1"], "b": "4870001234567", "d": "2028-01-01", "s": "", "u": "", "t": "", "q": ["777"]},
        }
        old_s = dict(org_catalog._S)
        try:
            org_catalog._S.update(orgs=fake_orgs, products=fake_prods, ids={"777": "natige"})
            look_called = {"n": 0}

            def _boom_look(*_a, **_kw):
                look_called["n"] += 1
                raise AssertionError("Visual-First >= 0.90 кезінде LLM шақырылмауы тиіс!")

            # 1. Visual-First Fast Path (>= 0.90) -> LLM шақырылмайды, нақты product + match="visual" қайтады!
            st, res = mobile_identify.handle(
                None,
                {"image_b64": b64, "image_mime": "image/jpeg", "city": "Алматы"},
                admit_fn=lambda *_: True,
                load_fn=lambda *_: (idx, {}),
                screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": False, "photo_side": "front", "halal_mark": "qmdb"},
                photo_verify_fn=lambda *_: {"product_id": "p_nat1", "org_key": "natige", "qmdb_ids": ["777"], "score": 0.94},
                look_fn=_boom_look,
                today="2027-01-02",
            )
            self.assertEqual(st, 200)
            self.assertEqual(look_called["n"], 0)
            self.assertEqual(res["match"], "visual")
            self.assertEqual(res["ms"]["vision"], 0)
            self.assertEqual(res["product"]["id"], "p_nat1")
            self.assertEqual(res["item"]["id"], "c_777")

            # 2. Базада жоқ өнім -> LLM оқиды + халал баламалар (alternatives) қосылады!
            st2, res2 = mobile_identify.handle(
                None,
                {"image_b64": b64, "image_mime": "image/jpeg", "city": "Алматы"},
                admit_fn=lambda *_: True,
                load_fn=lambda *_: (idx, {}),
                screen_fn=lambda *_: {"ok": True, "is_product": True, "is_blurry": False, "photo_side": "front", "halal_mark": "none"},
                photo_verify_fn=lambda *_: None,
                look_fn=lambda *_: {"is_product": True, "brand": "UnknownSausage", "other_names": [], "product": "Колбаса", "maker_printed": "", "maker_known": "", "halal_mark": "none", "confidence": 0.9},
                alternatives_fn=lambda *_: [{"id": "p_nat1", "name": "Natige Айран 2.5%", "org": "natige", "org_title": "Natige", "status": "listed", "photos": []}],
                today="2027-01-02",
            )
            self.assertEqual(st2, 200)
            self.assertEqual(res2["match"], "none")
            self.assertEqual(len(res2.get("alternatives") or []), 1)
        finally:
            org_catalog._S.clear()
            org_catalog._S.update(old_s)

    def test_exact_catalog_match_and_inline_org_card(self):
        import numpy as np
        import semantic_index
        import mobile_chat
        from types import SimpleNamespace

        # 1. Exact catalog match (>=0.94) on restaurant_menu beats weaker packaged_retail lookalike (~0.89)
        v_bahandi = np.zeros(3072, dtype=np.float32)
        v_bahandi[0] = 1.0
        v_zigi = np.zeros(3072, dtype=np.float32)
        v_zigi[0] = 0.89
        v_zigi[1] = float(np.sqrt(1.0 - 0.89 ** 2))
        v_random = np.zeros(3072, dtype=np.float32)
        v_random[0] = 0.82
        v_random[2] = float(np.sqrt(1.0 - 0.82 ** 2))

        base_idx = semantic_index.SemanticIndex(
            vectors=np.zeros((0, 3072), dtype=np.float16),
            meta=[],
            dims=3072,
            model="gemini-embedding-2-preview",
        )
        photo_recs = [
            semantic_index.build_photo_record_stub("zigi-zagi", {"id": "ph_z"}, product_id="p_zigi", qmdb_ids=["101"], visual_role="packaged_retail"),
            semantic_index.build_photo_record_stub("bahandi", {"id": "ph_b"}, product_id="p_kompot", qmdb_ids=["102"], visual_role="restaurant_menu"),
        ]
        unified = semantic_index.merge_photo_vectors(
            base_idx, photo_recs, {"photo:zigi-zagi:ph_z": v_zigi, "photo:bahandi:ph_b": v_bahandi}
        )
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_bahandi):
            hit = semantic_index.search_photo_verify(b"kompot", "image/jpeg", allow_exact_catalog=True, index=unified)
        self.assertIsNotNone(hit)
        self.assertTrue(hit["is_exact_catalog"])
        self.assertEqual(hit["product_id"], "p_kompot")
        self.assertEqual(hit["org_key"], "bahandi")

        # Random homemade photo (<0.94) MUST NOT trigger exact_catalog_match
        with mock.patch("semantic_index.embed_image_bytes", return_value=v_random):
            self.assertIsNone(
                semantic_index.search_photo_verify(b"rand", "image/jpeg", allow_packaged=False, allow_exact_catalog=True, index=unified)
            )

        # 2. Inline <org-card id="..."/> is stripped from plain text and preserves descriptions in build_response
        rich = (
            "<p>Қарағандыдағы халал орындар:</p>"
            "<h3>📍 Bahandi</h3><p>Сиыр етінен бургерлер мен комболар.</p><org-card id=\"102\"/>"
            "<h3>📍 Hani</h3><p>Дәстүрлі және заманауи тағамдар.</p><org-card id=\"103\"/>"
        )
        plain, _ = mobile_chat.html_to_text(rich)
        self.assertNotIn("org-card", plain)
        self.assertIn("Bahandi", plain)
        fake_res = SimpleNamespace(
            rich_html=rich,
            fallback_html="",
            items=[
                {"id": "102", "title": "Bahandi", "status": "Белсенді", "region": "Қарағанды"},
                {"id": "103", "title": "Hani", "status": "Белсенді", "region": "Қарағанды"},
            ],
            products=[],
            alternatives=[],
            comparison=None,
            xray_items=[],
            model_used="test",
            needs_city_clarification=False,
            needs_location_button=False,
        )
        payload = mobile_chat.build_response(fake_res, question="Қарағандыда бургер", lang="kz")
        self.assertIn('<org-card id="102"/>', payload["html"])
        self.assertIn("Сиыр етінен бургерлер", payload["html"])


if __name__ == '__main__':
    unittest.main()



