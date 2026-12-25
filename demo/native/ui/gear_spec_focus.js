export default function ({ data }) {
  const frame = requestAnimationFrame(() => {
    const name = document.querySelector(`.st-key-gear_spec_name_${data.row} textarea`);
    if (name && document.activeElement !== name) {
      name.focus({ preventScroll: true });
      name.scrollIntoView({ block: "nearest" });
    }
  });
  return () => cancelAnimationFrame(frame);
}
