"use strict";
RENDER.params = async function (root) {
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
};
