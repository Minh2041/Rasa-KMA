import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml

from actions.context_manager import LABELS, FOLLOW, resolve
from actions.question_guard import LIMIT, MISSING, restricted, supported

# Isolate the action layer from Rasa, Ollama and HTTP for offline tests.
with patch.dict(sys.modules, {"rasa_sdk": SimpleNamespace(Action=object),
                              "rasa_sdk.events": SimpleNamespace(SlotSet=lambda k, v: (k, v)),
                              "requests": Mock()}):
    from actions import actions as bot

DOMAIN = yaml.safe_load(Path("domain.yml").read_text(encoding="utf8"))


class Lookup(unittest.TestCase):
    def test_stories_match_rules(self):
        rules = yaml.safe_load(Path("data/rules.yml").read_text(encoding="utf8"))["rules"]
        stories = yaml.safe_load(Path("data/stories.yml").read_text(encoding="utf8"))["stories"]
        self.assertEqual(len(stories), 10)
        for story in stories:
            steps = story["steps"]
            for i in range(0, len(steps), 2):
                self.assertIn(steps[i:i+2], [rule["steps"] for rule in rules])

    def test_catalog(self):
        for key in LABELS:
            self.assertIn("utter_" + key, DOMAIN["responses"])
        for (group, alias), target in FOLLOW.items():
            self.assertFalse(restricted(alias), alias)
            self.assertEqual(resolve(alias, group + "/tong_quan")[1], target)

    def test_dialogues(self):
        for last, phrase, target in [
            ("dao_tao/attt_gioi_thieu", "Ra trường làm gì?", "dao_tao/attt_viec_lam"),
            ("dao_tao/attt_viec_lam", "Thế còn CNTT?", "dao_tao/cntt_viec_lam"),
            ("tuyen_sinh/to_hop", "Chỉ tiêu bao nhiêu?", "tuyen_sinh/chi_tieu"),
            ("hoc_phi/nop_hoc_phi", "Hạn cuối khi nào?", "hoc_phi/han_nop_cham_nop"),
            ("hoc_bong/kkht_dieu_kien", "Có những mức nào?", "hoc_bong/kkht_phan_loai"),
            ("tieng_anh/tong_quan", "Có bảng quy đổi không?", "tieng_anh/bang_quy_doi"),
            ("hoc_vu/huy_rut_hoc_phan", "Cần mẫu đơn nào?", "hoc_vu/huy_rut_hoc_phan"),
            ("khao_thi/phuc_khao", "Dùng mẫu nào?", "giay_to/phuc_khao"),
            ("hoc_vu/bao_luu_tam_nghi", "Sau đó muốn quay lại học thì sao?", "hoc_vu/tiep_tuc_hoc"),
            ("mien_giam/giam_70", "Thế 50% thì sao?", "mien_giam/giam_50"),
            ("clb/kcsc", "Làm sao để tham gia?", "clb/dang_ky_tham_gia")]:
            self.assertEqual(resolve(phrase, "faq_" + last)[1], "faq_" + target)
            self.assertIn("utter_faq_" + target, DOMAIN["responses"])

    def turn(self, text, slots=None, conf=.99, selector=.95, second=.1, faq=True):
        key = "faq_dao_tao/attt_viec_lam"
        msg = {"text": text, "intent": {"name": "faq_dao_tao", "confidence": conf},
               "response_selector": {"faq_dao_tao": {
                   "response": {"intent_response_key": key, "confidence": selector},
                   "ranking": [{"confidence": selector}, {"confidence": second}]}}}
        tracker = SimpleNamespace(latest_message=msg, get_slot=(slots or {}).get)
        dispatcher = Mock()
        with patch.object(bot, "parse_question", return_value=None), patch.object(bot, "ollama_json", return_value={"match": True}), patch.object(
                bot, "call_rag", return_value="Trích dẫn") as rag:
            events = asyncio.run(bot.route(dispatcher, tracker, DOMAIN, faq))
            dispatcher.utter_message.assert_called_once()
            return dispatcher.utter_message.call_args.kwargs, dict(events), rag

    def test_gate(self):
        question = "Ngành ATTT ra trường làm gì?"
        reply, slots, rag = self.turn(question)
        self.assertIn("response", reply)
        rag.assert_not_called()
        for options in [dict(conf=.81), dict(selector=.64), dict(second=.9), dict(faq=False)]:
            self.turn(question, **options)[2].assert_called_once()
        _, slots, rag = self.turn("Thế còn CNTT?", slots)
        self.assertIn("Công nghệ thông tin", rag.call_args.args[0])
        self.assertEqual(slots["last_faq_key"], "faq_dao_tao/cntt_viec_lam")
        self.assertIsNone(self.turn("Tạm biệt", slots)[1]["last_faq_key"])

    def test_clarify(self):
        _, slots, rag = self.turn("Ra trường làm gì?")
        rag.assert_not_called()
        self.assertEqual(self.turn("CNTT", slots)[1]["last_faq_key"], "faq_dao_tao/cntt_viec_lam")

    def test_limits(self):
        for q in ["15 tín bao nhiêu tiền", "1 tín 500k thì 15 tín bao nhiêu?",
                  "Tôi như này có đủ điều kiện không?", "Em 3.5 có được học bổng không?",
                  "Tính giúp mình GPA", "2+2"]:
            for faq in [True, False]:
                reply, _, rag = self.turn(q, faq=faq)
                self.assertEqual(reply["text"], LIMIT, q)
                rag.assert_not_called()
        for q in ["Điều kiện xét học bổng là gì?", "Cách tính GPA?", "1 tín chỉ bao nhiêu tiền?"]:
            self.assertFalse(restricted(q))

    def test_grounding(self):
        self.assertTrue(supported("mẫu 18", ["Dùng mẫu\n18 để phúc khảo"]))
        for flag, sources, expected in [(True, [], None), (False, ["abc"], None),
                                       (True, ["ab", "c"], None), (True, ["abc"], "abc")]:
            bot.requests.post.return_value.json.return_value = {
                "answer": "abc", "answered": flag, "sources": [{"content": x} for x in sources]}
            self.assertEqual(bot.call_rag("query"), expected)

    def test_reparse_after_fallback(self):
        key = "faq_dao_tao/cntt_viec_lam"
        tracker = SimpleNamespace(latest_message={"text": "Thế còn CNTT?",
                                  "intent": {"name": "nlu_fallback"}},
                                  get_slot={"last_faq_key": "faq_dao_tao/attt_viec_lam"}.get)
        bot.requests.post.return_value.json.return_value = {
            "intent": {"name": "faq_dao_tao", "confidence": .97},
            "response_selector": {"faq_dao_tao": {"response": {
                "intent_response_key": key, "confidence": .94}}}}
        dispatcher = Mock()
        with patch.object(bot, "ollama_json", return_value={"match": True}), patch.object(
                bot, "call_rag") as rag:
            events = asyncio.run(bot.ActionKmaRag().run(dispatcher, tracker, DOMAIN))
            rag.assert_not_called()
        self.assertEqual(bot.requests.post.call_args.kwargs["json"]["text"],
                         "Ngành Công nghệ thông tin ra trường làm gì?")
        dispatcher.utter_message.assert_called_once_with(response="utter_" + key)
        self.assertEqual(dict(events)["current_subject"], "cntt")
        self.assertEqual(dict(events)["last_question_type"], "viec_lam")
        self.assertEqual(set(dict(events)), set(DOMAIN["slots"]))

    def test_source_selection(self):
        import io
        import json
        import importlib
        modules = {name: Mock() for name in [
            "raglight", "raglight.integrations", "raglight.integrations.ollama",
            "raglight.integrations.qdrant", "raglight.models", "kma_paths"]}
        modules["raglight.integrations.qdrant"].QdrantVectorStore = Mock
        modules["raglight.models"].Document = SimpleNamespace
        with patch.dict(sys.modules, modules):
            rag = importlib.import_module("rag_kma")
            doc = SimpleNamespace(page_content="Hồ sơ " * 200 + "Mẫu 18.", metadata={})
            rag.vector_store.similarity_search.return_value = [doc]
            for index in [0, 1, -1, 99, True, "0"]:
                data = {"message": {"content": json.dumps({"index": index})}}
                with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())):
                    result = rag.generate_answer("Đơn phúc khảo")
                if type(index) is int and index in [0, 1]:
                    self.assertIn(result.answer, doc.page_content)
                    self.assertEqual(result.sources[0].page_content, result.answer)
                else:
                    self.assertEqual(result.answer, MISSING)
            rag.vector_store.similarity_search.reset_mock()
            self.assertEqual(rag.generate_answer("15 tín bao nhiêu tiền").answer, LIMIT)
            rag.vector_store.similarity_search.assert_not_called()
