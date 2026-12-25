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

// ---------------- 页面
const modelSelect = (onchange) => {
  const known = (n) => S.models.some((m) => m.name === n);
  if (!known(picked)) picked = [S.server && S.server.model, S.lastModel].find(known) || (S.models[0] || {}).name || "";
  return h("select", { "aria-label": "选择模型", onchange: (e) => { picked = e.target.value; onchange(); } },
    S.models.map((m) => h("option", { value: m.name, textContent: m.label, selected: m.name === picked })));
};

function modelTable(manage) {
  const body = h("tbody");
  for (const m of S.models) {
    const on = S.server && S.server.model === m.name;
    body.append(h("tr", {},
      h("td", {}, h("b", { textContent: m.label }), on && h("span", { class: "tag on", textContent: S.stateText }),
        m.custom && h("span", { class: "tag", textContent: "自定义" }), m.vision && h("span", { class: "tag", textContent: "视觉" }),
        ),
      h("td", { textContent: m.context }), h("td", { textContent: m.effort }),
      h("td", { class: "num" }, manage && !on ? h("button", {
        class: "btn sm ghost", textContent: "移除", disabled: busy(), onclick: async () => {
          if (await confirmBox("从列表移除", `移除 ${m.label} 的运行配置。模型文件不会删。`, "移除")) call("remove_model", m.name);
        } }) : null, h("button", {
        class: "btn sm" + (on ? "" : " primary"), textContent: on ? "运行中" : S.server ? "切换" : "启动",
        disabled: on || busy() || m.missing.length > 0, onclick: () => start(m.name),
      }))));
  }
  return h("table", {}, h("thead", {}, h("tr", {}, h("th", { textContent: "模型" }), h("th", { textContent: "上下文" }),
    h("th", { textContent: "思考" }), h("th", {}))), body);
}

