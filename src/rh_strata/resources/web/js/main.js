"use strict";
function go(name) {
  page = name; view = {};
  document.querySelectorAll("#tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.page === name)));
  const root = h("div");
  $("main").replaceChildren(root);
  $("main").scrollTop = 0;
  Promise.resolve(RENDER[name](root)).catch((e) => console.error(e));
  if (S && view.tick) view.tick();
}

function paintShell() {
  document.body.dataset.state = S.state;
  $("stateText").textContent = S.stateText;
  $("modelName").textContent = S.server ? S.server.label + (S.server.loaded ? "" : "（已卸载显存）") : "";
  $("url").hidden = !S.server;
  if (S.server) $("url").textContent = S.server.url;
  const g = S.gpu;
  if (g) {
    $("vramText").textContent = `${(g.used / 1024).toFixed(1)} / ${(g.total / 1024).toFixed(1)} GB`;
    $("vramFill").style.width = (g.used / g.total) * 100 + "%";
    $("vram").setAttribute("aria-valuemax", g.total); $("vram").setAttribute("aria-valuenow", g.used);
  }
  const mem = $("memBtn");
  mem.hidden = !running();
  if (running()) { mem.textContent = S.server.loaded ? "释放显存" : "重新加载"; mem.dataset.action = S.server.loaded ? "unload" : "load"; mem.disabled = busy(); }
  const j = S.job;
  $("stopBtn").disabled = !(S.server || (busy() && (j.kind === "start" || j.kind === "tune")));
  $("jobstrip").hidden = !busy();
  if (busy()) { $("jobTitle").textContent = "正在" + j.title; $("jobLine").textContent = j.lines.at(-1) || ""; }
  $("ver").textContent = `RH-Strata ${S.versions.app}\nengine ${S.versions.engine}\ncontrol ${S.versions.control}`;
  document.querySelector('[data-page="update"] .badge').hidden = !S.updates.length;
  for (const t of S.toasts) if (t.id > lastToast) { toast(t.text, t.level); lastToast = t.id; }
}

async function tick() {
  try {
    const r = await window.pywebview.api.snapshot();
    if (r.ok) {
      const first = !S;
      S = r.data;
      paintShell();
      if (first) go(page); else if (view.tick && !$("dlg").open) view.tick();
    }
  } catch (e) { console.error(e); }
  setTimeout(tick, 1000);
}

for (const [id, label] of PAGES) {
  $("tabs").append(h("button", { role: "tab", "data-page": id, onclick: () => S && go(id) }, icon(id), label,
    id === "update" && h("span", { class: "badge", hidden: true, title: "有新版本" })));
}
$("url").onclick = () => copy(S.server.url);
$("stopBtn").onclick = async () => {
  if (await confirmBox("停止模型", "正在进行的请求会中断。", "停止")) call("stop");
};
$("memBtn").onclick = async (e) => { e.target.disabled = true; await call("memory", e.target.dataset.action); };
window.addEventListener("pywebviewready", tick);
