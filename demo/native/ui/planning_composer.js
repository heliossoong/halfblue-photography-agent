const composerSelector = ".st-key-planning_composer";
const rowSelector = ".st-key-planning_row";
const goalSelector = ".st-key-goal_text textarea";
const guideStorageKey = "halfblue.replay.planning-guide.v1";
let guideState;

function readGuideState() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(guideStorageKey));
    if (saved?.positions && typeof saved.positions === "object") return saved;
  } catch {
    // Rotation can still work within the page if tab storage is unavailable.
  }
  return { event: "", positions: {} };
}

function updateGuide(intro) {
  const heading = intro.querySelector("h1");
  const { guideMode: mode, guideTurn: turn, guides: guideData } = intro.dataset;
  if (!heading || !guideData) return;
  const guides = JSON.parse(guideData);
  const event = `${performance.timeOrigin}:${turn}:${mode}`;
  guideState ??= readGuideState();
  const previous = guideState.positions[mode];
  let position = Number.isInteger(previous) && previous >= 0 && previous < guides.length ? previous : -1;
  if (guideState.event !== event || position === -1) {
    position = (position + 1) % guides.length;
    guideState = { event, positions: { ...guideState.positions, [mode]: position } };
    try {
      sessionStorage.setItem(guideStorageKey, JSON.stringify(guideState));
    } catch {
      // Keep the in-page state when tab storage is unavailable.
    }
  }
  if (heading.textContent !== guides[position]) heading.textContent = guides[position];
}

export default function () {
  const composer = document.querySelector(composerSelector);
  let currentGoal;
  let detach;
  let currentConversation;
  function syncComposer() {
    const root = composer ?? document.querySelector(composerSelector);
    const intro = root?.querySelector(".planning-intro");
    if (intro) {
      updateGuide(intro);
      const conversation = intro.dataset.guideTurn;
      if (currentConversation !== undefined && currentConversation !== conversation) {
        root.closest('[data-testid="stMain"]')?.scrollTo(0, 0);
      }
      currentConversation = conversation;
    }
    const row = root?.querySelector(rowSelector);
    const goal = row?.querySelector(goalSelector);
    if (goal === currentGoal) return;
    detach?.();
    detach = goal ? bindGoal(row, goal) : undefined;
    currentGoal = goal;
  }
  // Native widgets can arrive after this component or be replaced on a rerun.
  const widgets = new MutationObserver(syncComposer);
  widgets.observe(composer ?? document.body, { childList: true, subtree: true });
  syncComposer();

  const modeFocus = new AbortController();
  const modeFocusOptions = { capture: true, signal: modeFocus.signal };
  document.addEventListener("pointerdown", event => {
    if (event.target instanceof Element && event.target.closest(".st-key-response_mode")) {
      document.documentElement.setAttribute("data-mode-pointer-focus", "");
    }
  }, modeFocusOptions);
  document.addEventListener("keydown", () => {
    document.documentElement.removeAttribute("data-mode-pointer-focus");
  }, modeFocusOptions);

  const motionAllowed = window.matchMedia("(prefers-reduced-motion: no-preference)");
  const options = trackPopover(":is(.st-key-planning_add_content, .st-key-chat_add_content)", motionAllowed);
  const settings = trackPopover(".st-key-settings_tabs", motionAllowed);
  const originEditor = ".st-key-origin_editor";
  const originField = 'input[aria-label="出发地点"]';
  const originQueries = new WeakMap();
  document.addEventListener("pointerdown", event => {
    const field = document.activeElement;
    // Closing the portal can unmount the field before its native blur commits the draft.
    if (field?.matches(`${originEditor} ${originField}`) && !field.closest(originEditor).contains(event.target)) {
      field.blur();
    }
  }, modeFocusOptions);
  document.addEventListener("input", event => {
    const field = event.target;
    if (!(field instanceof HTMLInputElement) || !field.matches(originField)) return;
    const status = field.closest(originEditor)?.querySelector(".st-key-origin_status");
    const query = status?.querySelector("[data-origin-query]")?.dataset.originQuery;
    status?.toggleAttribute("data-origin-outdated", query !== field.value.trim());
  }, { signal: modeFocus.signal });
  function syncPopovers() {
    settings.sync();
    const optionsPanel = options.sync();
    const editor = optionsPanel?.querySelector(originEditor);
    const status = editor?.querySelector(".st-key-origin_status");
    const query = status?.querySelector("[data-origin-query]")?.dataset.originQuery;
    // A rerun can paint the server's selection before the native field updates its value.
    if (status && query !== originQueries.get(status)) {
      originQueries.set(status, query);
      status.removeAttribute("data-origin-outdated");
    }

    // Streamlit supplies its own English label for the native upload button.
    const dropzone = optionsPanel?.querySelector('[data-testid="stFileUploaderDropzone"]');
    const buttonLabel = dropzone?.querySelector("button p");
    if (["Upload", "Browse files"].includes(buttonLabel?.textContent)) {
      buttonLabel.textContent = "选择图片或文件";
    }
    const input = dropzone?.querySelector('input[type="file"][aria-label="file upload"]');
    input?.setAttribute("aria-label", "参考内容");
  }
  const popovers = new MutationObserver(syncPopovers);
  popovers.observe(document.body, { childList: true, subtree: true, characterData: true,
    attributeFilter: ["data-origin-query"] });
  syncPopovers();

  return () => {
    widgets.disconnect();
    modeFocus.abort();
    popovers.disconnect();
    settings.dispose();
    options.dispose();
    detach?.();
  };
}

