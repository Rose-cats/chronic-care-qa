"""Sparse character n-gram TF-IDF index and entity/topic routing."""
from collections import Counter
from math import log, sqrt
import re
import unicodedata

TOPICS = {
    "contra": "禁忌|禁用|肾功能不全|不能用",
    "adverse": "副作用|不良反应|拉肚子|腹泻|恶心|水肿|脚踝肿|脚肿",
    "test": "测量|监测|检查|检验|指标|偏高|怎么测|要查|验血|化验|查什么|怎么查|看哪",
    "diet": "吃什么(?!药)|饮食|忌口|甜饮料|能吃(?!什么药|药)|食物|少盐|DASH|控盐|限盐|喝什么|怎么吃饭|食谱",
    "complication": "并发症|危害|伤肾|伤害|影响肾",
    "risk": "风险因素|高危|家族史|遗传",
    "symptom": "症状|表现|没感觉|头晕|尿多|多饮多尿|尿频|视物模糊",
    "drug": "用途|药物|哪些药|什么药|哪种药|啥药|用药选择|怎么治疗|如何治疗|降脂",
    "dosage": "剂量|用量|用法|几片|几粒|几毫克|几微克|几喷|几吸|"
              "(?:吃|服|用|吸|喷)多少|多少(?:毫克|微克)|每次多少|一天几次|每天几次|"
              "(?:什么时候|何时|几点)(?:可以|应当)?(?:吃|服|用|吸|喷)|怎么(?:服用|口服|吸入|用药|吃药)|"
              "怎么吃(?=[?？。\\s]|$)|怎么用(?=[?？。\\s]|$)|饭前|饭后|随餐|空腹服用",
    "management": "怎么控制|如何控制|怎样控制|怎么管理|日常管理|日常护理|康复|随访|复查|"
                  "(?<!饮食怎么)(?<!饮食)(?:调理|调养)",
    "prevention": "怎么预防|如何预防|预防|防止复发|减少发作|避免发作|降低发病风险",
}
PRIMARY_TYPES = {"疾病", "药物", "检验指标", "症状", "并发症", "饮食因素", "高危因素", "管理措施"}
OTHER_DIABETES = re.compile(r"(?:[1一i]\s*型|妊娠(?:期)?|新生儿)\s*糖尿病")


def normalize(value):
    return unicodedata.normalize("NFKC", value).casefold()


def find_entities(question, entities):
    matches = []
    for key, entity in entities.items():
        if entity["kind"] not in PRIMARY_TYPES:
            continue
        aliases = [entity["name"], *entity["aliases"].split("|")]
        candidate = OTHER_DIABETES.sub(lambda match: " " * len(match[0]), question) if key == "t2" else question
        for alias in filter(None, aliases):
            token = normalize(alias)
            pattern = (
                rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])"
                if token.isascii() else re.escape(token)
            )
            matches.extend((hit.start(), hit.end(), key) for hit in re.finditer(pattern, candidate))
    # Prefer the longest match so 高血压 does not also match 血压.
    chosen = []
    for start, end, key in sorted(matches, key=lambda item: (item[0], -item[1])):
        if not any(start < last and first < end for first, last, _ in chosen):
            chosen.append((start, end, key))
    return {key for _, _, key in chosen}


def terms(text):
    tokens = re.findall(r"[a-z0-9-]+|[\u3400-\u9fff]+", normalize(text))
    result = Counter()
    for token in tokens:
        if token.isascii():
            result[token] += 1
        else:
            result.update(token[index:index + size]
                          for size in (1, 2, 3)
                          for index in range(len(token) + 1 - size))
    return result


class VectorIndex:
    def __init__(self, docs):
        counts = {key: terms(f'{row["title"]} {row["text"]} {row["keywords"]}')
                  for key, row in docs.items()}
        frequencies = Counter(term for vector in counts.values() for term in vector)
        self.idf = {term: 1 + log((1 + len(docs)) / (1 + count))
                    for term, count in frequencies.items()}
        self.vectors = {key: self._unit(vector) for key, vector in counts.items()}

    def _unit(self, counts):
        weighted = {term: (1 + log(count)) * self.idf[term]
                    for term, count in counts.items() if term in self.idf}
        norm = sqrt(sum(value ** 2 for value in weighted.values())) or 1
        return {term: value / norm for term, value in weighted.items()}

    def search(self, question):
        query = self._unit(terms(question))
        return {key: sum(value * vector.get(term, 0) for term, value in query.items())
                for key, vector in self.vectors.items()}


def topics(question):
    return {topic for topic, pattern in TOPICS.items() if re.search(pattern, question, re.I)}
