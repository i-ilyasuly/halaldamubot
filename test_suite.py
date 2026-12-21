# -*- coding: utf-8 -*-
import unittest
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
        self.assertEqual(len(tools), 10)

        # find_nearby_halal without location -> sets needs_location_button=True
        nb = tools["find_nearby_halal"]()
        self.assertTrue(nb["needs_location"])
        self.assertTrue(ctx.needs_location_button)

        # get_qmdb_digital_resources -> contains 1511 & fatua.kz
        res = tools["get_qmdb_digital_resources"]("пәтуа")
        self.assertEqual(res["resources"]["call_center"]["phone"], "1511")
        self.assertEqual(res["resources"]["fatua"]["url"], "https://fatua.kz")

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


class TestAgentHardDisabled(unittest.TestCase):
    """Агент толық дайын болғанша қатаң өшірулі тұруы керек."""

    def test_agent_off_even_when_env_says_on(self):
        import os
        import agent_core
        with mock.patch.dict(os.environ, {"AGENT_MODE_ENABLED": "1", "GEMINI_API_KEY": "test-key"}):
            self.assertTrue(agent_core.AGENT_HARD_DISABLED)
            self.assertFalse(agent_core.is_agent_mode_enabled())

    def test_run_halal_agent_returns_none_when_hard_disabled(self):
        import os
        import agent_core
        with mock.patch.dict(os.environ, {"AGENT_MODE_ENABLED": "1", "GEMINI_API_KEY": "test-key"}):
            self.assertIsNone(agent_core.run_halal_agent(55555, "Bahandi халал ма?"))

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


class TestCleanGoldDataAndPublicAPI(unittest.TestCase):
    """Gold таза база (KZ/RU дедупликация, көп қалалы мекенжай, GPS) және /api/v1 HTTP JSON API тесттері."""

    def test_deduplicate_kz_ru_and_homoglyphs(self):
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
                "title": "«Hani.Bakery» Karagandу",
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
        self.assertEqual(hani["id"], "17914")
        self.assertEqual(set(hani["source_ids"]), {"15052", "17914"})
        self.assertIn("2gis.kz", hani["map_link"])
        self.assertIsNotNone(hani["lat"])
        adal = [x for x in deduped if "Adal Et" in x["title"]][0]
        self.assertEqual(adal["title"], "«Adal Et» ЖШС")
        self.assertNotIn("омир", adal["map_link"])
        self.assertTrue(adal["map_link"].startswith("https://2gis.kz/"))
        self.assertEqual(adal["map_link_source"], "generated_2gis")

    def test_parse_clean_address_stars_and_multicity(self):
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

    def test_clean_api_v1_endpoints(self):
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
            body, code, hdrs = app_main.telegram_webhook(_req("/api/v1/meta"))
            self.assertEqual(code, 200)
            self.assertEqual(hdrs["Access-Control-Allow-Origin"], "*")
            self.assertEqual(_json.loads(body)["total_companies"], 1)

            body, code, _ = app_main.telegram_webhook(_req("/api/v1/companies", {"city": "Қарағанды", "status": "active"}))
            self.assertEqual(code, 200)
            res = _json.loads(body)
            self.assertEqual(res["total"], 1)
            self.assertNotIn("phone", res["items"][0])

            body, code, _ = app_main.telegram_webhook(_req("/api/v1/companies/16033"))
            self.assertEqual(code, 200)
            self.assertEqual(_json.loads(body)["item"]["id"], "18907")

            body, code, _ = app_main.telegram_webhook(_req("/api/v1/ingredients", {"q": "Е120"}))
            self.assertEqual(code, 200)
            self.assertEqual(_json.loads(body)["items"][0]["code"], "E120")

    def test_enrichment_pipeline_archives_stale(self):
        import data_enrichment
        fake_db = mock.MagicMock()
        old_doc = mock.MagicMock(id="99999")
        old_doc.to_dict.return_value = {"content_hash": "abc", "has_embedding": False, "is_archived": False}

        def _coll(name):
            c = mock.MagicMock()
            if name == "company_overrides":
                c.stream.return_value = []
            elif name == "enriched_companies":
                c.select.return_value.stream.return_value = [old_doc]
            elif name == "enriched_ingredients":
                c.select.return_value.stream.return_value = []
            return c

        fake_db.collection.side_effect = _coll
        batch_mock = mock.MagicMock()
        fake_db.batch.return_value = batch_mock
        stats = data_enrichment.run_enrichment_pipeline(
            fake_db, embed=False,
            raw_companies=[{
                "id": 101, "title": "«Test Cafe»", "legal_name": "ИП Test",
                "region": {"name": "Астана қ.", "slug": "g-astana-kz", "base_slug": "g-astana"},
                "address": "Астана қ., Тұран 10", "certificate_status": "active",
                "certificate": {"expires_at": "2027-12-01"},
            }],
            raw_ingredients=[],
        )
        self.assertEqual(stats["companies_processed"], 1)
        self.assertEqual(stats["archived_stale"], 1)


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

    def test_nearby_bad_params(self):
        import mobile_search
        self.assertEqual(mobile_search.nearby(self.ITEMS, "x", 1, 2)[0], 400)
        self.assertEqual(mobile_search.nearby(self.ITEMS, 43, 76, 999)[0], 400)


if __name__ == '__main__':
    unittest.main()
