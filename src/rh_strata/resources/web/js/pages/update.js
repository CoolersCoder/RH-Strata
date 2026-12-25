"use strict";
RENDER.update = function (root) {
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
};
