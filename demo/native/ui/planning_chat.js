const composerRowSelector = ".st-key-planning_row, .st-key-chat_reply_row";
const goalSelector = ".st-key-planning_row .st-key-goal_text textarea";
const replySelector = ".st-key-chat_dock .st-key-revision_text textarea";
const composerInputSelector = `${goalSelector}, ${replySelector}`;
const citationSelector = ".chat-citations a";

async function copyMessage(button, tools) {
  const text = tools.dataset.text;
  if (!text) return;
  const status = tools.querySelector(".chat-tools-status");
  try {
    await navigator.clipboard.writeText(text);
    button.dataset.copied = "true";
    if (status) status.textContent = "已复制";
    // A new click restarts the confirmation, even if it happens before the first one expires.
    clearTimeout(copyTimers.get(button));
    copyTimers.set(button, setTimeout(() => {
      delete button.dataset.copied;
      if (status) status.textContent = "";
    }, 1500));
  } catch {
    if (status) status.textContent = "复制失败，请重试。";
  }
}

const copyTimers = new WeakMap();

function planningPageReady(marker) {
  if (marker.dataset.chatPage === "thread") {
    return Boolean(document.querySelector('.st-key-chat_thread [class*="st-key-chat_answer_"] > :first-child')
      && document.querySelector(replySelector));
  }
  return Boolean(document.querySelector(".st-key-planning_page .planning-intro h1")
    && document.querySelector(".st-key-planning_page .home-weather-cards")
    && document.getElementById("recent-chats"));
}

function isHostedInCloudShell() {
  if (window.parent === window || !location.pathname.startsWith("/~/+/")) return false;
  try {
    const parentUrl = new URL(window.parent.location.href);
    return parentUrl.origin === location.origin && parentUrl.searchParams.get("embed") !== "true";
  } catch {
    return false;
  }
}

