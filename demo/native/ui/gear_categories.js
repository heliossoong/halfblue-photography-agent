export default function ({ parentElement, data, setTriggerValue }) {
  const toolbar = parentElement.querySelector(".gear-compact-categories");
  const current = toolbar.querySelector(".gear-current-category");
  const [before, after] = toolbar.querySelectorAll(".gear-category-more");
  const groups = [before, after];
  const events = new AbortController();
  const { signal } = events;
  const previous = current.textContent;
  const previousLeft = current.getBoundingClientRect().left;
  const { labels, selected, disabled } = data;

  current.textContent = labels[selected];
  for (const group of groups) {
    const summary = group.querySelector("summary");
    const options = group.querySelector(".gear-category-options");
    const buttons = labels.flatMap((label, index) => {
      if (!(group === before ? index < selected : index > selected)) return [];
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.disabled = disabled;
      button.addEventListener("click", () => {
        group.open = false;
        current.focus({ preventScroll: true });
        setTriggerValue("select", index);
      }, { signal });
      return [button];
    });
    options.replaceChildren(...buttons);
    group.hidden = buttons.length === 0;
    group.inert = disabled;
    if (group.hidden || disabled) group.open = false;
    group.addEventListener("keydown", event => {
      if (event.key !== "Escape" || !group.open) return;
      event.preventDefault();
      group.open = false;
      summary.focus({ preventScroll: true });
    }, { signal });
    group.addEventListener("toggle", () => {
      if (group.open) (group === before ? after : before).open = false;
    }, { signal });
  }
  document.addEventListener("pointerdown", event => {
    const path = event.composedPath();
    for (const group of groups) {
      if (group.open && !path.includes(group)) group.open = false;
    }
  }, { signal });

  if (previous && previous !== current.textContent && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const shift = previousLeft - current.getBoundingClientRect().left;
    current.animate([{ transform: `translateX(${shift}px)`, opacity: 0.65 }, { transform: "none", opacity: 1 }], {
      duration: 240, easing: "cubic-bezier(0.22, 0.68, 0.3, 1)",
    });
  }
  return () => events.abort();
}
