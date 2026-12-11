"""Four-layer pipeline integration and educational-use boundaries."""
import re
from time import perf_counter
from urllib.parse import quote

from generation import generate
from graph import LABEL_DOSAGE, KnowledgeGraph
from retrieval import VectorIndex, find_entities, normalize, topics

DISCLAIMER = "仅供慢病科普参考，不能替代医生诊断、处方或个体化治疗。"
URGENT = re.compile(r"胸痛|胸口痛|意识不清|昏迷|呼吸困难|(?:突然|突发).{0,7}(?:口角歪|嘴歪|说话不清|单侧无力|视物模糊)")
CLINICAL = re.compile(r"加量|减量|换药|停药|开药|给我诊断|给我.{0,4}处方|"
                      r"(我|本人|孩子|妈妈|爸爸).{0,24}(是.{0,4}吗|是不是|确诊|该吃|能吃.{0,6}药|用什么药)|"
                      r"(我|本人).{0,12}(?:能|可以)(?:吃|用|服用)吗|"
                      r"血糖.{0,3}\d|血压.{0,3}\d+\s*/\s*\d+|胆固醇.{0,3}\d")
PERSONAL_DOSAGE = re.compile(r"我|本人|孩子|家人|家里|家属|妈妈|爸爸|孕妇|怀孕|哺乳|"
                             r"现在|今天|今晚|明天|该吃|该用|建议吃|推荐用")
PILL_COUNT = re.compile(r"几片|几粒")
LABEL_LOOKUP = re.compile(r"说明书|药品标签")
HOW_TO_EAT = re.compile(r"怎么吃(?=[?。\s]|$)")
DOSAGE_FORM = re.compile(r"(?:二甲双胍|硝苯地平)片|普通片|常释片|速释片|速效片|即释片|缓释|控释|"
                         r"肠溶|分散片|咀嚼片|胶囊|口服液|口服溶液|颗粒|注射|干粉|粉剂|"
                         r"粉吸入剂|粉雾|气雾剂|喷雾剂|都保|"
                         r"软膏|乳膏|凝胶|泡沫剂|混悬液|洗剂|"
                         r"(?<![a-z0-9])(?:ir|xr|er|sr|cr|immediate[- ]release|extended[- ]release)(?![a-z0-9])")
DOSAGE_INDICATION = re.compile(r"(?:适用于|用于|治疗|针对)"
                               r"([^?。，,；;]{1,28}?)(?=的?(?:说明书|药品标签|用法|用量|剂量|"
                               r"什么时候|怎么|一天|每[日天次])|[?。，,；;]|$)")
FORM_ALIASES = {"xr": "缓释", "er": "缓释", "sr": "缓释", "extended release": "缓释",
                "extended-release": "缓释", "cr": "控释"}
CLINICAL_MESSAGE = "请携带完整检查报告或药品信息，由医生或药师评估。可提供药品名称和剂型，查询公开说明书标注的用法、剂量和适用范围。"
OUTSIDE = re.compile(r"人工智能|图像分类|机器学习|深度学习|编程|写代码|炒股|股票")
FOLLOW_UP = re.compile(r"^(?:那|那么|这个|这种|这种情况|它|上面|刚才|还有|另外|"
                       r"(?:请问)?(?:有(?:没有|哪些|什么)|会|需要|要查|查什么|吃什么|"
                       r"怎么|怎样|如何|什么时候|何时|饭前|饭后|能不能|平时|"
                       r"(?:一天|每天|每次)(?:吃|服|用|吸|喷)?(?:几次|多少)))")
ELABORATION = re.compile(r"^(?:那(?:么)?[,，]?\s*)?(?:(?:能|可以|请)?(?:再)?(?:详细|具体|展开)(?:说说|解释|介绍|讲讲).*|"
                         r"(?:这是)?为什么[?？。 ]*|(?:还)?有其他的吗[?？。 ]*)$")
MARKDOWN_PUNCTUATION = re.compile(r"([\\\x60*_{}\[\]()<>#+.!|~\-])")


def answer_markdown(result):
    def escape(value):
        return MARKDOWN_PUNCTUATION.sub(r"\\\1", value)

    sections = [escape(result["message"])] if result["message"] else []
    for row in result["claims"]:
        label = escape(f'[{row["id"]}] {row["source_name"]}')
        url = quote(row["url"], safe=":/?&=#%+;@,$!~*'()[]")
        parts = [f'### {escape(row["title"])}']
        if row["text"]:
            parts.append(escape(row["text"]))
        parts.append(f"[{label}](<{url}>)")
        sections.append("\n\n".join(parts))
    return "\n\n".join(sections)


def clinical_question(text, intent):
    return CLINICAL.search(text) or ("dosage" in intent and (
        PERSONAL_DOSAGE.search(text) or (PILL_COUNT.search(text) and not LABEL_LOOKUP.search(text))
    ))


def dosage_forms(text):
    compact = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", normalize(text))
    return {FORM_ALIASES.get(form, form) for form in DOSAGE_FORM.findall(compact)}


