"use strict";
const select = (selector) => document.querySelector(selector);
const form = select("#form");
const input = select("#question");
const answer = select("#answer");
const evidence = select("#evidence");
const submit = select("#submit");
const newChat = select("#new-chat");
const examples = document.querySelectorAll(".examples button");
const emptyChat = select(".chat-empty");
const emptyEvidence = evidence.firstElementChild;
const maxHistory = 8;
const questions = [];
const markdown = window.markdownit({html: false}).disable("image");
markdown.validateLink = (url) => /^https?:\/\//i.test(url);
let selectedEvidence = null;

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function renderEvidence(result, button, citationId) {
  selectedEvidence?.setAttribute("aria-pressed", "false");
  selectedEvidence = button;
  button.setAttribute("aria-pressed", "true");
  evidence.replaceChildren();
  add(evidence, "p", result.question, "evidence-question");
  add(evidence, "p", result.entities.length ? `识别实体  ${result.entities.join("、")}` : "无已识别实体", "entity-list");
  add(evidence, "h3", `图谱关系（${result.graph.length}）`);
  for (const row of result.graph) {
    const edge = add(evidence, "div", "", "edge");
    add(edge, "span", row.from);
    add(edge, "small", `${row.relation} →`);
    add(edge, "span", row.to);
  }
  const rows = new Map(result.documents.map((row) => [row.id, row]));
  for (const row of result.claims) {
    if (!rows.has(row.id)) rows.set(row.id, row);
  }
  add(evidence, "h3", `证据片段（${rows.size}）`);
  for (const row of rows.values()) {
    const detail = add(evidence, "details");
    detail.dataset.evidenceId = row.id;
    const score = Number.isFinite(row.score) ? ` · ${row.score.toFixed(3)}` : "";
    const summary = add(detail, "summary", `[${row.id}] ${row.title}${score}`);
    if (row.text) add(detail, "p", row.text);
    knowledgeUI.sourceLink(detail, row);
    if (row.id === citationId) {
      detail.open = true;
      detail.classList.add("evidence-target");
      summary.focus({preventScroll: true});
      detail.scrollIntoView({block: "nearest"});
    }
  }
}

function renderReply(reply, result) {
  reply.dataset.status = result.status;
  answer.dataset.status = result.status;
  const body = add(reply, "div", "", "markdown-answer");
  body.innerHTML = markdown.render(result.answer_markdown);
  add(reply, "p", `${result.generation} · 服务端 ${result.elapsed_ms} ms`, "muted");
  if (result.notice) add(reply, "p", result.notice, "muted");
  const actions = add(reply, "div", "", "knowledge-actions reply-actions");
  const button = add(actions, "button", "查看本条证据", "chat-action");
  button.type = "button";
  button.setAttribute("aria-controls", "evidence");
  button.addEventListener("click", () => {
    renderEvidence(result, button);
  });
  const citedIds = new Set(result.claims.map((row) => row.id));
  for (const citation of body.querySelectorAll("a")) {
    const id = citation.textContent.match(/^\[([^\]]+)\]/)?.[1];
    if (!citedIds.has(id)) continue;
    citation.href = "#evidence";
    citation.setAttribute("aria-controls", "evidence");
    citation.addEventListener("click", (event) => {
      event.preventDefault();
      renderEvidence(result, button, id);
    });
  }
  const edges = result.graph.filter((edge) => citedIds.has(edge.evidence));
  if (edges.length) {
    const subjects = new Set(result.entities);
    const focus = edges.find((edge) => subjects.has(edge.from))?.head ||
      edges.find((edge) => subjects.has(edge.to))?.tail || edges[0].head;
    add(actions, "a", "查看回答图谱").href = knowledgeUI.graphURL(focus, edges);
  }
  renderEvidence(result, button);
}

function scrollToReply() {
  answer.scrollTop = answer.scrollHeight;
}

function setPending(pending) {
  const hasTurns = answer.querySelector(".chat-turn") !== null;
  submit.disabled = pending;
  newChat.disabled = pending || !hasTurns;
  if (hasTurns) answer.tabIndex = 0;
  else answer.removeAttribute("tabindex");
  for (const button of examples) button.disabled = pending;
}

async function ask(event) {
  event.preventDefault();
  const question = input.value.trim();
  if (submit.disabled || !question) return;
  emptyChat.remove();
  const turn = add(answer, "div", "", "chat-turn");
  const user = add(turn, "div", "", "chat-user");
  add(user, "p", "你", "chat-author");
  add(user, "p", question, "chat-question");
  const reply = add(turn, "article", "", "chat-reply");
  add(reply, "p", "知识助手", "chat-author");
  const pending = add(reply, "p", "正在检索图谱与文档…", "muted");
  input.value = "";
  input.focus({preventScroll: true});
  setPending(true);
  scrollToReply();
  try {
    const response = await fetch(`${window.CLINIC_API_ORIGIN}/api/ask`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question, history: questions}),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    pending.remove();
    renderReply(reply, result);
    questions.push(question);
    if (questions.length > maxHistory) questions.shift();
  } catch (error) {
    pending.remove();
    add(reply, "p", error instanceof TypeError ? "连接失败，请重试。" :
      error.message || "服务暂不可用，请重试。", "chat-error");
    if (!input.value) input.value = question;
  } finally {
    setPending(false);
    scrollToReply();
  }
}

form.addEventListener("submit", ask);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    form.requestSubmit();
  }
});
newChat.addEventListener("click", () => {
  questions.length = 0;
  answer.replaceChildren(emptyChat);
  delete answer.dataset.status;
  evidence.replaceChildren(emptyEvidence);
  selectedEvidence = null;
  input.value = "";
  setPending(false);
  input.focus();
});
for (const button of examples) {
  button.addEventListener("click", () => {
    if (submit.disabled) return;
    input.value = button.textContent;
    form.requestSubmit();
  });
}

function fillDraft() {
  const draft = new URLSearchParams(location.hash.slice(1)).get("ask");
  if (!draft?.trim() || draft.length > input.maxLength) return;
  input.value = draft;
  history.replaceState(null, "", location.pathname + location.search);
  input.focus();
}
window.addEventListener("hashchange", fillDraft);
fillDraft();

fetch(`${window.CLINIC_API_ORIGIN}/api/knowledge`)
  .then((response) => response.json())
  .then((summary) => {
    select("#mode").textContent = summary.mode;
    for (const [label, value] of [["实体", summary.nodes], ["关系", summary.edges], ["资料片段", summary.docs]]) {
      const metric = add(select("#metrics"), "div", "", "metric");
      add(metric, "strong", value);
      add(metric, "span", label);
    }
  })
  .catch(() => { select("#mode").textContent = "连接失败"; });
