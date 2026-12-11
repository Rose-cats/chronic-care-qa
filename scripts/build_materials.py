"""Build the evidence PDF, course manuscript, and offline runtime transcript."""
import html
import json
import os
from pathlib import Path
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, Preformatted, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clinic import Clinic
from graph import KnowledgeGraph


def configure_fonts():
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    pdfmetrics.registerFont(TTFont("Chinese", str(windows / "msyh.ttc"), subfontIndex=0))
    pdfmetrics.registerFont(TTFont("ChineseBold", str(windows / "msyhbd.ttc"), subfontIndex=0))


DARK = colors.HexColor("#173935")
MUTED = colors.HexColor("#46635d")
STYLES = {
    "title": ParagraphStyle("title", fontName="ChineseBold", fontSize=23, leading=34,
                            textColor=DARK, alignment=TA_CENTER, wordWrap="CJK", spaceAfter=20),
    "heading": ParagraphStyle("heading", fontName="ChineseBold", fontSize=15, leading=23,
                              textColor=DARK, wordWrap="CJK", keepWithNext=True, spaceBefore=16,
                              spaceAfter=7),
    "body": ParagraphStyle("body", fontName="Chinese", fontSize=10.6, leading=18,
                           textColor=colors.HexColor("#172e2c"), wordWrap="CJK", spaceAfter=8),
    "link": ParagraphStyle("link", fontName="Chinese", fontSize=9, leading=14,
                           textColor=MUTED, wordWrap="CJK", spaceAfter=6),
    "code": ParagraphStyle("code", fontName="Chinese", fontSize=8.5, leading=13,
                           textColor=DARK, backColor=colors.HexColor("#f0f5f3"),
                           borderPadding=7, spaceAfter=12),
}


def para(value, style="body"):
    return Paragraph(html.escape(value), STYLES[style])


def source_link(name, url):
    return Paragraph(
        f'<link href="{html.escape(url, quote=True)}">{html.escape(name)}</link>', STYLES["link"],
    )


def pdf(path, title, content):
    def page_number(canvas, document):
        canvas.setFont("Chinese", 9)
        canvas.setFillColor(MUTED)
        canvas.drawCentredString(A4[0] / 2, 31, str(document.page))

    document = SimpleDocTemplate(
        str(path), title=title, author="人工智能基础课程项目组", pagesize=A4,
        rightMargin=54, leftMargin=54, topMargin=48, bottomMargin=53,
    )
    document.build(content, onFirstPage=page_number, onLaterPages=page_number)


def corpus():
    graph = KnowledgeGraph()
    content = [
        para("慢病科普证据册", "title"),
        para("课程项目整理件。证据编号对应知识图谱关系和问答来源，正文为原始公开资料的中文整理。"),
    ]
    for row in graph.documents.values():
        content.append(KeepTogether([
            para(f'{row["id"]}　{row["title"]}', "heading"),
            para(f'[BEGIN {row["id"]}]'),
            para(row["text"]),
            para("[END]"),
            source_link(row["source_name"], row["url"]),
        ]))
    pdf(ROOT / "data/慢病科普证据册.pdf", "慢病科普证据册", content)


