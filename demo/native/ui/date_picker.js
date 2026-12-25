const asDate = (iso) => new Date(iso + 'T00:00:00Z');
const isoDate = (day) => day.toISOString().slice(0, 10);
const monthOf = (day) => day.slice(0, 7);
const dateAt = (year, month, day) => new Date(Date.UTC(year, month, day));
const dateLabel = (iso) => {
  const [y, m, d] = iso.split('-').map(Number);
  return y + '年' + m + '月' + d + '日';
};

export default function ({parentElement, data}) {
  const root = parentElement.querySelector('.hb-shoot-dates');
  const summary = root.querySelector('summary');
  const days = root.querySelector('.hb-calendar-days');
  const week = root.querySelector('.hb-calendar-week');
  const heading = root.querySelector('strong');
  const previous = root.querySelector('[data-step="-1"]');
  const next = root.querySelector('[data-step="1"]');
  const listeners = new AbortController();
  const listen = (el, event, fn) => el.addEventListener(event, fn, {signal: listeners.signal});
  const memory = Symbol.for('halfblue.shoot-date-draft');
  const pending = window[memory];
  const selected = new Set(pending?.id === data.id ? pending.days : data.days);
  const extras = new Set(data.extra);
  const ordered = () => Array.from(selected).sort();
  const first = [data.today, ...extras].sort()[0];
  const last = [data.last, ...extras].sort().at(-1);
  let month = root.dataset.month || monthOf(ordered()[0] || data.today);
  function enabled(iso) {
    return (iso >= data.today && iso <= data.last) || extras.has(iso);
  }
  function draw() {
    const values = ordered();
    root.dataset.selection = JSON.stringify(values);
    root.dataset.month = month;
    const [year, m] = month.split('-').map(Number);
    const current = dateAt(year, m - 1, 1);
    const limit = dateAt(year, m, 0).getUTCDate();
    const firstColumn = (current.getUTCDay() + 6) % 7;
    heading.textContent = year + '年' + m + '月';
    const compact = (v) => v === values[0] ? dateLabel(v) : Number(v.slice(5, 7)) + '月' + Number(v.slice(8)) + '日';
    summary.textContent = values.length ? values.map(compact).join('、') : '选择日期';
    summary.setAttribute('aria-label', '拍摄日期，' + (values.map(dateLabel).join('、') || '尚未选择'));
    summary.setAttribute('aria-disabled', String(data.disabled));
    summary.tabIndex = data.disabled ? -1 : 0;
    previous.disabled = month <= monthOf(first);
    next.disabled = month >= monthOf(last);
    const cells = [];
    for (let day = 1; day <= limit; day++) {
      const iso = isoDate(dateAt(year, m - 1, day));
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.date = iso;
      const label = document.createElement('span');
      label.textContent = day;
      button.append(label);
      button.setAttribute('aria-label', dateLabel(iso));
      button.setAttribute('aria-pressed', String(selected.has(iso)));
      if (iso === data.today) button.setAttribute('aria-current', 'date');
      button.disabled = data.disabled || !enabled(iso);
      if (day === 1) button.style.gridColumnStart = String(firstColumn + 1);
      cells.push(button);
    }
    days.replaceChildren(...cells);
  }
  if (!week.childElementCount) {
    week.replaceChildren(...Array.from('一二三四五六日', (letter) => {
      const day = document.createElement('span');
      day.textContent = letter;
      return day;
    }));
  }
  listen(root, 'click', (event) => {
    if (data.disabled) {
      event.preventDefault();
      return;
    }
    const button = event.target.closest('button');
    if (!button || button.disabled) return;
    if (button.dataset.step) {
      const d = asDate(month + '-01');
      month = monthOf(isoDate(dateAt(d.getUTCFullYear(), d.getUTCMonth() + Number(button.dataset.step), 1)));
      draw();
    } else if (button.dataset.date) {
      const iso = button.dataset.date;
      if (selected.has(iso)) selected.delete(iso);
      else selected.add(iso);
      const draft = {id: data.id, days: ordered()};
      // Keep the open popover in sync with the permanently mounted form field.
      // This value belongs to the current tab and server session, including its profile.
      window[memory] = draft;
      document.dispatchEvent(new CustomEvent('halfblue:shoot-date-draft', {detail: draft}));
      draw();
      days.querySelector('[data-date="' + iso + '"]').focus({preventScroll: true});
    }
  });
  listen(root, 'keydown', (event) => {
    if (event.key === 'Escape' && root.open) {
      event.stopPropagation();
      root.open = false;
      summary.focus();
    }
  });
  if (data.disabled) root.open = false;
  draw();
  return () => listeners.abort();
}
