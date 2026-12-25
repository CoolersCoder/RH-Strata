"use strict";
RENDER.tune = async function (root) {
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
};