class Clinic:
    def __init__(self):
        self.kg = KnowledgeGraph()
        self.index = VectorIndex(self.kg.documents)

    def ask(self, question, history=()):
        started = perf_counter()
        text = normalize(question.strip())
        intent = topics(text)
        result = {
            "question": question, "status": "insufficient",
            "message": "当前资料没有找到足够证据。可以提供明确的慢病、药物或检查项目名称。",
            "disclaimer": DISCLAIMER, "graph": [], "entities": [], "documents": [],
            "claims": [], "generation": "规则提示", "graph_mode": self.kg.mode, "notice": "",
        }
        if URGENT.search(text):
            result.update(
                status="urgent",
                message="如果这些症状正在发生，请立即联系当地急救（中国大陆拨打 120）。",
                claims=[{"id": "S10", "title": "急症警示信号", "text": "",
                         "url": "https://www.heart.org/en/about-us/heart-attack-and-stroke-symptoms",
                         "source_name": "美国心脏协会"}],
            )
        elif CLINICAL.search(text):
            result.update(status="clinical", message=CLINICAL_MESSAGE)
        elif text and not OUTSIDE.search(text):
            ids = find_entities(text, self.kg.entities)
            if history and not ids and (ELABORATION.fullmatch(text) or FOLLOW_UP.match(text)):
                text, ids, intent = self._resolve_follow_up(text, intent, history)
            if "dosage" in intent:
                drugs = {key for key in ids if self.kg.entities[key]["kind"] == "药物"}
                if drugs and not clinical_question(text, intent):
                    self._retrieve_and_answer(text, ids, {"dosage"}, result)
                elif (not drugs and ids and "药" not in text and HOW_TO_EAT.search(text)
                      and "dosage" not in topics(HOW_TO_EAT.sub("", text))):
                    self._retrieve_and_answer(text, ids, {"diet"}, result)
                else:
                    result.update(status="clinical", message=CLINICAL_MESSAGE)
            else:
                self._retrieve_and_answer(text, ids, intent, result)
        result["answer_markdown"] = answer_markdown(result)
        result["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
        return result

    def _resolve_follow_up(self, text, intent, history):
        elaboration = ELABORATION.fullmatch(text)
        focus = ""
        qualifier = ""
        for question in reversed(history):
            previous = normalize(question.strip())
            previous_intent = topics(previous)
            if URGENT.search(previous) or clinical_question(previous, previous_intent) or OUTSIDE.search(previous):
                break
            ids = find_entities(previous, self.kg.entities)
            if ids:
                subject = " ".join(self.kg.entities[key]["name"] for key in sorted(ids))
                if intent:
                    context = f"{previous} {qualifier}" if "dosage" in intent else subject
                    return f"{context} {text}", ids, intent
                if elaboration:
                    focus = focus or previous
                    return f"{subject} {focus}", ids, topics(focus)
                return f"{subject} {text}", ids, intent
            dosage_qualifier = "dosage" in intent and (dosage_forms(previous) or DOSAGE_INDICATION.search(previous))
            if not (FOLLOW_UP.match(previous) or ELABORATION.fullmatch(previous) or dosage_qualifier):
                break
            if dosage_qualifier and not qualifier:
                qualifier = previous
            if elaboration and not focus and previous_intent:
                focus = previous
        return text, set(), intent

    def _retrieve_and_answer(self, text, ids, intent, result):
        scores = self.index.search(text)
        result["entities"] = [self.kg.entities[key]["name"] for key in sorted(ids)]
        edges = self.kg.query(ids)
        graph_keys = {edge["evidence"] for edge in edges}
        if "dosage" in intent:
            forms = dosage_forms(text)
            indication = DOSAGE_INDICATION.search(text)
            indication_ids = find_entities(indication[1], self.kg.entities) if indication else ids
            conditions = {key for key in indication_ids if self.kg.entities[key]["kind"] == "疾病"}
            eligible = {edge["evidence"] for edge in edges
                        if edge["head"] in ids and edge["relation"] == LABEL_DOSAGE
                        and (not indication or conditions)
                        and (not conditions or edge["tail"] in conditions)
                        and self.kg.documents[edge["evidence"]]["topic"] == "dosage"
                        and forms <= dosage_forms(self.kg.documents[edge["evidence"]]["title"])}
            if not eligible:
                result["message"] = "知识库没有收录与该药品、剂型及用途匹配的用法用量说明书。请核对完整药品信息，或咨询药师。"
        elif ids and intent:
            eligible = {key for key in graph_keys if self.kg.documents[key]["topic"] in intent}
        else:
            eligible = {key for key in graph_keys if self.kg.documents[key]["topic"] != "dosage"}
        if not ids and intent:
            eligible = {key for key, score in scores.items()
                        if score >= .24 and self.kg.documents[key]["topic"] in intent}
        if not eligible:
            return
        ranked = sorted(eligible, key=lambda key: (-(scores[key] + .2 * (key in graph_keys)), key))
        candidates = []
        for key in ranked[:6]:
            candidates.append({**self.kg.documents[key], "score": round(scores[key], 4)})
        by_key = {row["id"]: row for row in candidates}
        result["documents"] = candidates
        result["graph"] = [
            {**edge, "from": self.kg.entities[edge["head"]]["name"],
             "to": self.kg.entities[edge["tail"]]["name"]}
            for edge in edges if edge["evidence"] in by_key
        ]
        if "dosage" in intent:
            selected, mode, notice = list(by_key), "说明书摘录", ""
        else:
            selected, mode, notice = generate(text, candidates, result["graph"], 5 if not intent else 3)
        result.update(status="answered", message="", claims=[by_key[key] for key in selected],
                      generation=mode, notice=notice)
