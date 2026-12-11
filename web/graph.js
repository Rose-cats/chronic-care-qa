"use strict";

const map = document.querySelector("#graph-map");
const canvas = map.querySelector("canvas");
const details = document.querySelector("#graph-details");
const status = document.querySelector("#graph-status");
const categories = new Map([
  ["疾病", "#224228"], ["症状", "#af751b"], ["检验指标", "#2a72de"], ["药物", "#6b443d"],
  ["并发症", "#932e2b"], ["饮食因素", "#5c6f5d"], ["高危因素", "#4a4741"],
  ["管理措施", "#849671"],
]);

function append(parent, tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  parent.append(element);
  return element;
}

function boundNode(node, width, height) {
  node.x = Math.max(62, Math.min(width - 62, node.x));
  node.y = Math.max(48, Math.min(height - 60, node.y));
}

function layoutNodes(nodes, edges, width, height) {
  for (const [index, node] of nodes.entries()) {
    const angle = index * 2.39996323;
    const spread = Math.sqrt((index + 0.5) / nodes.length);
    node.x = width * (0.5 + 0.36 * spread * Math.cos(angle));
    node.y = height * (0.5 + 0.36 * spread * Math.sin(angle));
  }

  for (let step = 0; step < 160; step++) {
    const cooling = 1 - step / 180;
    for (let index = 0; index < nodes.length; index++) {
      const first = nodes[index];
      for (let other = index + 1; other < nodes.length; other++) {
        const second = nodes[other];
        const dx = second.x - first.x || 0.01;
        const dy = second.y - first.y;
        const distance = Math.max(1, Math.hypot(dx, dy));
        const horizontal = Math.abs(dx / distance);
        const clearance = 82 + 20 * horizontal;
        const push = (Math.min(7, 19000 / distance ** 2) +
          Math.max(0, clearance - distance) * 0.18) * cooling;
        first.x -= push * dx / distance;
        first.y -= push * dy / distance;
        second.x += push * dx / distance;
        second.y += push * dy / distance;
      }
    }
    for (const {source, target} of edges) {
      const dx = target.x - source.x;
      const dy = target.y - source.y;
      const distance = Math.max(1, Math.hypot(dx, dy));
      const pull = (distance - 114) * 0.055 * cooling;
      source.x += pull * dx / distance;
      source.y += pull * dy / distance;
      target.x -= pull * dx / distance;
      target.y -= pull * dy / distance;
    }
    for (const node of nodes) {
      node.x += (width / 2 - node.x) * 0.011 * cooling;
      node.y += (height / 2 - node.y) * 0.014 * cooling;
      boundNode(node, width, height);
    }
  }
}

function drawEdges(context, edges, selected) {
  function draw(edge, active) {
    const { source, target, relation } = edge;
    const angle = Math.atan2(target.y - source.y, target.x - source.x);
    const startX = source.x + source.radius * Math.cos(angle);
    const startY = source.y + source.radius * Math.sin(angle);
    const endX = target.x - (target.radius + 2) * Math.cos(angle);
    const endY = target.y - (target.radius + 2) * Math.sin(angle);
    if (Math.hypot(target.x - source.x, target.y - source.y) <= source.radius + target.radius + 3) return;
    context.strokeStyle = active ? "#2a72de" : selected ? "#e4dacb" : "#bcae99";
    context.lineWidth = active ? 2 : 1;
    context.beginPath();
    context.moveTo(startX, startY);
    context.lineTo(endX, endY);
    for (const offset of [-0.48, 0.48]) {
      context.moveTo(endX - 8 * Math.cos(angle + offset), endY - 8 * Math.sin(angle + offset));
      context.lineTo(endX, endY);
    }
    context.stroke();
    if (active && Math.hypot(endX - startX, endY - startY) > 55) {
      const textX = (startX + endX) / 2;
      const textY = (startY + endY) / 2;
      context.font = '12px "Microsoft YaHei UI", sans-serif';
      context.textAlign = "center";
      context.textBaseline = "middle";
      const half = context.measureText(relation).width / 2 + 4;
      context.fillStyle = "#f7f1e8";
      context.fillRect(textX - half, textY - 8, half * 2, 16);
      context.fillStyle = "#2a72de";
      context.fillText(relation, textX, textY);
    }
  }
  const active = [];
  for (const edge of edges) {
    if (edge.source.id === selected || edge.target.id === selected) active.push(edge);
    else draw(edge, false);
  }
  for (const edge of active) draw(edge, true);
}

