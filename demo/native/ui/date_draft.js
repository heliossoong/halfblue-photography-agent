// This component lives inside st.form. Its pending value is submitted together
// with the text area and stays available when the date popover unmounts.
export default function ({data, setStateValue}) {
  function update(draft) {
    if (draft?.id === data.id) setStateValue('days', draft.days);
  }
  const receive = (event) => update(event.detail);
  document.addEventListener('halfblue:shoot-date-draft', receive);
  const current = window[Symbol.for('halfblue.shoot-date-draft')];
  if (current?.id === data.id && JSON.stringify(current.days) !== JSON.stringify(data.days)) update(current);
  return () => document.removeEventListener('halfblue:shoot-date-draft', receive);
}
