const svgNS = "http://www.w3.org/2000/svg";

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function illustration(icon) {
  const artwork = element("span", "gear-art");
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 112 80");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(svgNS, "use");
  use.setAttribute("href", "#gear-glyph-" + icon);
  svg.append(use);
  artwork.append(svg);
  return artwork;
}

function specList(className, specs) {
  const list = element("dl", className);
  for (const [name, value, pending] of specs) {
    const row = element("div");
    const description = element("dd", "", value);
    if (pending) description.append(element("span", "gear-pending", "待确认"));
    row.append(element("dt", "", name), description);
    list.append(row);
  }
  return list;
}

function sourceLink(url, title) {
  try {
    const parsed = new URL(url);
    if (!["https:", "http:"].includes(parsed.protocol)) return null;
    const link = element("a", "gear-source", title || "查看规格来源");
    link.href = parsed.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  } catch {
    return null;
  }
}

function buildCard(item) {
  const slot = element("div", "gear-card-slot");
  slot.dataset.id = item.id;
  slot.dataset.version = item.version;
  const card = element("details", "gear-card");
  card.dataset.id = item.id;
  const summary = element("summary");
  const heading = element("span", "gear-card-heading");
  const identity = element("span", "gear-identity");
  if (item.kind) identity.append(element("span", "gear-card-kind", item.kind));
  identity.append(element("span", "gear-card-title", item.title));
  const chevron = element("span", "gear-chevron");
  chevron.setAttribute("aria-hidden", "true");
  heading.append(illustration(item.icon), identity, chevron);
  summary.append(heading);

  const detail = element("div", "gear-detail");
  if (item.details.length) detail.append(specList("gear-detail-specs", item.details));
  const links = element("div", "gear-sources");
  for (const [url, title] of item.sources) {
    const link = sourceLink(url, title);
    if (link) links.append(link);
  }
  if (links.childElementCount) detail.append(links);
  card.append(summary, detail);
  const handle = element("button", "gear-card-drag");
  handle.type = "button";
  handle.setAttribute("aria-label", "调整" + item.title + "的顺序，使用方向键移动");
  slot.append(card, handle);
  return slot;
}

