"use strict";
RENDER.logs = function (root) {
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
};
