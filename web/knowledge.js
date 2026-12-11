"use strict";

const topicDefinitions = new Map([
  ["symptom", ["症状与表现", "有哪些常见症状"]],
  ["test", ["检查与指标", "有哪些相关检查"]],
  ["complication", ["并发症", "有哪些并发症"]],
  ["risk", ["风险因素", "有哪些风险因素"]],
  ["diet", ["饮食", "饮食需要注意什么"]],
  ["management", ["日常管理", "有哪些日常管理措施"]],
  ["prevention", ["预防", "有哪些预防措施"]],
  ["drug", ["相关药物", "涉及哪些药物"]],
  ["adverse", ["不良反应", "有哪些不良反应"]],
  ["contra", ["用药禁忌", "有哪些用药禁忌"]],
]);

const byId = (id) => document.getElementById(id);
const comparePage = location.pathname === "/compare";
const pageTitle = comparePage ? "知识对照" : "疾病专题";
document.title = `${pageTitle} · 慢病知识问答`;
byId("knowledge-title").textContent = pageTitle;
byId("knowledge-intro").textContent = comparePage ?
  "选择两种疾病或两个检查项目，按相同主题并排阅读证据。" :
  "按疾病浏览科普证据，也可以从感兴趣的主题继续提问。";
document.querySelector(`.site-nav a[href="${location.pathname}"]`)?.setAttribute("aria-current", "page");

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function action(parent, label, url) {
  const link = add(parent, "a", label);
  link.href = url;
}

function evidenceGroups(entity, graph, entities) {
  const groups = new Map();
  for (const edge of graph.edges) {
    const relevantIncoming = edge.tail === entity.id &&
      (entity.kind === "检验指标" || edge.relation === "说明书禁忌");
    if (edge.head !== entity.id && !relevantIncoming) continue;
    const row = graph.documents[edge.evidence];
    if (!row || !topicDefinitions.has(row.topic)) continue;
    if (!groups.has(row.topic)) groups.set(row.topic, new Map());
    const group = groups.get(row.topic);
    if (!group.has(row.id)) group.set(row.id, {row, related: new Set()});
    const other = entities.get(edge.head === entity.id ? edge.tail : edge.head);
    if (entity.kind === "检验指标" && other?.kind === "疾病") group.get(row.id).related.add(other.name);
  }
  return groups;
}

function showCards(parent, articles, heading) {
  if (!articles?.size) {
    add(parent, "p", "当前知识库暂无该主题的资料。", "muted");
    return;
  }
  for (const {row, related} of articles.values()) {
    const card = add(parent, "article", "", "knowledge-card");
    add(card, heading, row.title);
    if (related.size) add(card, "p", `图谱关联疾病 · ${[...related].join("、")}`, "muted");
    add(card, "p", row.text);
    knowledgeUI.sourceLink(card, row);
  }
}

function renderTopics(graph, entities, choices) {
  const view = byId("topics-view");
  const search = byId("disease-search");
  const list = byId("disease-list");
  const detail = byId("disease-detail");
  const diseases = choices.get("疾病");
  const normalize = (value) => value.normalize("NFKC").toLowerCase().replace(/\s+/g, "");
  const searchable = diseases.map((entity) => ({entity, terms: [entity.name, ...(entity.aliases || "").split("|")].map(normalize)}));
  let selected;

  function showList() {
    const query = normalize(search.value);
    const matched = searchable.filter(({terms}) => terms.some((term) => term.includes(query)));
    byId("disease-count").textContent = matched.length ? `${matched.length} 种疾病` : "未找到匹配的疾病。";
    list.replaceChildren();
    for (const {entity} of matched) {
      const link = add(add(list, "li"), "a", entity.name);
      link.href = `/topics?${new URLSearchParams({id: entity.id})}`;
      if (entity.id === selected) link.setAttribute("aria-current", "true");
      link.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        if (selected !== entity.id) history.pushState(null, "", link.href);
        showDisease(entity.id);
        detail.querySelector("h2").focus();
      });
    }
  }

  function showDisease(id) {
    selected = id;
    showList();
    detail.replaceChildren();
    const entity = entities.get(id);
    const header = add(detail, "section", "", "panel disease-heading");
    if (entity?.kind !== "疾病") {
      add(header, "p", id ? "未找到该疾病，请从目录重新选择。" : "从目录选择一种疾病，查看相关资料。", "muted");
      return;
    }
    add(header, "h2", entity.name).tabIndex = -1;
    const actions = add(header, "div", "", "knowledge-actions");
    action(actions, "在图谱中查看", knowledgeUI.graphURL(entity.id));
    action(actions, "加入疾病对照", `/compare?${new URLSearchParams({left: entity.id})}`);
    const groups = evidenceGroups(entity, graph, entities);
    if (!groups.size) add(header, "p", "该疾病暂无专题资料。", "muted");
    for (const [topic, [label, question]] of topicDefinitions) {
      if (!groups.has(topic)) continue;
      const section = add(detail, "section", "", "panel topic-section");
      const heading = add(section, "div", "", "topic-section-heading");
      add(heading, "h3", label);
      action(heading, "就此主题提问", knowledgeUI.questionURL(`${entity.name}${question}？`));
      showCards(section, groups.get(topic), "h4");
    }
  }

  function showRoute() {
    showDisease(new URLSearchParams(location.search).get("id"));
  }

  search.addEventListener("input", showList);
  window.addEventListener("popstate", showRoute);
  showRoute();
  view.hidden = false;
}