function enableDrag(node, onMove, onSelect) {
  const button = node.button;
  let drag;
  let moved = false;
  button.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    moved = false;
    drag = { pointer: event.pointerId, x: event.clientX, y: event.clientY, startX: node.x, startY: node.y };
    button.setPointerCapture(event.pointerId);
  });
  button.addEventListener("pointermove", (event) => {
    if (drag?.pointer !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    moved = true;
    button.classList.add("dragging");
    node.x = drag.startX + dx;
    node.y = drag.startY + dy;
    onMove(node);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    button.addEventListener(type, (event) => {
      if (drag?.pointer !== event.pointerId) return;
      drag = undefined;
      button.classList.remove("dragging");
    });
  }
  button.addEventListener("click", (event) => {
    if (!moved || event.detail === 0) onSelect();
  });
}

function showDetails(entity, edges, entities, documents) {
  details.replaceChildren();
  append(details, "h2", entity.name);
  append(details, "p", entity.kind).className = "muted";
  const actions = append(details, "div", "");
  actions.className = "knowledge-actions";
  const question = entity.kind === "检验指标" ? `${entity.name}是什么检查指标？` : `请介绍${entity.name}。`;
  append(actions, "a", "在问答中提问").href = knowledgeUI.questionURL(question);
  if (entity.kind === "疾病") {
    append(actions, "a", "查看疾病专题").href = `/topics?${new URLSearchParams({id: entity.id})}`;
  }
  if (!edges.length) append(details, "p", "这个节点暂无关联关系。");

  for (const edge of edges) {
    const documentRow = documents[edge.evidence];
    const item = append(details, "details", "");
    append(item, "summary", `${entities.get(edge.head).name} → ${edge.relation} → ${entities.get(edge.tail).name}`);
    if (!documentRow) {
      append(item, "p", "暂无对应的证据资料。");
      continue;
    }
    append(item, "p", documentRow.text);
    knowledgeUI.sourceLink(item, documentRow);
  }
}

async function loadGraph() {
  const {mode, entities, edges, documents} = await knowledgeUI.snapshot();
  if (!entities.length) {
    status.textContent = `${mode} · 暂无图谱节点，请检查数据导入。`;
    return;
  }
  const params = new URLSearchParams(location.search);
  const focusId = params.get("node");
  const requestedEdges = new Set(params.getAll("edge"));
  const scopedEdges = edges.filter((edge) => requestedEdges.has(knowledgeUI.edgeKey(edge)));
  const scoped = scopedEdges.length > 0;
  const visibleEdges = scoped ? scopedEdges : edges;
  const scopedNodes = new Set(scopedEdges.flatMap(({head, tail}) => [head, tail]));
  const nodes = entities.filter(({id}) => !scoped || scopedNodes.has(id)).map((entity) => ({
    ...entity, radius: entity.kind === "疾病" ? 14 : 7,
  }));
  const entitiesById = new Map(nodes.map((node) => [node.id, node]));
  const links = visibleEdges.map((edge) => ({
    ...edge, source: entitiesById.get(edge.head), target: entitiesById.get(edge.tail),
  }));
  const legend = document.querySelector("#graph-legend");
  for (const [kind, color] of categories) {
    if (nodes.some((node) => node.kind === kind)) {
      append(legend, "li", kind).style.setProperty("--node-color", color);
    }
  }
  const context = canvas.getContext("2d");
  let selected;
  let frame;
  let width = 0;
  let height = 0;

  function render() {
    if (frame !== undefined) return;
    frame = requestAnimationFrame(() => {
      frame = undefined;
      context.clearRect(0, 0, width, height);
      drawEdges(context, links, selected);
      for (const node of nodes) {
        node.button.style.left = `${node.x}px`;
        node.button.style.top = `${node.y}px`;
      }
    });
  }

  function resetLayout() {
    width = map.clientWidth;
    height = map.clientHeight;
    const scale = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    context.setTransform(scale, 0, 0, scale, 0, 0);
    layoutNodes(nodes, links, width, height);
    render();
  }

  function selectNode(node) {
    entitiesById.get(selected)?.button.setAttribute("aria-pressed", "false");
    selected = node.id;
    node.button.setAttribute("aria-pressed", "true");
    const related = visibleEdges.filter((edge) => edge.head === node.id || edge.tail === node.id);
    const neighbors = new Set(related.map((edge) => edge.head === node.id ? edge.tail : edge.head));
    for (const candidate of nodes) {
      candidate.button.classList.toggle("graph-neighbor", neighbors.has(candidate.id));
    }
    showDetails(node, related, entitiesById, documents);
    render();
  }

  for (const node of nodes) {
    const button = append(map, "button", "");
    node.button = button;
    button.type = "button";
    button.className = "graph-node";
    button.dataset.kind = node.kind;
    button.style.setProperty("--node-color", categories.get(node.kind) || "#53677b");
    button.style.setProperty("--node-size", `${node.radius * 2}px`);
    button.setAttribute("aria-label", `${node.name}，${node.kind}`);
    button.setAttribute("aria-pressed", "false");
    append(button, "span", node.name);
    enableDrag(node, () => {
      boundNode(node, width, height);
      render();
    }, () => selectNode(node));
  }

  const focus = entitiesById.get(focusId) || (scoped ? nodes[0] : null);
  const scopeLabel = scoped ? "回答图谱 · " : "";
  const missing = scopedEdges.length < requestedEdges.size || (focusId && !entitiesById.has(focusId));
  status.textContent = `${scopeLabel}${mode} · ${nodes.length} 个实体 · ${visibleEdges.length} 条关系` +
    (missing ? " · 部分链接已失效" : "");
  const fullGraph = document.querySelector("#graph-full");
  if (scoped) {
    fullGraph.hidden = false;
    fullGraph.href = knowledgeUI.graphURL(focus.id);
  }
  document.querySelector("#graph-content").hidden = false;
  resetLayout();
  if (focus) {
    selectNode(focus);
    const viewport = map.parentElement;
    viewport.scrollLeft = focus.x - viewport.clientWidth / 2;
  }
  document.querySelector("#graph-reset").addEventListener("click", resetLayout);
  new ResizeObserver(() => {
    if (map.clientWidth !== width || map.clientHeight !== height) resetLayout();
  }).observe(map);
}

loadGraph().catch((error) => {
  status.textContent = error instanceof TypeError ? "图谱加载失败，请刷新页面重试。" : error.message;
});
