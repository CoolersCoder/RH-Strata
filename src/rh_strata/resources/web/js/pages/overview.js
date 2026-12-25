"use strict";
RENDER.overview = function (root) {
  const body = h("div");
  view.tick = () => {
    body.replaceChildren();
    if (S.warning) body.append(h("div", { class: "notice", textContent: S.warning }));
    if (!S.ready) {
      body.append(h("div", { class: "empty" }, h("p", { textContent: busy() ? "首次运行，正在准备运行环境…" : "运行环境还没准备好。" }),
        h("button", { class: "btn primary", textContent: "重试", disabled: busy(), onclick: () => call("setup") })));
      return;
    }
    if (!S.models.length) {
      body.append(h("div", { class: "empty" }, h("p", { textContent: "还没有模型。添加放模型文件的目录，程序会找出能运行的模型。" }),
        h("button", { class: "btn primary", textContent: "添加模型目录", onclick: () => go("models") })));
      return;
    }
    const g = S.gpu, m = S.metrics, t = m && m.totals;
    body.append(h("div", { class: "readouts" },
      readout("当前速度", running() ? fmt(S.speed.at(-1)) : "-", "tok/s"),
      readout("GPU 占用", g ? g.util : "-", "%"), readout("温度", g ? g.temp : "-", "°C"), readout("功耗", g ? fmt(g.power) : "-", "W"),
      readout("本次请求数", t ? fmt(t.requests) : "-"), readout("输出 token", t ? fmt(t.output_tokens) : "-")));
    if (!S.server) {
      body.append(h("h2", { textContent: "选一个模型启动" }), modelTable());
      return;
    }
    body.append(chart(), h("h2", { textContent: "最近请求" }));
    const reqs = (m && m.requests) || [];
    if (!reqs.length) {
      body.append(h("div", { class: "empty", textContent: "还没有请求。到「接入工具」复制地址，或打开网页聊天试一句。" }));
      return;
    }
    body.append(h("table", {}, h("thead", {}, h("tr", {}, ["时间", "提示词", "复用缓存", "输出", "tok/s", "耗时", "结束"].map((x, i) => h("th", { textContent: x, class: i && i < 6 ? "num" : "" })))),
      h("tbody", {}, reqs.map((r) => h("tr", {},
        h("td", { textContent: new Date(r.time * 1000).toLocaleTimeString("zh-CN", { hour12: false }) }),
        [fmt(r.prompt_tokens), fmt(r.reused), fmt(r.output_tokens), fmt(r.decode_tok_s), (r.duration_s ?? 0).toFixed(1) + " s"].map((v) => h("td", { class: "num", textContent: v })),
        h("td", { textContent: r.finish || "-" }))))));
  };
  root.append(h("div", { class: "row" }, h("h1", { textContent: "概览" }), h("span", { class: "grow" }),
    h("button", { class: "btn", id: "chatBtn", textContent: "打开网页聊天", onclick: () => call("open", "chat") })), body);
  const tick = view.tick;
  view.tick = () => { $("chatBtn").disabled = !running(); tick(); };
};
