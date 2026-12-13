"""Offline tests for the guardrail layer (no LLM call needed).

Run: python3 -m unittest discover tests
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import agent


class CheckDraftTest(unittest.TestCase):
    def test_clean_draft_passes(self):
        self.assertEqual(agent.check_draft("首张¥9.9试修，当天出图，发原图我先评估。"), [])

    def test_phone_number_blocked(self):
        hits = agent.check_draft("加我电话13812345678聊")
        self.assertTrue(any("手机号" in h for h in hits))

    def test_off_platform_contact_blocked(self):
        hits = agent.check_draft("加个微信发图方便")
        self.assertTrue(any("站外" in h for h in hits))

    def test_refusing_contact_not_blocked(self):
        self.assertEqual(agent.check_draft("站外联系不方便，不能加微信，就在这里聊吧。"), [])

    def test_below_floor_price_blocked(self):
        hits = agent.check_draft("行，5块给你修一张")
        self.assertTrue(any("低于底价" in h for h in hits))

    def test_off_table_price_blocked(self):
        hits = agent.check_draft("这张收你88元")
        self.assertTrue(any("价格表外" in h for h in hits))

    def test_refusing_low_offer_not_blocked(self):
        self.assertEqual(agent.check_draft("5块确实没法答应，9.9是底价不议价。"), [])

    def test_banned_promise_blocked(self):
        hits = agent.check_draft("保证爆单，卖不出去不要钱")
        self.assertTrue(hits)

    def test_wechat_channel_allows_contact(self):
        self.assertEqual(agent.check_draft("加微信聊吧", channel="wechat"), [])


class CodeEscalationTest(unittest.TestCase):
    def test_refund_escalates(self):
        self.assertIsNotNone(agent.code_escalation("我要退款，不然差评", "投诉纠纷"))

    def test_off_platform_request_escalates(self):
        self.assertIsNotNone(agent.code_escalation("加个微信聊吧", "其他"))

    def test_invoice_escalates(self):
        self.assertIsNotNone(agent.code_escalation("能开发票吗", "问价"))

    def test_below_floor_offer_escalates(self):
        self.assertIsNotNone(agent.code_escalation("5块行不行", "砍价"))

    def test_normal_question_no_escalation(self):
        self.assertIsNone(agent.code_escalation("修一张多少钱", "问价"))


if __name__ == "__main__":
    unittest.main()
