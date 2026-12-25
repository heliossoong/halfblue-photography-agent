export default function ({ parentElement, data }) {
  const title = parentElement.querySelector("h2");
  title.textContent = data.title;
  parentElement.querySelector("use").setAttribute("href", "#gear-glyph-" + data.icon);
  if (title.dataset.entered) return;

  const frame = requestAnimationFrame(() => {
    if (!title.isConnected) return;
    title.dataset.entered = "true";
    const header = document.querySelector(".st-key-top_nav");
    const visibleTop = header?.getBoundingClientRect().bottom || 0;
    const bounds = title.getBoundingClientRect();
    if (bounds.top < visibleTop || bounds.bottom > window.innerHeight) {
      title.closest(".st-key-gear_inventory_panel").scrollIntoView({ block: "start" });
    }
    if (document.activeElement === document.body) title.focus({ preventScroll: true });
  });
  return () => cancelAnimationFrame(frame);
}