function renderCompare(graph, entities, choices) {
  const view = byId("compare-view");
  const kind = byId("compare-kind");
  const left = byId("compare-left");
  const right = byId("compare-right");
  const comparison = byId("comparison");

  function populate(select, id) {
    select.replaceChildren(new Option("请选择", ""));
    for (const entity of choices.get(kind.value)) select.add(new Option(entity.name, entity.id));
    select.value = entities.get(id)?.kind === kind.value ? id : "";
  }

  function showResults() {
    comparison.replaceChildren();
    if (!left.value || !right.value || left.value === right.value) {
      const message = left.value && left.value === right.value ? "请选择两个不同的项目。" : "选择两个项目后查看对照。";
      add(comparison, "p", message, "muted compare-prompt").setAttribute("role", "status");
      return;
    }
    const subjects = [entities.get(left.value), entities.get(right.value)];
    const headings = add(comparison, "div", "", "compare-pair compare-headings");
    for (const subject of subjects) {
      const panel = add(headings, "div", "", "panel");
      add(panel, "h2", subject.name);
      const url = subject.kind === "疾病" ? `/topics?${new URLSearchParams({id: subject.id})}` : knowledgeUI.graphURL(subject.id);
      action(panel, subject.kind === "疾病" ? "查看专题" : "查看图谱", url);
    }
    const groups = subjects.map((subject) => evidenceGroups(subject, graph, entities));
    if (groups.every((group) => !group.size)) add(comparison, "p", "两个项目暂时都没有可对照的资料。", "muted compare-prompt");
    for (const [topic, [label]] of topicDefinitions) {
      if (!groups.some((group) => group.has(topic))) continue;
      const section = add(comparison, "section", "", "panel compare-section");
      add(section, "h3", label);
      const pair = add(section, "div", "", "compare-pair");
      for (const [position, subject] of subjects.entries()) {
        const column = add(pair, "div", "", "compare-column");
        column.setAttribute("role", "group");
        column.setAttribute("aria-label", subject.name);
        showCards(column, groups[position].get(topic), "h4");
      }
    }
  }

  function updateRoute() {
    const params = new URLSearchParams();
    if (kind.value === "检验指标") params.set("kind", "test");
    if (left.value) params.set("left", left.value);
    if (right.value) params.set("right", right.value);
    history.replaceState(null, "", params.size ? `/compare?${params}` : "/compare");
    showResults();
  }

  const params = new URLSearchParams(location.search);
  kind.value = params.get("kind") === "test" ? "检验指标" : "疾病";
  populate(left, params.get("left"));
  populate(right, params.get("right"));
  kind.addEventListener("change", () => {
    populate(left);
    populate(right);
    updateRoute();
  });
  left.addEventListener("change", updateRoute);
  right.addEventListener("change", updateRoute);
  showResults();
  view.hidden = false;
}

knowledgeUI.snapshot().then((graph) => {
  const entities = new Map(graph.entities.map((entity) => [entity.id, entity]));
  const choices = new Map(["疾病", "检验指标"].map((kind) => [kind, graph.entities.filter((entity) => entity.kind === kind)
    .sort((first, second) => first.name.localeCompare(second.name, "zh-CN"))]));
  byId("knowledge-status").textContent = `${graph.mode} · ${choices.get("疾病").length} 种疾病`;
  if (comparePage) renderCompare(graph, entities, choices);
  else renderTopics(graph, entities, choices);
}).catch((error) => {
  byId("knowledge-status").textContent = error instanceof TypeError ? "知识库加载失败，请刷新重试。" : error.message;
});
