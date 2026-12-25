// Browser-owned storage. Each item has its own revision so unrelated tabs can
// edit different equipment without replacing each other's inventory.
const prefix = "halfblue.replay.gear.v1.";
const orderPrefix = "halfblue.replay.gear.order.v1.";

class GearStorageConflict extends Error {}

function readOrder(key) {
  const raw = localStorage.getItem(key);
  try {
    const order = JSON.parse(raw);
    if (typeof order?.version === "string" && Array.isArray(order.ids) &&
        order.ids.every(id => typeof id === "string")) return order;
  } catch {
    // Order is optional. Ignore invalid entries so the item records remain usable.
  }
  return null;
}

function withLocks(keys, apply, index = 0) {
  if (!navigator.locks || index === keys.length) return apply();
  return navigator.locks.request(keys[index], () => withLocks(keys, apply, index + 1));
}

export default function ({ parentElement, data, setStateValue }) {
  const host = parentElement.host || parentElement;
  let active = true;
  function publish(opId = "", error = "") {
    if (!active) return;
    const rows = [];
    const orders = Object.create(null);
    let readable = true;
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (key?.startsWith(prefix)) {
          const row = JSON.parse(localStorage.getItem(key));
          if (row.item?.id !== key.slice(prefix.length) || typeof row.version !== "string") throw Error();
          rows.push(row);
        } else if (key?.startsWith(orderPrefix)) {
          const order = readOrder(key);
          if (order) orders[key.slice(orderPrefix.length)] = order;
        }
      }
      rows.sort((a, b) => a.item.id.localeCompare(b.item.id));
    } catch {
      readable = false;
      error ||= "无法读取此浏览器的器材仓库。请检查网站存储权限后刷新。";
    }
    const message = { rows, orders, opId, error, readable };
    const signature = JSON.stringify(message);
    if (host.dataset.gearSignature !== signature) {
      host.dataset.gearSignature = signature;
      setStateValue("snapshot", message);
    }
  }

  const op = data?.operation;

  function applyOrder() {
    const key = orderPrefix + op.category;
    const previous = readOrder(key);
    if (previous?.version === op.id) return;
    if ((previous?.version ?? null) !== op.base) {
      throw new GearStorageConflict("器材顺序已在其他标签页更新，请核对后再调整。");
    }
    const ids = [...new Set(op.ids)].filter(id => {
      const row = JSON.parse(localStorage.getItem(prefix + id));
      return row?.item?.category === op.category;
    });
    localStorage.setItem(key, JSON.stringify({ version: op.id, ids }));
  }

  function applyBatchDelete() {
    const keys = [];
    for (const target of op.targets) {
      const key = prefix + target.id;
      const previous = JSON.parse(localStorage.getItem(key));
      if (!previous) continue;
      if (previous.version !== target.version) {
        throw new GearStorageConflict("所选器材已在其他标签页更新，请核对后再移除。");
      }
      keys.push(key);
    }
    keys.forEach(key => localStorage.removeItem(key));
  }

  function applyItem() {
    const key = prefix + op.itemId;
    const previous = JSON.parse(localStorage.getItem(key));
    if (previous?.version === op.id || (!previous && op.kind === "delete")) return;
    if ((previous?.version || null) !== op.base) {
      throw new GearStorageConflict("这件器材已在其他标签页更新。请返回仓库，打开最新资料后再编辑。");
    }
    if (op.kind === "delete") localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify({ version: op.id, item: op.item }));
  }
  async function sync() {
    if (!op) { publish(); return; }
    try {
      if (op.kind === "reorder") {
        await withLocks([orderPrefix + op.category], applyOrder);
      } else if (op.kind === "delete_many") {
        const keys = [...new Set(op.targets.map(target => prefix + target.id))].sort();
        await withLocks(keys, applyBatchDelete);
      } else {
        await withLocks([prefix + op.itemId], applyItem);
      }
      publish(op.id);
    } catch (error) {
      const detail = error instanceof GearStorageConflict ? error.message : "未能保存到此浏览器，请检查网站存储空间与权限。";
      publish(op.id, detail);
    }
  }
  const storageChanged = (event) => {
    if (!op && (event.key === null || event.key.startsWith(prefix) || event.key.startsWith(orderPrefix))) publish();
  };
  function start() {
    if (!document.getElementById("halfblue-shared-styles")) return false;
    window.addEventListener("storage", storageChanged);
    sync();
    return true;
  }
  let styles;
  if (!start()) {
    styles = new MutationObserver(() => {
      if (start()) styles.disconnect();
    });
    styles.observe(document.documentElement, { childList: true, subtree: true });
  }
  return () => {
    active = false;
    styles?.disconnect();
    window.removeEventListener("storage", storageChanged);
  };
}
