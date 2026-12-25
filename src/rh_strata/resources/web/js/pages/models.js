"use strict";
RENDER.models = function (root) {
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
};
