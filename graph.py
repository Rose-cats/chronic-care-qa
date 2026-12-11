"""Versioned teaching graph and parameterized Neo4j adapter."""
import argparse
import csv
import json
import os
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
DATASET = "chronic-v1"
LABEL_DOSAGE = "相关用法用量"
RELATIONS = {
    "可表现为": "HAS_SYMPTOM", "评估指标": "ASSESSED_BY",
    "相关并发症": "HAS_COMPLICATION", "涉及药物": "ASSOCIATED_DRUG",
    "可能不良反应": "HAS_ADVERSE_EFFECT", "说明书禁忌": "CONTRAINDICATED_IN",
    "摄入需关注": "LIMIT_INTAKE", "相关风险因素": "HAS_RISK_FACTOR",
    "日常管理措施": "MANAGED_BY", "预防措施": "PREVENTED_BY",
    LABEL_DOSAGE: "HAS_LABEL_DOSAGE",
}
QUERY = """
MATCH (h:ChronicEntity {dataset:$dataset})-[r]->(t:ChronicEntity {dataset:$dataset})
WHERE h.id IN $ids OR t.id IN $ids
RETURN h.id AS head, r.label AS relation, t.id AS tail, r.evidence AS evidence
ORDER BY head, evidence, tail
"""
SNAPSHOT_QUERY = """
MATCH (h:ChronicEntity {dataset:$dataset})
OPTIONAL MATCH (h)-[r]->(t:ChronicEntity {dataset:$dataset})
RETURN h{.id, .name, .kind, .aliases} AS entity,
       CASE WHEN r IS NULL THEN null ELSE
           {head:h.id, relation:r.label, tail:t.id, evidence:r.evidence}
       END AS edge
ORDER BY h.id, r.evidence, t.id
"""


def tsv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


class KnowledgeGraph:
    def __init__(self):
        self.entities = {row["id"]: row for row in tsv("entities.tsv")}
        self.edges = tsv("edges.tsv")
        self.documents = {row["id"]: row for row in tsv("evidence.tsv")}
        sources = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
        for row in self.documents.values():
            row["source_name"], row["url"] = sources[row["source"]]
        if os.getenv("CLINIC_PDF"):
            from pdf_corpus import read_pdf
            for key, content in read_pdf(os.environ["CLINIC_PDF"], self.documents).items():
                self.documents[key]["text"] = content
        for edge in self.edges:
            if (edge["head"] not in self.entities or edge["tail"] not in self.entities
                    or edge["evidence"] not in self.documents or edge["relation"] not in RELATIONS):
                raise ValueError(f"无效三元组：{edge}")
        self.driver = None
        if os.getenv("NEO4J_URI"):
            from neo4j import GraphDatabase
            self.driver = GraphDatabase.driver(
                os.environ["NEO4J_URI"],
                auth=(os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
                connection_timeout=5, max_transaction_retry_time=1,
            )

    @property
    def mode(self):
        return "Neo4j" if self.driver else "本地图谱"

    def query(self, ids):
        if not ids:
            return []
        if self.driver:
            rows, _, _ = self.driver.execute_query(
                QUERY, dataset=DATASET, ids=list(ids), routing_="r",
                database_=os.getenv("NEO4J_DATABASE", "neo4j"),
            )
            return [row.data() for row in rows]
        return [edge for edge in self.edges if ids.intersection((edge["head"], edge["tail"]))]

    def snapshot(self):
        entities = self.entities
        edges = self.edges
        if self.driver:
            rows, _, _ = self.driver.execute_query(
                SNAPSHOT_QUERY, dataset=DATASET, routing_="r",
                database_=os.getenv("NEO4J_DATABASE", "neo4j"),
            )
            entities = {}
            edges = []
            for row in rows:
                entity = row["entity"]
                entities[entity["id"]] = entity
                if row["edge"] is not None:
                    edges.append(row["edge"])
        return {
            "mode": self.mode,
            "entities": list(entities.values()),
            "edges": edges,
            "documents": self.documents,
        }

    def import_data(self):
        if not self.driver:
            raise RuntimeError("请先配置 NEO4J_URI 和 NEO4J_PASSWORD")
        db = os.getenv("NEO4J_DATABASE", "neo4j")
        self.driver.execute_query(
            "CREATE CONSTRAINT chronic_entity_unique IF NOT EXISTS "
            "FOR (n:ChronicEntity) REQUIRE (n.dataset, n.id) IS UNIQUE", database_=db,
        )
        with self.driver.session(database=db) as session:
            session.execute_write(self._replace_snapshot)

    def _replace_snapshot(self, tx):
        tx.run("MATCH (n:ChronicEntity {dataset:$dataset}) DETACH DELETE n", dataset=DATASET).consume()
        tx.run(
            "UNWIND $rows AS row CREATE (:ChronicEntity {dataset:$dataset, "
            "id:row.id, name:row.name, kind:row.kind, aliases:row.aliases})",
            rows=list(self.entities.values()), dataset=DATASET,
        ).consume()
        for label, relation in RELATIONS.items():
            rows = [edge for edge in self.edges if edge["relation"] == label]
            # Relationship types come exclusively from the fixed schema above.
            tx.run(
                "UNWIND $rows AS row MATCH (h:ChronicEntity {dataset:$dataset,id:row.head}), "
                "(t:ChronicEntity {dataset:$dataset,id:row.tail}) "
                f"MERGE (h)-[:{relation} {{label:row.relation,evidence:row.evidence}}]->(t)",
                rows=rows, dataset=DATASET,
            ).consume()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="导入慢病知识图谱")
    parser.add_argument("--env-file", action="store_true", help="从项目 .env 读取 Neo4j 配置")
    args = parser.parse_args()
    if args.env_file:
        from config import load_env

        try:
            load_env(("NEO4J_URI", "NEO4J_PASSWORD"))
        except ValueError as exc:
            parser.error(str(exc))
    graph = KnowledgeGraph()
    try:
        graph.import_data()
        print(f"导入完成：{len(graph.entities)} 个节点，{len(graph.edges)} 条关系")
    finally:
        if graph.driver:
            graph.driver.close()
