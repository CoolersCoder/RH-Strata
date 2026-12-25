"use strict";
RENDER.bench = async function (root) {
  const out = h("div"), btn = h("button", { class: "btn primary", textContent: "开始测速", onclick: () => call("bench") });
  root.append(h("h1", { textContent: "测速" }), h("p", { class: "lead", textContent: "三个固定场景，数字来自服务端计时。改完参数或升级后跑一次，和历史记录对比。大约一分钟。" }), h("div", { class: "row" }, btn), out);
  const load = async () => {
    const runs = await call("bench_history");
    if (!runs.length) return out.replaceChildren(h("h2", { textContent: "历史" }), h("div", { class: "empty", textContent: "还没有测速记录。" }));
    out.replaceChildren(h("h2", { textContent: "历史" }), h("table", {},
      h("thead", {}, h("tr", {}, ["时间", "模型", "引擎", "场景", "生成 tok/s", "读取 tok/s", "首字 ms"].map((x, i) => h("th", { textContent: x, class: i > 3 ? "num" : "" })))),
      h("tbody", {}, runs.flatMap((r) => r.cases.map((c, i) => h("tr", {},
        h("td", { textContent: i ? "" : r.time }), h("td", { textContent: i ? "" : r.model }), h("td", { textContent: i ? "" : r.engine }),
        h("td", { textContent: c.name }), [c.gen_tok_s, c.read_tok_s, c.first_ms].map((v) => h("td", { class: "num", textContent: v }))))))));
  };
  let seen = null;
  view.tick = () => {
    btn.disabled = busy() || !running();
    btn.textContent = busy() && S.job.kind === "bench" ? "测速中…" : "开始测速";
    const key = S.job && S.job.kind === "bench" ? String(S.job.done) : "";
    if (key !== seen) { seen = key; load(); }
  };
};
