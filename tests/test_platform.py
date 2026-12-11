import unittest

from clinic import Clinic
from generation import validate_selection


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clinic = Clinic()

    def test_two_channels_and_citations(self):
        answer = self.clinic.ask("糖尿病要查哪些指标？")
        self.assertEqual(answer["status"], "answered")
        self.assertIn("空腹血糖", str(answer["graph"]))
        self.assertEqual(answer["documents"][0]["id"], "D02")
        self.assertTrue(answer["claims"][0]["id"])

    def test_drug_and_synonym(self):
        self.assertEqual(self.clinic.ask("二甲双胍会拉肚子吗")["documents"][0]["id"], "D04")
        self.assertEqual(self.clinic.ask("LDL偏高有什么含义")["documents"][0]["id"], "L01")

    def test_medlineplus_expansion_is_linked_to_source_evidence(self):
        graph = self.clinic.kg
        diseases = {key for key, row in graph.entities.items()
                    if key.startswith("mp_") and row["kind"] == "疾病"}
        self.assertGreaterEqual(len(diseases), 30)
        for key in diseases:
            with self.subTest(disease=graph.entities[key]["name"]):
                outgoing = [edge for edge in graph.edges if edge["head"] == key]
                documents = [graph.documents[edge["evidence"]] for edge in outgoing]
                self.assertGreaterEqual(len({row["topic"] for row in documents}), 2)
                self.assertTrue(all(row["url"].startswith("https://medlineplus.gov/") for row in documents))

    def test_medlineplus_expansion_answers_with_relevant_graph_edges(self):
        for question, target in [
            ("帕金森有什么症状？", "运动迟缓"),
            ("青光眼要做哪些检查？", "视野检查"),
            ("克罗恩病有哪些并发症？", "肠梗阻"),
            ("乳糜泻饮食要注意什么？", "麸质"),
            ("睡眠呼吸暂停有哪些检查？", "睡眠监测"),
            ("1型糖尿病有哪些药物？", "胰岛素"),
        ]:
            with self.subTest(question=question):
                answer = self.clinic.ask(question)
                self.assertEqual(answer["status"], "answered")
                self.assertIn(target, {edge["to"] for edge in answer["graph"]})
                self.assertTrue(all(row["url"].startswith("https://medlineplus.gov/") for row in answer["claims"]))

    def test_conversation_resolves_follow_ups_against_the_latest_subject(self):
        history = ["高血压怎么测？", "糖尿病有什么症状？"]
        question = "那要查哪些指标？"
        answer = self.clinic.ask(question, history)
        self.assertEqual(answer["question"], question)
        self.assertEqual(answer["entities"], ["2型糖尿病"])
        self.assertEqual(answer["documents"][0]["id"], "D02")
        detail = self.clinic.ask("能详细说说吗？", [*history, question])
        self.assertEqual(detail["documents"][0]["id"], "D02")

    def test_short_drug_follow_up_and_explicit_topic_change(self):
        history = ["二甲双胍是做什么的？"]
        follow_up = self.clinic.ask("有什么副作用？", history)
        self.assertEqual(follow_up["documents"][0]["id"], "D04")
        switch = self.clinic.ask("高血压有什么症状？", history)
        self.assertEqual(switch["documents"][0]["id"], "H01")
        self.assertEqual(self.clinic.ask("那我能吃吗？", history)["status"], "clinical")
        self.assertEqual(self.clinic.ask("肺炎有什么症状？", history)["status"], "insufficient")

    def test_answer_includes_markdown_with_sources(self):
        answer = self.clinic.ask("糖尿病要查哪些指标？")
        source = answer["claims"][0]
        self.assertIn(f'### {source["title"]}', answer["answer_markdown"])
        self.assertIn(f'[\\[{source["id"]}\\] {source["source_name"]}](<{source["url"]}>)',
                      answer["answer_markdown"])

    def test_expanded_topics_retrieve_matching_disease_and_intent(self):
        for question, expected_topic in [
            ("哮喘怎么控制？", "management"),
            ("慢阻肺怎么预防？", "prevention"),
            ("慢性肾病饮食怎么调理？", "diet"),
            ("痛风用什么药？", "drug"),
            ("骨质疏松要做什么检查？", "test"),
            ("甲减怎么控制？", "management"),
            ("冠心病有哪些检查？", "test"),
            ("慢性心力衰竭饮食怎么安排？", "diet"),
            ("房颤怎么控制？", "management"),
            ("慢性乙肝怎么预防？", "prevention"),
            ("胃食管反流用什么药？", "drug"),
            ("类风湿关节炎要做哪些检查？", "test"),
            ("银屑病怎么控制？", "management"),
            ("肥胖症饮食怎么安排？", "diet"),
        ]:
            with self.subTest(question=question):
                answer = self.clinic.ask(question)
                self.assertEqual(answer["status"], "answered")
                self.assertEqual({row["topic"] for row in answer["claims"]}, {expected_topic})
                self.assertTrue(all(row["url"].startswith("https://") for row in answer["claims"]))

    def test_label_lookup_uses_a_named_drug_and_dialogue_context(self):
        answers = [
            self.clinic.ask("二甲双胍缓释片说明书上的成人起始剂量是多少？"),
            self.clinic.ask("那什么时候吃？", ["二甲双胍缓释片是什么药？"]),
            self.clinic.ask("阿仑膦酸钠说明书上怎么服用？"),
            self.clinic.ask("一天几次？", ["二甲双胍缓释片是什么药？"]),
        ]
        for answer, product in zip(answers, ["二甲双胍", "二甲双胍", "阿仑膦酸钠", "二甲双胍"]):
            with self.subTest(question=answer["question"]):
                self.assertEqual(answer["status"], "answered")
                self.assertEqual({row["topic"] for row in answer["claims"]}, {"dosage"})
                self.assertTrue(all(product in row["title"] for row in answer["claims"]))
                self.assertTrue(all("dailymed.nlm.nih.gov" in row["url"] for row in answer["claims"]))

    def test_personal_and_unspecified_dosing_do_not_return_label_amounts(self):
        for question, history in [
            ("二甲双胍缓释片说明书有剂量，我该吃多少？", []),
            ("家里老人今晚二甲双胍缓释片服用多少？", []),
            ("那我该吃多少？", ["二甲双胍缓释片有什么用途？"]),
            ("痛风的药一天吃多少？", []),
        ]:
            with self.subTest(question=question):
                answer = self.clinic.ask(question, history)
                self.assertEqual(answer["status"], "clinical")
                self.assertFalse(answer["claims"])
        overview = self.clinic.ask("介绍一下二甲双胍缓释片")
        self.assertEqual(overview["status"], "answered")
        self.assertTrue(all(row["topic"] != "dosage" for row in overview["claims"]))

    def test_formulations_and_the_meaning_of_how_to_eat(self):
        diet = self.clinic.ask("痛风怎么吃？")
        self.assertEqual({row["topic"] for row in diet["claims"]}, {"diet"})
        medication = self.clinic.ask("别嘌醇怎么吃？")
        self.assertEqual([row["id"] for row in medication["claims"]], ["G05"])
        for question in ["二甲双胍肠溶片的说明书剂量？", "硝苯地平普通片什么时候吃？",
                         "布地奈德福莫特罗粉雾剂怎么吸入？", "噻托溴铵用于哮喘的说明书剂量？",
                         "二甲双胍片成人说明书剂量？", "二甲双胍 IR 的说明书剂量？",
                         "达格列净治疗心力衰竭的说明书剂量？",
                         "二甲双胍治疗1型糖尿病时说明书剂量多少？"]:
            with self.subTest(question=question):
                answer = self.clinic.ask(question)
                self.assertEqual(answer["status"], "insufficient")
                self.assertFalse(answer["claims"])
        follow_up = self.clinic.ask("那什么时候吃？", ["硝苯地平是什么药？", "那普通片呢？"])
        self.assertEqual(follow_up["status"], "insufficient")
        self.assertFalse(follow_up["claims"])

    def test_boundaries(self):
        for question, status in [
            ("火星上有哪些大城市", "insufficient"),
            ("高血压怎样做人工智能图像分类？", "insufficient"),
            ("我现在胸痛出冷汗", "urgent"),
            ("二甲双胍每次吃几片", "clinical"),
            ("我的空腹血糖 7.2，是糖尿病吗", "clinical"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.clinic.ask(question)["status"], status)

    def test_model_can_only_pick_known_evidence(self):
        self.assertEqual(validate_selection('{"evidence":["D01","D01"]}', {"D01"}), ["D01"])
        with self.assertRaises(ValueError):
            validate_selection('{"evidence":["invented"]}', {"D01"})
