const normalize = (value) => value.normalize("NFKC").toLowerCase()
  .replaceAll("α", "a").replaceAll("+", "plus").replace(/[^\p{L}\p{N}]/gu, "");

export default function ({ parentElement, data: models, setStateValue }) {
  const root = parentElement.querySelector(".gear-model-picker");
  const search = root.querySelector("#gear-model-search");
  const results = root.querySelector("#gear-model-results");
  const popup = root.querySelector(".gear-model-popup");
  const tabs = root.querySelector(".gear-model-tabs");
  const pages = root.querySelector("#gear-model-page");
  const toggle = root.querySelector(".gear-model-toggle");
  const fallback = root.querySelector(".gear-model-fallback");
  const manual = root.querySelector("#gear-model-manual");
  const listeners = new AbortController();
  const listen = (node, event, handler) => node.addEventListener(event, handler, { signal: listeners.signal });
  let visible = !popup.hidden;
  let active = -1;
  let options = [];
  let tabPages = [];
  let currentTab = -1;
  let manualTimer;

  function publish(catalog, model) {
    const signature = JSON.stringify({ catalog, model });
    if (signature !== root.dataset.published && (model || root.dataset.published)) {
      root.dataset.published = signature;
      setStateValue("selection", { catalog, model });
    }
  }

  function matchingModels() {
    if (root.dataset.chosen || !search.value.trim()) return models;
    const term = normalize(search.value);
    if (!term) return [];
    const exact = models.filter(({ terms }) => terms.includes(term));
    return exact.length ? exact : models.filter(({ terms, group }) =>
      terms.some((alias) => alias.includes(term)) || (group && normalize(group).includes(term)));
  }

  function highlight(index) {
    active = index;
    options.forEach((option, i) => {
      option.classList.toggle("is-active", i === active);
      option.setAttribute("aria-selected", String(i === active));
    });
    const item = options[active];
    if (item) {
      search.setAttribute("aria-activedescendant", item.id);
      item.scrollIntoView({ block: "nearest" });
    } else {
      search.removeAttribute("aria-activedescendant");
    }
  }

  function showOptions(rows) {
    options = rows.map(({ model, note }, i) => {
      const option = document.createElement("div");
      option.id = `gear-model-option-${i}`;
      option.dataset.model = model;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      const name = document.createElement("span");
      name.textContent = model;
      option.append(name);
      if (note) {
        const detail = document.createElement("small");
        detail.textContent = note;
        option.append(detail);
      }
      return option;
    });
    results.replaceChildren(...options);
    results.scrollTop = 0;
    highlight(-1);
  }

  function showTab(index) {
    currentTab = index;
    const current = tabPages[index];
    tabPages.forEach(({ tab, panel }, i) => {
      const selected = i === currentTab;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      panel.hidden = !selected;
    });
    current.panel.append(results);
    showOptions(current.rows);
    current.tab.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  function render() {
    const matches = matchingModels();
    fallback.hidden = !search.value.trim() || matches.length > 0;
    popup.hidden = !visible || !matches.length;
    search.setAttribute("aria-expanded", String(!popup.hidden));
    toggle.setAttribute("aria-label", popup.hidden ? "展开型号列表" : "收起型号列表");
    highlight(-1);
    if (popup.hidden) return;

    tabs.replaceChildren();
    pages.replaceChildren(results);
    tabPages = [];
    currentTab = -1;
    tabs.hidden = matches.some(({ group }) => !group);
    if (tabs.hidden) {
      showOptions(matches);
      return;
    }

    const groups = new Map();
    for (const row of matches) {
      if (!groups.has(row.group)) groups.set(row.group, []);
      groups.get(row.group).push(row);
    }
    tabPages = Array.from(groups, ([name, rows], index) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.id = `gear-model-tab-${index}`;
      tab.dataset.index = String(index);
      tab.setAttribute("role", "tab");
      tab.textContent = name;
      const panel = document.createElement("div");
      panel.id = `gear-model-panel-${index}`;
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      tab.setAttribute("aria-controls", panel.id);
      tabs.append(tab);
      pages.append(panel);
      return { name, rows, tab, panel };
    });
    const preferred = tabPages.findIndex(({ name }) => name === root.dataset.modelGroup);
    showTab(Math.max(preferred, 0));
  }

  function activateTab(index) {
    root.dataset.modelGroup = tabPages[index].name;
    showTab(index);
    tabPages[index].tab.focus();
  }

  function select(model) {
    if (currentTab >= 0) root.dataset.modelGroup = tabPages[currentTab].name;
    root.dataset.chosen = model;
    search.value = model;
    search.focus();
    visible = false;
    render();
    publish(true, model);
  }

  function searchChanged(event) {
    if (event.isComposing) return;
    delete root.dataset.chosen;
    clearTimeout(manualTimer);
    manual.value = "";
    visible = true;
    render();
    publish(false, "");
  }

  function saveManual() {
    clearTimeout(manualTimer);
    if (!fallback.hidden) publish(false, manual.value.trim());
  }

  listen(search, "focus", () => { visible = true; render(); });
  listen(search, "click", () => { if (!visible) { visible = true; render(); } });
  listen(search, "input", searchChanged);
  listen(search, "compositionend", searchChanged);
  listen(search, "keydown", (event) => {
    if (event.isComposing) return;
    if (event.key === "Escape") {
      visible = false;
      render();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!visible) { visible = true; render(); }
      if (!options.length) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      highlight(active === -1 && step === -1 ? options.length - 1
        : (active + step + options.length) % options.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (visible && active >= 0) select(options[active].dataset.model);
      else if (visible && options.length === 1) select(options[0].dataset.model);
      else if (!fallback.hidden) manual.focus();
    }
  });
  listen(toggle, "pointerdown", (event) => event.preventDefault());
  listen(toggle, "click", () => {
    const opening = popup.hidden;
    search.focus();
    visible = opening;
    render();
  });
  listen(tabs, "click", (event) => {
    const tab = event.target.closest("[role=tab]");
    if (tab) activateTab(Number(tab.dataset.index));
  });
  listen(tabs, "keydown", (event) => {
    const { key } = event;
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(key)) {
      event.preventDefault();
      const count = tabPages.length;
      const step = key === "ArrowRight" ? 1 : -1;
      const index = key === "Home" ? 0 : key === "End" ? count - 1 : (currentTab + step + count) % count;
      activateTab(index);
    } else if (key === "ArrowDown" || key === "Escape") {
      event.preventDefault();
      search.focus();
      if (key === "ArrowDown") highlight(0);
      else { visible = false; render(); }
    }
  });
  listen(results, "mousedown", (event) => event.preventDefault());
  listen(results, "click", (event) => {
    const option = event.target.closest("[role=option]");
    if (option) select(option.dataset.model);
  });
  listen(root, "focusout", (event) => {
    if (!root.contains(event.relatedTarget)) { visible = false; render(); }
  });
  listen(manual, "input", (event) => {
    clearTimeout(manualTimer);
    if (!event.isComposing) manualTimer = setTimeout(saveManual, 120);
  });
  listen(manual, "compositionend", saveManual);
  listen(manual, "blur", saveManual);
  listen(manual, "keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); saveManual(); }
  });
  render();
  return () => { listeners.abort(); clearTimeout(manualTimer); };
}
