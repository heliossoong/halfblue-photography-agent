// A read/write IndexedDB transaction serializes competing edits to a conversation.
let connection;
const channelName = "halfblue.replay.changes.20261201";
const toneKey = "halfblue.replay.tone.v1";
const page = window[Symbol.for("halfblue.chat.page.v1")] ??= {
  rows: new Map(), completed: new Map(), temporary: false
};
const completed = page.completed;
const temporaryWarning = "此页面暂时无法使用浏览器存储。可以继续查看示例，本次更改在刷新后会消失。";
const clearConflict = "对话已更新，本次未清除。请查看最新记录后重新确认。";

function openStore() {
  if (!connection) {
    connection = new Promise((resolve, reject) => {
      const request = indexedDB.open("halfblue.replay.home.20261201", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("threads", {keyPath: "thread.id"});
      request.onsuccess = () => {
        const db = request.result;
        if (page.temporary) { db.close(); return; }
        db.onversionchange = () => { db.close(); connection = null; };
        resolve(db);
      };
      request.onblocked = () => reject(new Error("History database is in use."));
      request.onerror = () => reject(request.error);
    }).catch(error => { connection = null; throw error; });
  }
  return connection;
}

function allThreads(db) {
  return new Promise((resolve, reject) => {
    const request = db.transaction("threads").objectStore("threads").getAll();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function installExamples(db, {version, ids, additions}) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction("threads", "readwrite");
    const store = tx.objectStore("threads");
    tx.oncomplete = () => resolve();
    tx.onabort = () => reject(tx.error);
    const request = store.getAllKeys();
    request.onsuccess = () => {
      const keys = new Set(request.result);
      const fresh = !keys.has(version);
      const hasExamples = ids.some(id => keys.has(id));
      const addedIds = new Set(additions.flatMap(group => group.ids));
      const groups = [{version, ids: ids.filter(id => !addedIds.has(id))}, ...additions];
      for (const group of groups) {
        const installed = keys.has(group.version);
        if (installed && !group.pinned) continue;
        // An older replay may have kept the installation marker after the visitor cleared the cases.
        if (group.pinned || fresh || hasExamples) {
          for (const id of group.ids) {
            if (!keys.has(id)) store.add({thread: {id}, version: group.version, public_example: group.version});
          }
        }
        if (!installed) store.add({thread: {id: group.version}, version: group.version, example_installation: true});
      }
    };
  });
}

class Conflict extends Error {}

async function readRows(examples) {
  if (!page.temporary) {
    try {
      const db = await openStore();
      const versions = [examples?.version, ...(examples?.additions ?? []).map(group => group.version)];
      const release = versions.join("|");
      if (examples?.ids.length && page.exampleRelease !== release) {
        page.exampleInstallation = installExamples(db, examples);
        page.exampleRelease = release;
      }
      await page.exampleInstallation;
      const rows = (await allThreads(db)).filter(row =>
        !row.example_installation && (!row.public_example || versions.includes(row.public_example)));
      page.rows = new Map(rows.map(row => [row.thread.id, row]));
    } catch {
      page.temporary = true;
    }
  }
  // Keep the recordings navigable even when browser storage is unavailable.
  for (const group of examples?.additions ?? []) {
    if (!group.pinned) continue;
    for (const id of group.ids) {
      if (!page.rows.has(id)) page.rows.set(id, {thread: {id}, version: group.version, public_example: group.version});
    }
  }
  return Array.from(page.rows.values()).filter(row => examples.ids.includes(row.thread?.id));
}

// Only ratings and replay preferences need to survive a reload.
async function storeChange(op) {
  if (op.kind !== "save") return storePersistent(op);
  const { id, guided, preferences, messages } = op.thread;
  await storePersistent({ ...op, thread: {
    id, guided, preferences,
    messages: messages.map(({message_id, rating}) => ({message_id, rating}))
  }});
}

async function storePersistent(op) {
  if (!page.temporary) {
    try {
      await write(await openStore(), op);
      return;
    } catch (error) {
      if (error instanceof Conflict) throw error;
      page.temporary = true;
    }
  }
  if (op.kind === "clear") {
    const targets = Object.entries(op.targets);
    if (targets.some(([id, version]) => page.rows.has(id) && page.rows.get(id).version !== version)) {
      throw new Conflict(clearConflict);
    }
    for (const [id] of targets) page.rows.delete(id);
    return;
  }
  const row = page.rows.get(op.chat_id);
  if (row?.version === op.id || (op.kind === "delete" && !row)) return;
  if ((row?.version ?? null) !== op.base) throw new Conflict("对话已更改，请在最新版本上重试。");
  if (op.kind === "delete") page.rows.delete(op.chat_id);
  else page.rows.set(op.chat_id, {version: op.id, thread: op.thread});
}

function write(db, op) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction("threads", "readwrite");
    const store = tx.objectStore("threads");
    let conflict;
    tx.oncomplete = () => resolve();
    tx.onabort = () => reject(conflict || tx.error);
    if (op.kind === "clear") {
      // A mismatch aborts this transaction, including deletes already issued.
      for (const [id, version] of Object.entries(op.targets)) {
        const lookup = store.get(id);
        lookup.onsuccess = () => {
          if (conflict || !lookup.result) return;
          if (lookup.result.version !== version) {
            conflict = new Conflict(clearConflict);
            tx.abort();
            return;
          }
          store.delete(id);
        };
      }
      return;
    }
    const request = store.get(op.chat_id);
    request.onsuccess = () => {
      const row = request.result;
      if (row?.version === op.id || (op.kind === "delete" && !row)) return;
      if ((row?.version ?? null) !== op.base) {
        conflict = new Conflict("这段对话已在另一个标签页修改或删除，请查看最新记录后重试。");
        tx.abort();
        return;
      }
      if (op.kind === "delete") store.delete(op.chat_id);
      else store.put({version: op.id, thread: op.thread});
    };
  });
}

