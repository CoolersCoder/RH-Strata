"use strict";
// 所有来自模型/日志的文字只走 textContent，页面能调用本机函数，绝不用 innerHTML 拼它们。
const $ = (id) => document.getElementById(id);
const h = (tag, props = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== "list") el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return el;
};
const ICONS = {
  overview: "M3 12h4l3 7 4-14 3 7h4", models: "M12 3 3 8l9 5 9-5-9-5ZM3 13l9 5 9-5",
  params: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M16 4v4M10 10v4M18 16v4",
  tune: "M12 14l4-4M4.5 18a9 9 0 1 1 15 0", connect: "M8 8l-4 4 4 4M16 8l4 4-4 4M14 5l-4 14",
  bench: "M12 8v5l3 2M9 2h6M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16Z", logs: "M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",
  update: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
};
const icon = (name) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", "ic"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(s.namespaceURI, "path");
  p.setAttribute("d", ICONS[name]); s.append(p); return s;
};
const PAGES = [["overview", "概览"], ["models", "模型"], ["params", "参数"], ["tune", "调优"], 
  ["connect", "接入工具"], ["bench", "测速"], ["logs", "日志"], ["update", "更新与设置"]];

let S = null, page = "overview", view = {}, lastToast = 0, picked = "", jobDone = "";

async function call(name, ...args) {
  const r = await window.pywebview.api[name](...args);
  if (!r.ok) { toast(r.error, "error"); throw new Error(r.error); }
  return r.data;
}
function toast(text, level = "info") {
  const el = h("div", { class: "toast " + level, textContent: text });
  $("toasts").append(el);
  setTimeout(() => el.remove(), level === "error" ? 9000 : 4000);
}
function confirmBox(title, body, ok = "确认") {
  $("dlgTitle").textContent = title; $("dlgBody").textContent = body; $("dlgOk").textContent = ok;
  const d = $("dlg"); d.returnValue = "no"; d.showModal();
  return new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "yes"), { once: true }));
}
const copy = (text) => call("copy", text).then(() => toast("已复制", "success"));
const busy = () => S && S.job && !S.job.done;
const running = () => S && S.state === "running";
const fmt = (n) => (n === null || n === undefined ? "-" : Math.round(n).toLocaleString("en-US"));

async function start(name) {
  if (S.server && S.server.model !== name &&
      !(await confirmBox("切换模型", `会先停掉 ${S.server.label}，正在进行的请求会中断。`, "切换"))) return;
  call("start", name);
}

const RENDER = {};
