"use strict";
RENDER.connect = async function (root) {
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
};
