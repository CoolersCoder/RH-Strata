"use strict";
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