export default function ({ parentElement, data, setTriggerValue }) {
  const controls = parentElement.querySelector(".gear-collection-controls");
  const add = controls.querySelector(".gear-add-button");
  const manage = controls.querySelector(".gear-manage-button");
  const editDelete = controls.querySelector(".gear-edit-delete");
  const edit = editDelete.querySelector(".gear-edit-button");
  const remove = editDelete.querySelector(".gear-delete-button");
  const confirm = controls.querySelector(".gear-delete-confirm");
  const keep = confirm.querySelector(".gear-delete-keep");
  const apply = confirm.querySelector(".gear-delete-apply");
  const grid = parentElement.querySelector(".gear-card-grid");
  const caption = parentElement.querySelector(".gear-empty-caption");
  const listeners = new AbortController();
  const listen = (node, event, handler) => node.addEventListener(event, handler, { signal: listeners.signal });
  const slots = () => Array.from(grid.children);
  let submitting = Boolean(data.pending);
  let confirming = false;
  let drag;

  // Leave existing DOM in place across unrelated Streamlit reruns, including focus and open cards.
  const current = new Map(slots().map(slot => [slot.dataset.id, slot]));
  data.items.forEach((item, index) => {
    let slot = current.get(item.id);
    current.delete(item.id);
    if (!slot || slot.dataset.version !== item.version) {
      const next = buildCard(item);
      if (slot) {
        next.firstElementChild.open = slot.firstElementChild.open;
        slot.replaceWith(next);
      }
      slot = next;
    }
    if (grid.children[index] !== slot) grid.insertBefore(slot, grid.children[index] || null);
    const card = slot.firstElementChild;
    const summary = card.querySelector("summary");
    const handle = slot.querySelector(".gear-card-drag");
    handle.hidden = !data.managing || data.items.length < 2;
    if (data.managing) {
      card.open = false;
      summary.setAttribute("role", "checkbox");
      summary.setAttribute("aria-checked", String(card.dataset.selected === "true"));
    } else {
      delete card.dataset.selected;
      summary.removeAttribute("role");
      summary.removeAttribute("aria-checked");
    }
  });
  for (const old of current.values()) old.remove();
  grid.hidden = !data.items.length;
  grid.setAttribute("aria-label", "已保存的" + data.category);
  grid.classList.toggle("is-managing", data.managing);
  caption.textContent = "点击右上角的「添加」，将器材保存到「我的设备」。";
  caption.hidden = Boolean(data.items.length);
  manage.textContent = data.managing ? "完成" : "管理";
  add.hidden = data.managing;
  controls.hidden = false;

  function selectedTargets() {
    return slots()
      .filter(slot => slot.firstElementChild.dataset.selected === "true")
      .map(slot => ({ id: slot.dataset.id, version: slot.dataset.version }));
  }

  function updateControls() {
    const selected = selectedTargets().length;
    manage.disabled = submitting || !data.items.length;
    add.disabled = submitting;
    editDelete.hidden = !data.managing || confirming;
    edit.disabled = submitting || selected !== 1;
    remove.disabled = submitting || !selected;
    confirm.hidden = !data.managing || !confirming;
    apply.disabled = submitting || !selected;
    grid.querySelectorAll(".gear-card-drag").forEach(handle => {
      handle.setAttribute("aria-disabled", String(submitting));
    });
  }

  function publish(kind, fields = {}) {
    if (submitting) return;
    submitting = true;
    updateControls();
    setTriggerValue("action", { kind, category: data.category, ...fields });
  }

  updateControls();
  listen(add, "click", () => publish("add"));
  listen(manage, "click", () => publish(data.managing ? "done" : "manage"));
  listen(edit, "click", () => {
    const [target] = selectedTargets();
    if (target) publish("edit", target);
  });
  listen(remove, "click", () => {
    confirming = true;
    updateControls();
    keep.focus();
  });
  listen(keep, "click", () => {
    confirming = false;
    updateControls();
    remove.focus();
  });
  listen(apply, "click", () => {
    const targets = selectedTargets();
    if (!targets.length) return;
    confirming = false;
    updateControls();
    publish("delete_many", { targets });
  });

  listen(grid, "click", event => {
    const card = event.target.closest(".gear-card");
    if (!data.managing || !card) return;
    event.preventDefault();
    if (submitting) return;
    const selected = card.dataset.selected !== "true";
    card.dataset.selected = String(selected);
    card.querySelector("summary").setAttribute("aria-checked", String(selected));
    confirming = false;
    updateControls();
  });

  function moveSlot(slot, index) {
    if (submitting) return;
    const order = slots();
    const start = order.indexOf(slot);
    if (index === start || index < 0 || index >= order.length) return;
    const focused = document.activeElement;
    order.splice(start, 1);
    order.splice(index, 0, slot);
    grid.insertBefore(slot, order[index + 1] || null);
    if (slot.contains(focused)) focused.focus({ preventScroll: true });
    publish("reorder", { ids: order.map(entry => entry.dataset.id) });
  }

  listen(grid, "keydown", event => {
    const handle = event.target.closest(".gear-card-drag");
    const steps = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 };
    if (!handle || !data.managing || !(event.key in steps)) return;
    event.preventDefault();
    if (submitting) return;
    const slot = handle.closest(".gear-card-slot");
    moveSlot(slot, slots().indexOf(slot) + steps[event.key]);
  });

  const scroller = grid.closest("[data-testid='stMain']");
  function paintDrag() {
    if (!drag?.moving) return;
    const { slot, x, y, startX, startY, startScroll } = drag;
    const scrolled = (scroller?.scrollTop || 0) - startScroll;
    slot.style.setProperty("--gear-drag-x", `${x - startX}px`);
    slot.style.setProperty("--gear-drag-y", `${y - startY + scrolled}px`);
    const target = slots().find(entry => {
      if (entry === slot) return false;
      const bounds = entry.getBoundingClientRect();
      return x >= bounds.left && x <= bounds.right && y >= bounds.top && y <= bounds.bottom;
    });
    if (target !== drag.target) {
      drag.target?.classList.remove("is-drop-target");
      target?.classList.add("is-drop-target");
      drag.target = target;
    }
  }

  function scrollDrag() {
    if (!drag?.moving) return;
    if (scroller) {
      const top = document.querySelector(".st-key-top_nav")?.getBoundingClientRect().bottom || 0;
      const y = drag.y;
      const speed = y < top + 48 ? -10 : y > window.innerHeight - 48 ? 10 : 0;
      const position = scroller.scrollTop;
      scroller.scrollTop += speed;
      if (scroller.scrollTop !== position) paintDrag();
    }
    drag.frame = requestAnimationFrame(scrollDrag);
  }

  listen(grid, "pointerdown", event => {
    const handle = event.target.closest(".gear-card-drag");
    if (!handle || !data.managing || submitting || drag || !event.isPrimary || event.button !== 0) return;
    const slot = handle.closest(".gear-card-slot");
    drag = {
      slot, startX: event.clientX, startY: event.clientY, startScroll: scroller?.scrollTop || 0,
      pointerId: event.pointerId, moving: false,
    };
    handle.setPointerCapture(event.pointerId);
  });

  listen(grid, "pointermove", event => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (!drag.moving) {
      if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 6) return;
      drag.moving = true;
      drag.slot.classList.add("is-dragging");
      drag.frame = requestAnimationFrame(scrollDrag);
    }
    paintDrag();
  });

  function endDrag(event) {
    if (!drag || (event && event.pointerId !== drag.pointerId)) return;
    const { slot, target, frame } = drag;
    drag = undefined;
    if (frame) cancelAnimationFrame(frame);
    slot.classList.remove("is-dragging");
    slot.style.removeProperty("--gear-drag-x");
    slot.style.removeProperty("--gear-drag-y");
    target?.classList.remove("is-drop-target");
    if (target && event?.type === "pointerup") moveSlot(slot, slots().indexOf(target));
  }

  for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) listen(grid, event, endDrag);
  return () => { listeners.abort(); endDrag(); };
}