function trackPopover(marker, motionAllowed) {
  const selector = `[data-testid="stPopoverBody"]:not([data-halfblue-popover-exit]):has(${marker})`;
  let livePanel;
  let exitPanel;
  let exitTimer;
  let scrollTop = 0;
  function rememberScroll(event) {
    scrollTop = event.currentTarget.scrollTop;
  }

  function removeExitPanel() {
    window.clearTimeout(exitTimer);
    exitPanel?.remove();
    exitPanel = undefined;
  }

  function sync() {
    const current = document.querySelector(selector);
    if (current === livePanel) return current;
    if (current && exitPanel) removeExitPanel();
    livePanel?.removeEventListener("scroll", rememberScroll);

    // Streamlit removes the native portal on close. Animate a non-interactive copy
    // while the original control handles dismissal, focus and widget state.
    if (!current && livePanel && !livePanel.isConnected && motionAllowed.matches) {
      removeExitPanel();
      exitPanel = livePanel.cloneNode(true);
      exitPanel.setAttribute("data-halfblue-popover-exit", "");
      exitPanel.setAttribute("aria-hidden", "true");
      exitPanel.inert = true;
      exitPanel.querySelectorAll("[id]").forEach(element => element.removeAttribute("id"));
      exitPanel.addEventListener("animationend", removeExitPanel, { once: true });
      document.body.append(exitPanel);
      exitPanel.scrollTop = scrollTop;
      exitTimer = window.setTimeout(removeExitPanel, 220);
    }
    livePanel = current;
    scrollTop = current?.scrollTop ?? 0;
    current?.addEventListener("scroll", rememberScroll, { passive: true });
    return current;
  }

  return {
    sync,
    dispose() {
      livePanel?.removeEventListener("scroll", rememberScroll);
      removeExitPanel();
    },
  };
}

function bindGoal(row, goal) {
  const listeners = new AbortController();
  const { signal } = listeners;
  let composing = false;

  goal.setAttribute("enterkeyhint", "send");
  goal.addEventListener("compositionstart", () => { composing = true; }, { signal });
  goal.addEventListener("compositionend", () => { composing = false; }, { signal });
  goal.addEventListener("blur", () => { composing = false; }, { signal });
  goal.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
    // Some browsers report the Enter that confirms an IME candidate as key code 229.
    if (composing || event.isComposing || event.keyCode === 229 || event.defaultPrevented) return;
    event.preventDefault();
    event.stopPropagation();
    const send = row.querySelector(".st-key-generate_plan button:enabled");
    if (!event.repeat) send?.click();
  }, { capture: true, signal });

  return () => listeners.abort();
}