function routeWindow() {
  // Streamlit Community Cloud runs the app in a same-origin iframe and
  // keeps the visitor's query string on the wrapper URL.
  if (window.parent !== window && location.pathname.startsWith("/~/+/")) {
    try {
      if (window.parent.location.origin === location.origin) return window.parent;
    } catch { /* A cross-origin embed owns its address bar. */ }
  }
  return window;
}

const routeHost = routeWindow();

function currentRoute() {
  const url = new URL(routeHost.location.href);
  const legacy = url.searchParams.get("showcase");
  const routes = page.legacyRoutes;
  if (legacy && routes && Object.hasOwn(routes, legacy)) {
    if (!url.searchParams.has("chat")) url.searchParams.set("chat", routes[legacy]);
    for (const key of ["showcase", "step", "choice", "result"]) url.searchParams.delete(key);
    routeHost.history.replaceState(routeHost.history.state, "", url);
  }
  return url.searchParams.get("chat");
}

function changeRoute(id, replace = false) {
  if (currentRoute() === id) return;
  const url = new URL(routeHost.location.href);
  if (id === null) url.searchParams.delete("chat");
  else url.searchParams.set("chat", id);
  const history = routeHost.history;
  if (replace) history.replaceState(history.state, "", url);
  else history.pushState(history.state, "", url);
}