function chart() {
  const NS = "http://www.w3.org/2000/svg";
  const make = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const data = S.speed, W = 900, H = 150, top = 14, max = Math.max(50, ...data) * 1.1;
  const x = (i) => (i / (data.length - 1)) * W, y = (v) => H - 1 - (v / max) * (H - 1 - top);
  const svg = make("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img",
    "aria-label": `最近两分钟生成速度，当前 ${data.at(-1)} tok/s` });
  for (const f of [0.5, 1]) svg.append(make("line", { x1: 0, x2: W, y1: y(max * f / 1.1), y2: y(max * f / 1.1), stroke: "#2e3a52", "vector-effect": "non-scaling-stroke" }));
  const line = data.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  svg.append(make("path", { d: `${line}L${W},${H}L0,${H}Z`, fill: "#3987e5", "fill-opacity": ".14" }),
    make("path", { d: line, fill: "none", stroke: "#3987e5", "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-linejoin": "round" }));
  const cross = make("line", { y1: 0, y2: H, stroke: "#94a3b8", "vector-effect": "non-scaling-stroke", visibility: "hidden" });
  svg.append(cross);
  const tip = h("div", { class: "tip", hidden: true });
  const show = (i) => {
    view.hover = i;
    const left = (i / (data.length - 1)) * 100;
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    tip.hidden = false; tip.style.left = Math.min(92, Math.max(8, left)) + "%";
    tip.textContent = `${data[i]} tok/s · ${data.length - 1 - i} 秒前`;
  };
  const box = h("div", { class: "chart" }, svg, tip);
  box.addEventListener("pointermove", (e) => {
    const r = box.getBoundingClientRect();
    show(Math.round(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (data.length - 1)));
  });
  box.addEventListener("pointerleave", () => { view.hover = null; tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
  if (view.hover !== null && view.hover !== undefined) show(view.hover);
  return h("div", { class: "panel" }, h("div", { class: "chart-head" },
    h("span", { textContent: "生成速度 · 最近 2 分钟" }), h("span", { textContent: `纵轴上限 ${fmt(max / 1.1)} tok/s` })), box);
}

const readout = (label, value, unit) => h("div", {}, h("span", { textContent: label }), h("b", { textContent: value }), unit && h("small", { textContent: unit }));

const RENDER = {
  overview(root) {
    const body = h("div");
    view.tick = () => {
      body.replaceChildren();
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
  },

  models(root) {
    const table = h("div"), dirsBox = h("div"), out = h("pre", { class: "console" });
    const outWrap = h("div", { hidden: true }, h("h2", { textContent: "添加过程" }), out);
    const cancel = h("button", { class: "btn sm danger", textContent: "取消添加", onclick: () => call("cancel_job") });
    const scans = new Map();

    const buildRow = (dir, b) => h("tr", {},
      h("td", {}, h("b", { textContent: b.title }), h("div", { class: "files", textContent: b.files.map((f) => f.name).join("  ·  ") })),
      h("td", { class: "num", textContent: b.size + " GB" }),
      h("td", { textContent: b.missing.length ? "缺可选: " + b.missing.join(", ") : "齐全" }),
      h("td", { class: "num" }, b.added ? h("span", { class: "tag on", textContent: "已在列表" }) : h("button", {
        class: "btn sm add", textContent: "添加", disabled: busy(), onclick: async () => {
          const extra = b.downloadGb || b.missing.length ? "\n\nStrata 可能会下载缺少的可选文件或引擎。没有视觉文件时会关掉视觉。" : "";
          if (await confirmBox("添加模型", `把 ${b.title} 加到模型列表。只写运行配置，不启动，不改你的模型文件。${extra}`, "添加"))
            call("add_model", dir, b);
        } })));

    const paintDirs = async () => {
      const dirs = await call("dirs");
      dirsBox.replaceChildren(...(dirs.length ? dirs.map((dir) => {
        const d = scans.get(dir);
        return h("div", { class: "panel dir" },
          h("div", { class: "row" }, h("code", { textContent: dir }), h("span", { class: "grow" }),
            h("button", { class: "btn sm", textContent: "移除目录", onclick: async () => { await call("remove_dir", dir); paintDirs(); } })),
          !d ? h("p", { class: "lead", textContent: "扫描中…" })
            : d.error ? h("p", { class: "lead", textContent: d.error })
            : [d.builds.length ? h("table", {}, h("tbody", {}, d.builds.map((b) => buildRow(dir, b))))
                : h("p", { class: "lead", textContent: "这个目录里没有能识别的模型。" })]);
      }) : [h("div", { class: "empty", textContent: "还没有目录。点「添加目录」，选放模型文件的文件夹。" })]));
    };
    const rescan = async () => {
      scans.clear();
      await paintDirs();
      for (const dir of await call("dirs")) {
        try { scans.set(dir, await call("scan", dir)); } catch (e) { scans.set(dir, { error: String(e.message) }); }
        await paintDirs();
      }
    };

    root.append(h("h1", { textContent: "模型" }), h("p", { class: "lead", textContent: "同一时间只加载一个模型。切换会自动停掉当前的，再启动新的。" }), table,
      h("div", { class: "row", style: "margin-top:28px" }, h("h2", { textContent: "模型目录" }), h("span", { class: "grow" }), cancel,
        h("button", { class: "btn ghost", textContent: "打开扫描日志", onclick: () => call("open", "scanlog") }),
        h("button", { class: "btn", textContent: "重新扫描", onclick: rescan }),
        h("button", { class: "btn primary", textContent: "添加目录", onclick: async () => { await call("add_dir"); rescan(); } })),
      dirsBox, outWrap);
    let seen = "", shown = "";
    view.tick = () => {
      const key = JSON.stringify([S.models, S.server && S.server.model, S.stateText, busy()]);
      if (key !== shown) { shown = key; table.replaceChildren(modelTable(true)); }
      const j = S.job;
      cancel.hidden = !(j && j.cancellable);
      if (j && j.kind === "add") {
        outWrap.hidden = false;
        out.textContent = j.lines.join("\n");
        if (!j.done) out.scrollTop = out.scrollHeight;
        else if (seen !== j.title) { seen = j.title; rescan(); }
      }
    };
    rescan();
  },

  async params(root) {
    const form = h("div"), actions = h("div", { class: "row" });
    root.append(h("h1", { textContent: "参数" }),
      h("p", { class: "lead", textContent: "改动写进这个模型的运行配置，下次启动生效；保存前自动备份，启动不了就点「恢复上一份」。空着表示用默认值。" }),
      h("div", { class: "row" }, modelSelect(() => go("params"))), form, actions);
    if (!picked) return;
    const name = picked;
    form.append(h("p", { class: "lead", textContent: "读取中…" }));
    const fields = await call("config", name);
    const inputs = [];
    const make = (f) => {
      const id = "f_" + f.key.replace(".", "_");
      let el;
      if (f.kind === "enum" || f.kind === "bool") {
        const choices = f.kind === "bool" ? ["true", "false"] : f.choices;
        el = h("select", { id }, f.common && f.value !== null ? [] : h("option", { value: "", textContent: "默认" }),
          choices.map((c) => h("option", { value: c, textContent: c })));
      } else el = h("input", { id, type: f.kind === "number" ? "number" : "text", step: "any", placeholder: "默认" });
      const initial = f.value === null ? "" : Array.isArray(f.value) ? f.value.join(",") : String(f.value);
      el.value = initial;
      const wrap = h("div", { class: "field" }, h("label", { htmlFor: id, textContent: f.key }), h("p", { textContent: f.help }), el);
      el.addEventListener("input", () => wrap.classList.toggle("changed", el.value !== initial));
      inputs.push({ f, el, initial });
      return wrap;
    };
    form.replaceChildren(h("h2", { textContent: "常用" }), ...fields.filter((f) => f.common).map(make),
      h("details", {}, h("summary", { textContent: "全部参数" }), fields.filter((f) => !f.common).map(make)));
    const collect = () => {
      const out = {};
      for (const { f, el, initial } of inputs) {
        if (el.value === initial) continue;
        const v = el.value;
        out[f.key] = v === "" ? null : f.kind === "bool" ? v === "true" : f.kind === "number" ? Number(v) : v;
      }
      return out;
    };
    const save = async (restart) => {
      const changes = collect();
      if (!Object.keys(changes).length) return toast("没有改动");
      await call("save_config", name, changes, restart);
      toast(restart ? "已保存，正在重启" : "已保存，下次启动生效", "success");
      go("params");
    };
    actions.replaceChildren(
      h("button", { class: "btn primary", textContent: "保存并启动", onclick: () => save(true) }),
      h("button", { class: "btn", textContent: "仅保存", onclick: () => save(false) }),
      h("button", { class: "btn", textContent: "恢复上一份", onclick: async () => { await call("restore_config", name); toast("已恢复", "success"); go("params"); } }));
    actions.style.marginTop = "16px";
  },

  async tune(root) {
    const info = h("pre", { textContent: "读取中…" }), out = h("pre", { class: "console", textContent: "点「看计划」了解会试什么、要多久。" });
    const mode = h("select", { "aria-label": "调优模式" }, h("option", { value: "quick", textContent: "快速（约 20 分钟内）" }), h("option", { value: "thorough", textContent: "深度（最长 2 小时）" }));
    const plan = h("button", { class: "btn", textContent: "看计划" }), go_ = h("button", { class: "btn primary", textContent: "开始调优" });
    const reset = h("button", { class: "btn", textContent: "停用调优结果" }), cancel = h("button", { class: "btn danger", textContent: "取消调优" });
    const name = () => picked;
    plan.onclick = async () => { plan.disabled = true; out.textContent = "生成计划…"; try { out.textContent = await call("tune_plan", name(), mode.value); } finally { plan.disabled = false; } };
    go_.onclick = async () => {
      if (await confirmBox("开始调优", "会先停掉正在运行的模型，然后反复启动、对比参数。\n期间显卡被占满，不要跑别的。随时可以取消。", "开始")) call("tune_start", name(), mode.value);
    };
    reset.onclick = async () => { info.textContent = await call("tune_reset", name()); toast("已处理", "success"); };
    cancel.onclick = () => call("stop");
    root.append(h("h1", { textContent: "自动调优" }),
      h("p", { class: "lead", textContent: "用 Strata 自带的 tune：实测当前设置，一次改一个参数做对比，只保留超过噪声的提升，之后每次启动自动套用。暂未完善：在 Strata 0.1.94 上对部分 Qwen4 自定义模型会失败。" }),
      h("div", { class: "row" }, modelSelect(() => go("tune")), mode, plan, go_, cancel, reset),
      h("h2", { textContent: "输出" }), out, h("h2", { textContent: "当前生效的设置" }), info);
    view.tick = () => {
      const j = S.job;
      cancel.hidden = !(j && j.kind === "tune" && !j.done);
      go_.disabled = busy();
      if (j && j.kind === "tune") { out.textContent = j.lines.join("\n"); if (!j.done) out.scrollTop = out.scrollHeight; }
    };
    if (picked) info.textContent = await call("tune_info", picked);
  },

  async connect(root) {
    let harness = "claude-code";
    const out = h("pre", { class: "console", textContent: "选一个工具，点「预览配置」。预览不会改任何文件。" });
    const snips = h("div"), seg = h("div", { class: "segment" });
    const preview = h("button", { class: "btn primary", textContent: "预览配置", onclick: () => call("connect", harness, "preview") });
    const check = h("button", { class: "btn", textContent: "实测连通（对话 + 工具调用）", onclick: () => call("connect", harness, "check") });
    const write = h("button", { class: "btn", textContent: "写入配置…", onclick: async () => {
      const warn = harness === "claude-code" ? "\n\n注意：这会改 ~/.claude/settings.json，之后你的 Claude Code 会改用本地模型，不再用 Claude。要改回来需要用备份还原。" : "";
      if (await confirmBox(`写入 ${harness} 配置`, "会修改这个工具的配置文件，原文件先备份。建议先预览。" + warn, "写入")) call("connect", harness, "write");
    } });
    root.append(h("h1", { textContent: "接入编程工具" }), h("p", { class: "lead", textContent: "本地模型同时提供 OpenAI 和 Anthropic 两套接口。" }), snips,
      h("h2", { textContent: "一键配置" }), seg, h("div", { class: "row" }, preview, check, write), h("h2", { textContent: "输出" }), out);
    let lastUrl = null;
    const load = async () => {
      const d = await call("snippets");
      seg.replaceChildren(...d.harnesses.map((x) => h("button", { class: "btn sm", textContent: x, "aria-pressed": String(x === harness),
        onclick: (e) => { harness = x; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.target))); } })));
      const entries = Object.entries(d.items);
      snips.replaceChildren(...(entries.length ? entries.map(([k, v]) => h("div", { class: "snip" }, h("span", { textContent: k }), h("pre", { textContent: v }),
        h("button", { class: "btn sm", textContent: "复制", onclick: () => copy(v) }))) : [h("div", { class: "empty", textContent: "启动一个模型后，这里显示它的地址和示例代码。" })]));
    };
    view.tick = () => {
      const url = S.server ? S.server.url + S.server.model : "";
      if (url !== lastUrl) { lastUrl = url; load(); }
      preview.disabled = write.disabled = busy() || !S.server;
      check.disabled = busy() || !running();
      const j = S.job;
      if (j && (j.kind === "connect" || j.kind === "write")) out.textContent = j.lines.join("\n") || "运行中…";
    };
  },

  async bench(root) {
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
  },

  logs(root) {
    const pre = h("pre", { class: "log", tabIndex: 0 });
    const filter = h("input", { type: "text", placeholder: "过滤，如 error / done", "aria-label": "过滤日志" });
    const raw = h("input", { type: "checkbox" }), follow = h("input", { type: "checkbox", checked: true });
    let offset = -1, lines = [], loading = false;
    const paint = () => {
      const q = filter.value.toLowerCase();
      pre.textContent = lines.filter((l) => (raw.checked || !/\[strata\] raw( ids)?:/.test(l)) && l.toLowerCase().includes(q)).join("\n") || "（没有匹配的日志）";
      if (follow.checked) pre.scrollTop = pre.scrollHeight;
    };
    const pull = async () => {
      if (loading) return;
      loading = true;
      try {
        const d = await call("log", offset);
        if (d.offset < offset) { offset = -1; lines = []; return; }
        offset = d.offset;
        if (d.text) { lines = lines.concat(d.text.replace(/\n$/, "").split("\n")).slice(-3000); paint(); }
      } finally { loading = false; }
    };
    filter.oninput = paint; raw.onchange = paint; follow.onchange = paint;
    root.append(h("h1", { textContent: "实时日志" }), h("div", { class: "row" }, filter,
      h("label", { class: "switch" }, follow, "自动滚动"), h("label", { class: "switch" }, raw, "显示模型原始输出"), h("span", { class: "grow" }),
      h("button", { class: "btn", textContent: "复制当前内容", onclick: () => copy(pre.textContent) }),
      h("button", { class: "btn", textContent: "打开日志文件夹", onclick: () => call("open", "logs") })), h("div", { style: "height:10px" }), pre);
    paint(); view.tick = pull;
  },

  update(root) {
    const ver = h("div", { class: "readouts" }), found = h("p", { class: "lead" });
    const check = h("button", { class: "btn", textContent: "检查更新", onclick: () => call("check_updates") });
    const up = h("button", { class: "btn primary", textContent: "立即升级", onclick: async () => {
      if (await confirmBox("升级 Strata", "会停掉当前模型，下载并验证新版本，完成后重新启动它。\n旧版本保留，可以回退。", "升级")) call("upgrade");
    } });
    const back = h("button", { class: "btn danger", textContent: "回退引擎到上一版", onclick: async () => {
      if (await confirmBox("回退引擎", "切回上一次升级前保留的引擎版本，并关闭自动升级。", "回退")) call("rollback_engine");
    } });
    const out = h("pre", { class: "console", textContent: "升级过程会显示在这里。" });
    const auto = h("input", { type: "checkbox", onchange: (e) => call("setting", "auto_update", e.target.checked) });
    const boot = h("input", { type: "checkbox", onchange: (e) => call("setting", "autostart", e.target.checked) });
    root.append(h("h1", { textContent: "更新与设置" }), ver, found, h("div", { class: "row" }, check, up, back),
      h("h2", { textContent: "设置" }),
      h("label", { class: "switch" }, auto, "自动升级（每天检查，只在没有模型运行时安装）"),
      h("label", { class: "switch" }, boot, "开机启动（缩在托盘）"),
      h("h2", { textContent: "输出" }), out,
      h("p", {}, h("button", { class: "btn sm", textContent: "Strata 官方 GitHub", onclick: () => call("open", "github") })));
    view.tick = () => {
      ver.replaceChildren(readout("引擎", S.versions.engine), readout("Control", S.versions.control), readout("上次检查", S.checkedAt || "-"));
      found.textContent = S.updates.length ? "可升级: " + S.updates.join("，") : S.checkedAt ? "已是最新版本。" : "还没检查过。";
      up.disabled = busy() || !S.updates.length; check.disabled = back.disabled = busy();
      auto.checked = S.autoUpdate; boot.checked = S.autostart;
      const j = S.job;
      if (j && (j.kind === "upgrade" || j.kind === "check")) { out.textContent = j.lines.join("\n"); if (!j.done) out.scrollTop = out.scrollHeight; }
    };
  },
};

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
