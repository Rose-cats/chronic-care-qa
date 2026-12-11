"""Extract the checked evidence blocks from the supplied teaching PDF."""
import re


def read_pdf(path, documents):
    from pypdf import PdfReader

    extracted = {}
    for page in PdfReader(path).pages:
        text = page.extract_text()
        for key, body in re.findall(r"\[BEGIN ([A-Z]\d{2})\]\s*(.*?)\s*\[END\]", text, re.S):
            if key in extracted or key not in documents:
                raise ValueError(f"PDF 证据编号重复或未知：{key}")
            visible = re.sub(r"\s+", "", body)
            approved = re.sub(r"\s+", "", documents[key]["text"])
            if visible != approved:
                raise ValueError(f"PDF 证据与已审核的 TSV 不一致：{key}")
            extracted[key] = " ".join(body.split())
    if set(extracted) != set(documents):
        raise ValueError("PDF 证据编号与数据集不一致")
    return extracted