export default function ({parentElement, data, setStateValue}) {
  const host = parentElement.host || parentElement;
  let active = true;
  let generation = 0;
  let channel;
  try { channel = new BroadcastChannel(channelName); } catch { /* Storage events also wake other tabs. */ }
  const op = data?.operation;
  page.legacyRoutes = data?.examples?.legacyRoutes;

  const toneEdit = data?.toneEdit;
  if (toneEdit && toneEdit.id !== page.lastToneEdit) {
    page.lastToneEdit = toneEdit.id;
    page.tone = toneEdit.value;
    try { localStorage.setItem(toneKey, page.tone); } catch { /* Keep this page's choice. */ }
  }

  function send(message) {
    try { page.tone = localStorage.getItem(toneKey) ?? page.tone; } catch { /* Storage is optional. */ }
    message.tone = page.tone ?? null;
    message.toneReceipt = page.lastToneEdit ?? null;
    const signature = JSON.stringify(message);
    if (active && host._halfblueChatSignature !== signature) {
      host._halfblueChatSignature = signature;
      setStateValue("snapshot", message);
    }
  }

  async function publish(receipt) {
    const ticket = ++generation;
    try {
      const rows = await readRows(data?.examples);
      if (!active || ticket !== generation) return;
      // Streamlit may render the idle bridge while the previous component's IDB
      // transaction finishes. Keep the most recently committed receipt on every
      // snapshot, including an idle refresh, until a newer operation completes.
      receipt = page.lastReceipt || receipt || {};
      let error = receipt.error || "";
      const selected = currentRoute();
      if (selected !== null && !rows.some(row => row.thread.id === selected)) {
        changeRoute(null, true);
        error ||= "此浏览器中找不到这段对话，已返回首页。";
      }
      send({rows, route: currentRoute(), readable: true, ...receipt, error: error || (page.temporary ? temporaryWarning : "")});
    } catch {
      if (ticket === generation) send({rows: [], route: currentRoute(), readable: false,
        ...receipt, error: receipt?.error || "无法读取此浏览器的对话记录，请检查网站存储权限。"});
    }
  }

  async function apply() {
    let receipt = completed.get(op.id);
    if (receipt) return publish(receipt);
    receipt = {opId: op.id, failed: false, error: ""};
    try {
      if (op.kind === "save" || op.kind === "delete" || op.kind === "clear") {
        const pinned = (data?.examples?.additions ?? []).filter(group => group.pinned).flatMap(group => group.ids);
        if ((op.kind === "delete" && pinned.includes(op.chat_id)) ||
            (op.kind === "clear" && pinned.some(id => Object.hasOwn(op.targets, id)))) {
          throw new Conflict("演示案例已固定，无法删除。");
        }
        await storeChange(op);
        if (active && !page.temporary) channel?.postMessage(op.id);
        if (active && !page.temporary && !channel) {
          try { localStorage.setItem(channelName, op.id); } catch { /* IndexedDB write has succeeded. */ }
        }
      }
      if (active && op.kind === "delete" && currentRoute() === op.chat_id) changeRoute(null, true);
      if (active && op.kind === "clear" && Object.hasOwn(op.targets, currentRoute())) changeRoute(null, true);
      if (active && (op.kind === "navigate" || op.open) && currentRoute() === op.from) changeRoute(op.chat_id);
    } catch (error) {
      receipt.failed = true;
      receipt.error = error instanceof Conflict ? error.message : "对话未能保存到此浏览器，请检查网站空间与存储权限。";
    }
    if (active) {
      completed.set(op.id, receipt);
      page.lastReceipt = receipt;
      if (completed.size > 64) completed.delete(completed.keys().next().value);
      await publish(receipt);
    }
  }

  const refresh = () => publish(op ? completed.get(op.id) : undefined);
  const onStorage = event => {
    if (event.key === toneKey || event.key === null) page.tone = event.newValue;
    if (event.key === channelName || event.key === toneKey || event.key === null) refresh();
  };
  if (channel) channel.onmessage = refresh;
  window.addEventListener("storage", onStorage);
  routeHost.addEventListener("popstate", refresh);
  window.addEventListener("pageshow", refresh);
  if (op) apply(); else publish();
  return () => {
    active = false;
    channel?.close();
    window.removeEventListener("storage", onStorage);
    routeHost.removeEventListener("popstate", refresh);
    window.removeEventListener("pageshow", refresh);
  };
}
