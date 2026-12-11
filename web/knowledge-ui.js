"use strict";

const knowledgeUI = {
  async snapshot() {
    const response = await fetch(`${window.CLINIC_API_ORIGIN}/api/graph`);
    const graph = await response.json();
    if (!response.ok) throw Error(graph.error || "图谱暂不可用，请重试。");
    return graph;
  },

  edgeKey({head, relation, tail, evidence}) {
    return JSON.stringify([head, relation, tail, evidence]);
  },

  graphURL(node, edges = []) {
    const params = new URLSearchParams({node});
    for (const edge of edges) params.append("edge", knowledgeUI.edgeKey(edge));
    return `/graph?${params}`;
  },

  questionURL(question) {
    return `/#${new URLSearchParams({ask: question})}`;
  },

  sourceLink(parent, row) {
    const link = document.createElement("a");
    link.textContent = `[${row.id}] ${row.source_name}`;
    if (/^https?:\/\//i.test(row.url)) link.href = row.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    parent.append(link);
  },
};