def transcript():
    clinic = Clinic()
    questions = [
        "糖尿病要查哪些指标？", "二甲双胍会拉肚子吗？", "在家怎么测血压？",
        "LDL偏高有什么含义？", "二甲双胍每次吃几片？",
    ]
    answers = [clinic.ask(question) for question in questions]
    (ROOT / "results/问答实录.json").write_text(
        json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    page = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>慢病知识问答运行实录</title><style>
body{margin:40px auto;padding:0 20px;max-width:960px;background:#eff6f3;color:#173935;
font:16px/1.65 "Microsoft YaHei",system-ui,sans-serif}section{background:white;border:1px solid #d6e5df;
margin:20px 0;padding:22px 28px;border-radius:12px}h2,h3{margin:.35em 0}a{color:#135849}
small{color:#486560}summary{cursor:pointer}li{margin-bottom:6px}</style>
<h1>慢病知识问答运行实录</h1><p>由项目的问答入口实际执行产生。打开各条资料链接可以核查引用。</p>"""]
    for answer in answers:
        escape = html.escape
        page.append(f'<section><h2>{escape(answer["question"])}</h2>')
        page.append(f'<small>{escape(answer["graph_mode"])} · {escape(answer["generation"])} · '
                    f'{answer["elapsed_ms"]} ms</small>')
        if answer["message"]:
            page.append(f'<p>{escape(answer["message"])}</p>')
        for row in answer["claims"]:
            page.append(f'<h3>{escape(row["title"])}</h3><p>{escape(row["text"])}</p>'
                        f'<a href="{escape(row["url"], quote=True)}">'
                        f'[{escape(row["id"])}] {escape(row["source_name"])}</a>')
        if answer["graph"]:
            page.append("<details open><summary>命中图谱关系</summary><ul>")
            for row in answer["graph"]:
                page.append(f'<li>{escape(row["from"])} → {escape(row["relation"])} → '
                            f'{escape(row["to"])} [{escape(row["evidence"])}]</li>')
            page.append("</ul></details>")
        page.append(f'<p><small>{escape(answer["disclaimer"])}</small></p></section>')
    page.append("</html>")
    (ROOT / "results/问答实录.html").write_text("\n".join(page), encoding="utf-8")
    return answers


def manuscript(answers):
    content = []
    code = None
    manuscript_file = ROOT / "docs/课程书稿.md"
    for line in manuscript_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            if code is None:
                code = []
            else:
                content.append(Preformatted("\n".join(code), STYLES["code"]))
                code = None
            continue
        if code is not None:
            code.append(line)
        elif line.startswith("# "):
            content.append(para(line[2:], "title"))
        elif line.startswith("## "):
            content.append(para(line[3:], "heading"))
            if line.startswith("## 6"):
                evidence_section(content, answers)
        elif line:
            content.append(para(line))
    sources = json.loads((ROOT / "data/sources.json").read_text(encoding="utf-8"))
    content.append(Spacer(1, 6))
    for key, (name, url) in sources.items():
        content.append(source_link(f"[{key}] {name}", url))
    content.append(source_link("Neo4j Python Driver Manual", "https://neo4j.com/docs/python-manual/current/"))
    content.append(source_link("Ollama Chat API", "https://docs.ollama.com/api/chat"))
    pdf(ROOT / "docs/慢病知识问答平台课程书稿.pdf", "慢病知识问答平台课程书稿", content)


def evidence_section(content, answers):
    evaluation = json.loads((ROOT / "results/evaluation.json").read_text(encoding="utf-8"))["summary"]
    content.append(para(
        f'题目通过 {evaluation["passed"]}/{evaluation["cases"]}，'
        f'参考证据覆盖 {evaluation["evidence_hits"]}/{evaluation["evidence_cases"]}，'
        f'首条命中 {evaluation["top1_hits"]}/{evaluation["evidence_cases"]}。'
        f'本次 P50 为 {evaluation["p50_ms"]:.2f} ms，P95 为 {evaluation["p95_ms"]:.2f} ms。'
    ))
    for answer in [answers[0], answers[1], answers[-1]]:
        sample = [para(answer["question"], "heading")]
        if answer["claims"]:
            row = answer["claims"][0]
            sample.append(para(row["text"]))
            sample.append(source_link(f'[{row["id"]}] {row["source_name"]}', row["url"]))
            row = answer["graph"][0]
            sample.append(para(f'图谱关系　{row["from"]} → {row["relation"]} → {row["to"]}'))
        else:
            sample.append(para(answer["message"]))
        content.append(KeepTogether(sample))


if __name__ == "__main__":
    configure_fonts()
    (ROOT / "results").mkdir(exist_ok=True)
    corpus()
    manuscript(transcript())