export default function ({ setTriggerValue }) {
  const root = document.documentElement;
  root.toggleAttribute("data-chat-cloud-shell", isHostedInCloudShell());
  const events = new AbortController();
  const { signal } = events;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let lastRoute = "";
  let lastAnchor = "";
  let lastHomeVisit = 0;
  let homeTimer = 0;
  let navFeedbackTimer = 0;
  let lastRequestId = 0;
  let activeDock;
  let activeNav;
  let activeLanding;
  let activeWeather;
  let activeHistory;
  let activeComposer;
  let activeMain;
  let activeInput;
  let lastAnswer;
  let enteredChat = "";
  let revealBatch = "";
  let unrevealedReplies = new Set();
  let composing = false;
  let pending = 0;
  let ratingTools;
  const ratingTimers = new WeakMap();

  function displayRating(tools, value) {
    tools.querySelector('[data-chat-action="feedback"]').dataset.ratingView = value || "both";
    for (const option of tools.querySelectorAll(".chat-rating-menu button")) {
      option.setAttribute("aria-pressed", String(option.dataset.chatAction === "rate-" + value));
    }
  }

  function showRatingMenu(tools, open) {
    const button = tools.querySelector('[data-chat-action="feedback"]');
    const menu = tools.querySelector(".chat-rating-menu");
    button.setAttribute("aria-expanded", String(open));
    menu.setAttribute("aria-hidden", String(!open));
    menu.inert = !open;
    return button;
  }

  function closeRating({ restoreFocus = false } = {}) {
    if (!ratingTools) return;
    const button = showRatingMenu(ratingTools, false);
    ratingTools = undefined;
    if (restoreFocus) button.focus({ preventScroll: true });
  }

  document.addEventListener("click", event => {
    if (event.target.matches?.('[class*="st-key-archived_photos_"] img')) {
      const photo = event.target.closest('[data-testid="stElementContainer"]');
      photo?.querySelector('[data-testid="stElementToolbar"] button')?.click();
      return;
    }
    const citation = event.target.closest?.(citationSelector);
    if (citation) citation.dataset.citationActivated = "";
    const button = event.target.closest?.("[data-chat-action]");
    const tools = button?.closest(".chat-tools");
    if (ratingTools && !ratingTools.contains(event.target)) closeRating();
    if (!tools || button.disabled) return;
    const action = button.dataset.chatAction;
    if (action === "copy") {
      copyMessage(button, tools);
    } else if (action === "feedback") {
      if (ratingTools === tools) {
        closeRating();
        return;
      }
      ratingTools = tools;
      showRatingMenu(tools, true);
    } else if (action === "rate-up" || action === "rate-down") {
      const value = action === "rate-up" ? "up" : "down";
      const feedback = tools.querySelector('[data-chat-action="feedback"]');
      const next = feedback.dataset.ratingView === value ? "" : value;
      displayRating(tools, next);
      closeRating({ restoreFocus: true });
      setTriggerValue("rating", {
        chatId: tools.dataset.chatId,
        index: Number(tools.dataset.messageIndex),
        key: tools.dataset.messageKey,
        value: next,
      });
      // A rejected write leaves the old server value in place.
      clearTimeout(ratingTimers.get(tools));
      ratingTimers.set(tools, setTimeout(() => {
        if (tools.isConnected) displayRating(tools, tools.dataset.rating);
      }, 600));
    }
  }, { signal });

  document.addEventListener("pointerover", event => {
    const citation = event.target.closest?.(citationSelector);
    if (citation && !citation.contains(event.relatedTarget)) delete citation.dataset.citationActivated;
  }, { signal });

  document.addEventListener("focusout", event => {
    const citation = event.target.closest?.(citationSelector);
    if (citation && event.relatedTarget) delete citation.dataset.citationActivated;
  }, { signal });

  document.addEventListener("focusin", event => {
    if (ratingTools && !ratingTools.contains(event.target)) closeRating();
    const target = event.target;
    const thread = target.closest?.(".st-key-chat_thread");
    const scrollport = thread?.closest('[data-testid="stMain"]');
    if (!scrollport || target.closest(".st-key-chat_dock")) return;
    const bounds = target.getBoundingClientRect();
    const top = scrollport.getBoundingClientRect().top
      + (Number.parseFloat(getComputedStyle(scrollport).scrollPaddingTop) || 0);
    const bottom = (activeDock?.getBoundingClientRect().top ?? innerHeight) - 8;
    if (bounds.top < top) scrollport.scrollBy(0, bounds.top - top);
    else if (bounds.bottom > bottom) scrollport.scrollBy(0, bounds.bottom - bottom);
  }, { signal });

  function viewportInset() {
    const viewport = window.visualViewport;
    const inset = viewport ? Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop) : 0;
    root.style.setProperty("--chat-keyboard-inset", inset + "px");
  }
  window.visualViewport?.addEventListener("resize", viewportInset, { signal });
  window.visualViewport?.addEventListener("scroll", viewportInset, { signal });
  viewportInset();

  function alignHistory() {
    const cards = activeWeather?.querySelector(".home-weather-cards-grid");
    if (!activeLanding || !cards) return;
    const tail = activeLanding.getBoundingClientRect().bottom - cards.getBoundingClientRect().bottom;
    root.style.setProperty("--chat-landing-tail", tail + "px");
  }

  function positionComposer() {
    const surface = activeComposer?.querySelector(".st-key-planning_surface");
    if (!surface?.offsetHeight || !activeMain || !activeNav) return;
    const slot = activeComposer.parentElement.getBoundingClientRect();
    const composer = activeComposer.getBoundingClientRect();
    const field = surface.getBoundingClientRect();
    const viewportTop = activeMain.getBoundingClientRect().top;
    const naturalTop = slot.top - viewportTop + activeMain.scrollTop;
    const fieldCenter = naturalTop + (field.top - composer.top) + field.height / 2;
    const currentLift = Number.parseFloat(getComputedStyle(activeComposer).getPropertyValue("--photo-landing-default-lift"));
    if (!Number.isFinite(currentLift)) return;
    // Center the input on the upper third, with room for the page controls above it.
    const safeLift = Math.min(0, activeNav.getBoundingClientRect().bottom - viewportTop + 1 - naturalTop);
    const lift = Math.max(safeLift, Math.min(currentLift, activeMain.clientHeight / 3 - fieldCenter));
    activeComposer.style.setProperty("--photo-landing-lift", lift + "px");
  }

  function positionWeather() {
    const weather = activeWeather?.closest(".st-key-planning_weather");
    const cards = activeWeather?.querySelector(".home-weather-cards-grid");
    const historyEnd = activeHistory?.querySelector(".chat-history-empty")
      ?? activeHistory?.querySelector(".st-key-chat_history_list > :nth-child(6)")
      ?? activeHistory?.querySelector(".st-key-chat_history_list > :last-child");
    if (!cards?.offsetHeight || !weather || !historyEnd || !activeMain || !activeComposer) return;
    const viewportOffset = activeMain.scrollTop - activeMain.getBoundingClientRect().top;
    const cardsBounds = cards.getBoundingClientRect();
    const weatherBounds = activeWeather.getBoundingClientRect();
    const naturalTop = weather.getBoundingClientRect().top + viewportOffset
      + cardsBounds.top - weatherBounds.top;
    const composerBottom = activeComposer.getBoundingClientRect().bottom + viewportOffset;
    // Use the initial history rows to keep the weather steady while the rest are expanded.
    const groupHeight = weatherBounds.bottom - cardsBounds.top + 32
      + historyEnd.getBoundingClientRect().bottom - activeHistory.getBoundingClientRect().top;
    const target = Math.max(activeMain.clientHeight * 2 / 3 - groupHeight / 2, composerBottom + 12);
    activeWeather.style.setProperty("--photo-weather-shift", target - naturalTop + "px");
  }

  function balanceComposerAboveWeather() {
    const cards = activeWeather?.querySelector(".home-weather-cards-grid");
    const guide = activeComposer?.querySelector(".planning-intro");
    const modes = activeComposer?.querySelector('.st-key-response_mode [role="radiogroup"]');
    if (!cards?.offsetHeight || !guide?.offsetHeight || !modes?.offsetHeight || !activeMain || !activeNav) return;
    if (getComputedStyle(cards).gridTemplateColumns.trim().split(/\s+/).length > 2) return;
    // Refer to the top of the page so scrolling doesn't move the composer within it.
    const navBottom = activeNav.getBoundingClientRect().bottom - activeMain.scrollTop;
    const topGap = guide.getBoundingClientRect().top - navBottom;
    const bottomGap = cards.getBoundingClientRect().top - modes.getBoundingClientRect().bottom;
    const lift = Number.parseFloat(activeComposer.style.getPropertyValue("--photo-landing-lift"));
    if (Number.isFinite(lift)) {
      activeComposer.style.setProperty("--photo-landing-lift", lift + (bottomGap - topGap) / 2 + "px");
    }
  }

  function positionLanding() {
    positionComposer();
    positionWeather();
    balanceComposerAboveWeather();
    alignHistory();
  }

  // Defer layout writes until the frame after WebKit delivers resize observations.
  const layoutSize = new ResizeObserver(schedule);

  const inputSizes = new WeakMap();
  function sizeInput(input) {
    const row = input?.closest(composerRowSelector);
    const width = row?.clientWidth;
    if (!width) return;
    const measured = inputSizes.get(input);
    if (measured?.width === width && measured.value === input.value) return;
    inputSizes.set(input, { width, value: input.value });

    const scrollTop = input.scrollTop;
    // Measure at the inline width so expanding the text does not move it back
    // when it happens to fit on one line across the full composer.
    row.removeAttribute("data-composer-multiline");
    input.style.removeProperty("--composer-input-height");
    const multiline = input.scrollHeight > input.clientHeight;
    if (multiline) {
      row.setAttribute("data-composer-multiline", "");
      input.style.setProperty("--composer-input-height", `${input.scrollHeight}px`);
    }
    input.scrollTop = scrollTop;
  }

  function clearNavigationFeedback() {
    window.clearTimeout(navFeedbackTimer);
    delete root.dataset.photoPreviewView;
    delete root.dataset.photoNavRequest;
  }

  // Form text stays in memory per composer, including navigation before the form is submitted.
  const textDrafts = new Map();
  let draftInput;
  let draftToken;
  let draftScope;
  function syncDraft() {
    const marker = document.querySelector("[data-composer-draft]");
    const row = marker?.closest(composerRowSelector);
    const input = row?.querySelector("textarea");
    const draftId = marker?.dataset.composerDraft;
    if (!input || !draftId || (draftToken === draftId && draftInput === input)) return;
    const scope = marker.dataset.composerScope;
    const saved = textDrafts.get(draftId) ?? (draftScope && draftScope !== scope ? "" : undefined);
    draftScope = scope;
    draftToken = draftId;
    draftInput = input;
    if (saved !== undefined && input.value !== saved) {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(input, saved);
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }

  function revealReplies(marker, chatPage) {
    const freshReplies = marker.dataset.freshReplies;
    if (!freshReplies || chatPage !== "thread") return;
    if (freshReplies !== revealBatch) {
      revealBatch = freshReplies;
      unrevealedReplies = new Set(freshReplies.split(" "));
    }
    if (!unrevealedReplies.size) return;
    for (const tools of document.querySelectorAll(".st-key-chat_thread .chat-tools-assistant")) {
      if (tools.dataset.chatId !== marker.dataset.chatId || !unrevealedReplies.delete(tools.dataset.messageKey)) continue;
      const answer = tools.closest('[class*="st-key-chat_answer_"]');
      if (reducedMotion.matches || !answer) continue;
      const blocks = [...answer.children].flatMap(block => {
        const paragraphs = block.querySelector(".chat-reply-paragraphs");
        return paragraphs ? [...paragraphs.children] : [block];
      });
      for (const [index, block] of blocks.entries()) {
        block.animate?.([{ opacity: 0 }, { opacity: 1 }], {
          id: "halfblue-reply-reveal", duration: 240, delay: Math.min(index * 36, 108),
          easing: "ease-out", fill: "backwards",
        });
      }
    }
  }

  function enterNewChat(marker, dock) {
    const { chatId, enteringFromHome } = marker.dataset;
    if (!chatId || enteredChat === chatId || enteringFromHome !== "true") return;
    const firstMessage = document.querySelector(".st-key-chat_thread .st-key-chat_bubble_0");
    const composer = dock?.querySelector(".st-key-chat_composer_surface");
    if (!firstMessage || !composer) return;
    enteredChat = chatId;
    if (reducedMotion.matches) return;
    for (const element of [firstMessage, composer]) {
      element.animate?.([
        { opacity: 0.35, transform: "translateY(10px)" },
        { opacity: 1, transform: "none" },
      ], { id: "halfblue-chat-entrance", duration: 260, easing: "cubic-bezier(.2,.7,.3,1)" });
    }
  }

  function sync() {
    const marker = document.getElementById("halfblue-chat-state");
    if (!marker) return;
    if (root.dataset.photoNavRequest && Number(marker.dataset.navigationId) >= Number(root.dataset.photoNavRequest)) {
      clearNavigationFeedback();
    }
    syncDraft();
    const activeView = root.dataset.photoPreviewView ?? marker.dataset.view;
    const { chatId, chatTurns, homeVisit } = marker.dataset;
    const chatPage = activeView === "plan" ? marker.dataset.chatPage : "other";
    const route = activeView + ":" + chatPage + ":" + chatId;
    const changedPage = lastRoute !== route;
    if (changedPage) closeRating();
    revealReplies(marker, chatPage);
    root.dataset.chatPage = chatPage;
    const dock = document.querySelector(".st-key-chat_dock");
    if (dock !== activeDock) {
      if (activeDock) layoutSize.unobserve(activeDock);
      if (dock) layoutSize.observe(dock);
      activeDock = dock;
    }
    const nav = document.querySelector(".st-key-top_nav");
    if (nav !== activeNav) {
      if (activeNav) layoutSize.unobserve(activeNav);
      if (nav) layoutSize.observe(nav);
      activeNav = nav;
    }
    const dockHeight = dock?.getBoundingClientRect().height;
    if (dockHeight) root.style.setProperty("--chat-dock-height", Math.ceil(dockHeight) + "px");
    if (activeView === "plan" || activeView === "gear") {
      const navBounds = nav?.getBoundingClientRect();
      if (navBounds?.height && getComputedStyle(nav).position === "fixed") {
        root.style.setProperty("--chat-nav-bottom", Math.ceil(navBounds.bottom) + "px");
      }
    } else if (changedPage) {
      root.style.removeProperty("--chat-nav-bottom");
    }
    const landing = document.querySelector(".st-key-planning_landing");
    const weather = document.querySelector(".home-weather-cards");
    if (landing !== activeLanding || weather !== activeWeather) {
      if (activeLanding) layoutSize.unobserve(activeLanding);
      if (activeWeather) layoutSize.unobserve(activeWeather);
      activeLanding = landing;
      activeWeather = weather;
      if (landing) layoutSize.observe(landing);
      if (weather) layoutSize.observe(weather);
    }
    const history = document.querySelector(".st-key-chat_history");
    if (history !== activeHistory) {
      if (activeHistory) layoutSize.unobserve(activeHistory);
      activeHistory = history;
      if (history) layoutSize.observe(history);
    }
    const composer = landing?.querySelector(".st-key-planning_composer");
    const main = composer?.closest('[data-testid="stMain"]');
    if (composer !== activeComposer || main !== activeMain) {
      if (activeComposer) layoutSize.unobserve(activeComposer);
      if (activeMain) layoutSize.unobserve(activeMain);
      activeComposer = composer;
      activeMain = main;
      if (composer) layoutSize.observe(composer);
      if (main) layoutSize.observe(main);
    }
    positionLanding();
    sizeInput(document.querySelector(goalSelector));
    const input = document.querySelector(replySelector);
    if (input !== activeInput) {
      input?.setAttribute("enterkeyhint", "send");
      activeInput = input;
      composing = false;
    }
    sizeInput(input);
    // Open at the start of a new conversation, then follow later turns.
    // Expanding an answer or resizing preserves the reader's position.
    const anchor = route + ":" + chatTurns;
    if (chatPage === "thread" && lastAnchor !== anchor) {
      const latest = document.querySelector(".st-key-chat_thread .st-key-chat_user_" + (Number(chatTurns) - 1));
      const answers = document.querySelectorAll('.st-key-chat_thread [class*="st-key-chat_answer_"]');
      const answer = answers[answers.length - 1];
      if (latest && answer && dock && (latest.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING)) {
        lastAnswer?.removeAttribute("data-chat-latest");
        answer.dataset.chatLatest = "";
        lastAnswer = answer;
        root.style.setProperty("--chat-user-height", Math.ceil(latest.getBoundingClientRect().height) + "px");
        lastAnchor = anchor;
        if (Number(chatTurns) === 1) {
          latest.closest('[data-testid="stMain"]')?.scrollTo({ top: 0, behavior: "instant" });
        } else {
          latest.scrollIntoView({ block: "start", behavior: "instant" });
        }
      }
    } else if (chatPage !== "thread") {
      lastAnchor = "";
      if (changedPage) document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
    }
    if (chatPage === "thread") enterNewChat(marker, dock);
    if (chatPage === "home" && Number(homeVisit) > lastHomeVisit && !homeTimer) {
      // Wait for Streamlit to finish restoring the main scrollport after navigation.
      homeTimer = window.setTimeout(() => {
        homeTimer = 0;
        const current = document.getElementById("halfblue-chat-state");
        if (current?.dataset.chatPage !== "home" || current.dataset.homeVisit !== homeVisit
            || (root.dataset.photoPreviewView ?? current.dataset.view) !== "plan") return;
        lastHomeVisit = Number(homeVisit);
        document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
      }, 160);
    }
    lastRoute = route;
  }

  function schedule() {
    if (!pending) pending = requestAnimationFrame(() => { pending = 0; sync(); });
  }
  const updates = new MutationObserver(schedule);
  updates.observe(document.body, {
    childList: true, subtree: true, attributes: true,
    attributeFilter: ["data-view", "data-navigation-id", "data-chat-page", "data-chat-id", "data-chat-turns", "data-home-visit",
      "data-fresh-replies", "data-entering-from-home"],
  });
  // Keep the current page visible until the destination is ready.
  document.addEventListener("click", event => {
    const button = event.target.closest?.(".st-key-top_nav .st-key-nav_plan button:enabled");
    const marker = document.getElementById("halfblue-chat-state");
    if (!button || !marker) return;
    event.preventDefault();
    event.stopImmediatePropagation();

    const visible = root.dataset.photoPreviewView ?? marker.dataset.view;
    const newConversation = marker.dataset.chatPage === "thread";
    if (root.dataset.photoNavRequest) return;
    if (visible === "plan") {
      document.querySelector('.st-key-header_settings button[aria-expanded="true"]')?.click();
      if (!newConversation) {
        document.querySelector('[data-testid="stMain"]')?.scrollTo({ top: 0, behavior: "instant" });
        return;
      }
    }

    const id = Math.max(Number(marker.dataset.navigationId) || 0, lastRequestId) + 1;
    lastRequestId = id;
    root.dataset.photoNavRequest = String(id);
    if (!newConversation && planningPageReady(marker)) {
      if (marker.dataset.chatPage === "home") {
        // Returning to the same landing content should not replay the intro animation.
        document.querySelector(".st-key-planning_page .planning-intro")?.setAttribute("data-photo-revisited", "");
      }
      root.dataset.photoPreviewView = "plan";
    }
    window.clearTimeout(navFeedbackTimer);
    navFeedbackTimer = window.setTimeout(() => {
      clearNavigationFeedback();
      schedule();
    }, 6000);
    schedule();
    setTriggerValue("navigation", { id, view: "plan" });
  }, { capture: true, signal });
  document.addEventListener("input", event => {
    if (event.target === draftInput && draftToken) textDrafts.set(draftToken, draftInput.value);
    if (event.target.matches?.(composerInputSelector)) sizeInput(event.target);
  }, { signal });
  document.addEventListener("compositionstart", event => {
    if (event.target.matches?.(replySelector)) composing = true;
  }, { signal });
  document.addEventListener("compositionend", event => {
    if (event.target.matches?.(replySelector)) composing = false;
  }, { signal });

  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && ratingTools) {
      closeRating({ restoreFocus: true });
      event.preventDefault();
      return;
    }
    if (event.target.matches?.(replySelector) && event.key === "Enter" && !event.shiftKey
        && !event.altKey && !event.ctrlKey && !event.metaKey && !event.defaultPrevented
        && !event.isComposing && !composing && event.keyCode !== 229) {
      event.preventDefault();
      event.stopPropagation();
      if (!event.repeat) document.querySelector(".st-key-chat_dock .st-key-update_plan button:enabled")?.click();
      return;
    }
  }, { capture: true, signal });

  sync();
  return () => {
    closeRating();
    events.abort();
    updates.disconnect();
    layoutSize.disconnect();
    cancelAnimationFrame(pending);
    clearTimeout(homeTimer);
    clearNavigationFeedback();
    delete root.dataset.chatPage;
    root.style.removeProperty("--chat-dock-height");
    root.style.removeProperty("--chat-keyboard-inset");
    root.style.removeProperty("--chat-nav-bottom");
    root.style.removeProperty("--chat-landing-tail");
    activeComposer?.style.removeProperty("--photo-landing-lift");
    activeWeather?.style.removeProperty("--photo-weather-shift");
    root.style.removeProperty("--chat-user-height");
    lastAnswer?.removeAttribute("data-chat-latest");
  };
}
