const base = new URL('./data/', import.meta.url);
const pounds = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' });
const precision = new Intl.NumberFormat('en-GB', {
  style: 'currency', currency: 'GBP', maximumFractionDigits: 4
});
const count = new Intl.NumberFormat('en-GB');
const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
const monthFormat = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const shortMonthFormat = new Intl.DateTimeFormat('en-GB', { month: 'short', timeZone: 'UTC' });
const monthName = id => monthFormat.format(new Date(id + '-01T00:00:00Z'));
const percent = value => value.toFixed(2) + '%';
const element = id => document.getElementById(id);
const out = (id, text) => { element(id).textContent = text; };
const jan = '2011-01';

async function data(file) {
  const response = await fetch(new URL(file, base));
  if (!response.ok) throw new Error('Analysis data unavailable');
  return response.json();
}

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function row(...cells) {
  const tr = make('tr');
  for (const [tag, value] of cells) {
    const cell = make(tag);
    if (tag === 'th') cell.scope = 'row';
    if (typeof value === 'string') cell.textContent = value;
    else cell.append(...value);
    tr.append(cell);
  }
  return tr;
}

function scenarioMonth(month, excludePair) {
  return excludePair && month.withoutPair ? { id: month.id, ...month.withoutPair } : month;
}

function sortedMonths(months, excludePair) {
  return months.map(month => scenarioMonth(month, excludePair))
    .toSorted((a, b) => b.ratio - a.ratio || a.id.localeCompare(b.id));
}

function rankMonth(months, id, excludePair) {
  return sortedMonths(months, excludePair).findIndex(month => month.id === id) + 1;
}

function buildFeature({ months }) {
  const peak = months.reduce((a, b) => a.ratio >= b.ratio ? a : b);
  out('featured-metric', percent(peak.ratio));
  out('featured-caption', monthName(peak.id) + ' · highest of ' + months.length + ' complete months');
  const bars = element('featured-bars');
  bars.replaceChildren(...months.map(month => {
    const bar = make('li', undefined, month === peak ? 'peak' : '');
    bar.style.setProperty('--height', (month.ratio / peak.ratio * 100) + '%');
    return bar;
  }));
}

function buildCase({ months, pair }) {
  const january = months.find(month => month.id === jan);
  const state = {
    month: jan, excludePair: false, monthData: null, product: null, productPage: 0, linePage: 0
  };
  const period = element('month');
  const scenario = element('scenario');
  const filter = element('product-filter');
  const catalogue = new Map();
  const productsPerPage = 7;
  const linesPerPage = 10;
  const remainingRank = rankMonth(months, jan, true);

  period.replaceChildren(...months.map(month => new Option(monthName(month.id), month.id)));
  element('pair-rows').replaceChildren(...[...pair.positive, ...pair.cancellation].map(line => row(
    ['th', invoiceLabel(line)],
    ['td', count.format(line.quantity) + ' × ' + precision.format(line.unitPrice)],
    ['td', (line.quantity < 0 ? '−' : '+') + precision.format(line.value)]
  )));
  out('pair-detail', 'On 18 January 2011, invoice 541431 recorded 74,215 medium ceramic storage jars at £1.04 each. C541433 recorded the opposite quantity 16 minutes later at the same price.');
  element('pair-comparison').replaceChildren(
    row(['th', 'Positive invoice value'], ['td', pounds.format(january.positiveValue)], ['td', pounds.format(january.withoutPair.positiveValue)]),
    row(['th', 'Cancellation value'], ['td', pounds.format(january.cancellationValue)], ['td', pounds.format(january.withoutPair.cancellationValue)]),
    row(['th', 'Cancellation value as a percentage of positive invoice value'], ['td', percent(january.ratio)], ['td', percent(january.withoutPair.ratio)]),
    row(['th', 'Rank by cancellation percentage'], ['td', '#' + rankMonth(months, jan, false)], ['td', '#' + remainingRank])
  );
  out('adjustment-method', 'For positive value, use six-digit numeric invoices with positive quantity and unit price. For cancellations, use a C-prefixed six-digit invoice with negative quantity and positive unit price. Keep service charges and manual entries where they meet those rules. Exclude zero prices, bad-debt adjustments and other lines outside the two rules. Keep the original row grain and preserve fractional unit prices in the SQL.');

  const charts = [
    buildChart('ratio-chart', 'ratio', Math.max(20, Math.ceil(Math.max(...months.map(month => month.ratio)) / 5) * 5), percent),
    buildChart('value-chart', 'cancellationValue', Math.ceil(Math.max(...months.map(month => month.cancellationValue)) / 50000) * 50000, pounds.format)
  ];

  function buildChart(id, metric, max, format) {
    const axis = make('div', undefined, 'chart-axis');
    const axisFormat = metric === 'ratio' ? value => value + '%' : value => '£' + value / 1000 + 'k';
    axis.setAttribute('aria-hidden', 'true');
    axis.append(make('span', axisFormat(max)), make('span', axisFormat(max / 2)), make('span', metric === 'ratio' ? '0%' : '£0'));
    const grid = make('div', undefined, 'chart-grid');
    grid.style.setProperty('--size', months.length);
    const marks = months.map((month, index) => {
      const shell = make('div', undefined, 'chart-month');
      const button = make('button', undefined, 'chart-button');
      button.type = 'button';
      const bar = make('span', undefined, 'chart-bar');
      bar.setAttribute('aria-hidden', 'true');
      button.append(bar);
      const label = make('span', shortMonthFormat.format(new Date(month.id + '-01T00:00:00Z')));
      label.setAttribute('aria-hidden', 'true');
      button.addEventListener('click', () => selectMonth(month.id));
      button.addEventListener('keydown', event => {
        const movement = { ArrowLeft: -1, ArrowRight: 1, Home: -index, End: months.length - 1 - index }[event.key];
        if (movement === undefined) return;
        event.preventDefault();
        const next = (index + movement + months.length) % months.length;
        selectMonth(months[next].id);
        marks[next].button.focus();
      });
      shell.append(button, label);
      grid.append(shell);
      return { button, bar, month };
    });
    const frame = make('div', undefined, 'chart-frame');
    frame.append(axis, grid);
    element(id).append(frame);
    return () => marks.forEach(({ button, bar, month }) => {
      const selected = month.id === state.month;
      const label = monthName(month.id) + ' · ' + format(scenarioMonth(month, state.excludePair)[metric]);
      button.tabIndex = selected ? 0 : -1;
      button.setAttribute('aria-pressed', String(selected));
      button.setAttribute('aria-label', label);
      button.title = label;
      bar.style.setProperty('--height', (scenarioMonth(month, state.excludePair)[metric] / max * 100) + '%');
    });
  }

  function invoiceLabel(line) {
    const stamp = new Date(line.date + 'Z');
    const minute = line.date.slice(11, 16);
    return [make('span', line.invoice), make('span', dateFormat.format(stamp) + ' ' + minute, 'line-meta'),
      make('span', 'Row ' + count.format(line.workbookRow), 'line-meta')];
  }

  function updateSummary() {
    charts.forEach(update => update());
    period.value = state.month;
    const month = months.find(item => item.id === state.month);
    const display = scenarioMonth(month, state.excludePair);
    const rank = rankMonth(months, state.month, state.excludePair);
    const leaders = sortedMonths(months, state.excludePair).slice(0, 3);
    const chartLabel = state.excludePair ? 'Highest percentages with the January pair excluded' : 'Highest percentages';
    out('chart-ranking', chartLabel + ' · ' + leaders.map(leader => monthName(leader.id) + ' ' + percent(leader.ratio)).join(' · '));
    out('selection-title', monthName(state.month));
    out('positive', pounds.format(display.positiveValue));
    out('cancelled', pounds.format(display.cancellationValue));
    out('share', percent(display.ratio));
    out('invoice-count', count.format(display.cancellationInvoices));
    out('selection-stats', monthName(state.month) + '. Cancellation value as a percentage of positive invoice value: ' + percent(display.ratio)
      + ', rank ' + rank + ' of ' + months.length + '.');
    const invoice = display.largestInvoice;
    out('concentration', 'Rank #' + rank + ' of ' + months.length
      + ' by cancellation percentage. Of ' + count.format(display.cancellationInvoices) + ' cancellation invoices, the largest (' + invoice.invoice
      + ') accounts for ' + percent(invoice.value / display.cancellationValue * 100)
      + ' of cancellation value. The five largest account for ' + percent(display.topFiveShare) + '.');
    element('jan-context').hidden = state.month !== jan;
    out('pair-copy', state.excludePair
      ? 'Without 541431 and C541433, January falls from 19.00% to 8.82% and moves from first to third. Amazon Fee becomes the top stock code.'
      : 'C541433 adds £77,183.60 to cancellation value. Invoice 541431 adds the same amount to positive invoice value. Exclude both to see how much they change the result.');
  }

  function products() {
    const list = state.monthData?.products ?? [];
    if (state.month !== jan || !state.excludePair) return list;
    return list.map(product => {
      const lines = product.lines.filter(line => line.invoice !== 'C541433');
      if (lines.length === product.lines.length) return product;
      const units = lines.reduce((sum, line) => sum + Math.round(line.value * 10000), 0);
      return { ...product, lines, value: units / 10000, lineCount: lines.length, invoiceCount: new Set(lines.map(line => line.invoice)).size };
    }).filter(product => product.lines.length > 0)
      .sort((a, b) => b.value - a.value || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0));
  }

  function renderProducts() {
    const list = products();
    const term = filter.value.trim().toLowerCase();
    const matched = list.map((product, index) => ({ product, rank: index + 1 }))
      .filter(({ product }) => (product.code + ' ' + product.description).toLowerCase().includes(term));
    const rows = matched.slice(state.productPage * productsPerPage, (state.productPage + 1) * productsPerPage);
    const ranking = element('product-ranking');
    ranking.replaceChildren(...rows.map(({ product, rank }) => {
      const item = make('li');
      const button = make('button');
      const label = make('span', product.description || 'No description recorded');
      label.append(make('span', product.code + ' · ' + count.format(product.invoiceCount) + (product.invoiceCount === 1 ? ' invoice' : ' invoices'), 'rank-meta'));
      button.type = 'button';
      button.dataset.code = product.code;
      button.setAttribute('aria-pressed', String(product.code === state.product));
      button.append(make('span', '#' + rank, 'rank-number'), label, make('span', pounds.format(product.value)));
      button.addEventListener('click', event => {
        state.product = product.code;
        state.linePage = 0;
        ranking.querySelectorAll('button').forEach(mark => mark.setAttribute('aria-pressed', String(mark === button)));
        renderLines();
        if (event.detail !== 0 && matchMedia('(max-width: 780px)').matches) {
          element('lines-title').focus();
        }
      });
      item.append(button);
      return item;
    }));
    const max = Math.ceil(matched.length / productsPerPage);
    out('ranking-status', state.monthData
      ? count.format(matched.length) + (term ? ' matching stock codes' : ' stock codes with cancellation value')
      : 'Loading month records…');
    out('products-page', max ? 'Page ' + (state.productPage + 1) + ' of ' + max : 'No results');
    element('products-back').disabled = state.productPage === 0;
    element('products-next').disabled = state.productPage + 1 >= max;
  }

  function renderLines() {
    const product = products().find(item => item.code === state.product);
    element('line-detail').hidden = !product;
    if (!product) {
      out('lines-title', 'Invoice lines');
      out('line-summary', state.monthData ? 'Choose a stock code to see the lines behind its total.' : 'Loading month records…');
      return;
    }
    out('lines-title', product.description || product.code);
    out('line-summary', product.code + ' · ' + product.lineCount + (product.lineCount === 1 ? ' line' : ' lines') + ' in '
      + product.invoiceCount + (product.invoiceCount === 1 ? ' invoice' : ' invoices') + ' · ' + precision.format(product.value) + ' total');
    const visible = product.lines.toSorted((a, b) => b.value - a.value || a.workbookRow - b.workbookRow)
      .slice(state.linePage * linesPerPage, (state.linePage + 1) * linesPerPage);
    element('line-rows').replaceChildren(...visible.map(line => row(
      ['th', invoiceLabel(line)],
      ['td', count.format(Math.abs(line.quantity)) + ' × ' + precision.format(line.unitPrice)],
      ['td', precision.format(line.value)]
    )));
    const max = Math.ceil(product.lines.length / linesPerPage);
    out('lines-page', 'Page ' + (state.linePage + 1) + ' of ' + max);
    element('lines-back').disabled = state.linePage === 0;
    element('lines-next').disabled = state.linePage + 1 >= max;
    element('month-data').href = new URL(state.month + '.json', base);
  }

  let request = 0;
  async function selectMonth(id) {
    const current = ++request;
    state.month = id;
    state.monthData = catalogue.get(id) ?? null;
    state.product = null;
    state.productPage = 0;
    state.linePage = 0;
    filter.value = '';
    updateSummary();
    renderProducts();
    renderLines();
    try {
      if (!state.monthData) {
        const result = await data(id + '.json');
        catalogue.set(id, result);
        if (current !== request) return;
        state.monthData = result;
      }
      state.product = products()[0]?.code ?? null;
      renderProducts();
      renderLines();
    } catch {
      if (current !== request) return;
      out('ranking-status', 'I couldn’t load the invoice lines. Select this month again to retry.');
      out('line-summary', 'The monthly totals are still available above.');
    }
  }

  period.addEventListener('change', () => selectMonth(period.value));
  scenario.addEventListener('change', () => {
    state.excludePair = scenario.checked;
    updateSummary();
    if (state.month === jan) {
      state.product = products()[0]?.code ?? null;
      state.productPage = 0;
      state.linePage = 0;
      filter.value = '';
      renderProducts();
      renderLines();
    }
  });
  filter.addEventListener('input', () => { state.productPage = 0; renderProducts(); });
  element('products-back').addEventListener('click', () => { state.productPage--; renderProducts(); });
  element('products-next').addEventListener('click', () => { state.productPage++; renderProducts(); });
  element('lines-back').addEventListener('click', () => { state.linePage--; renderLines(); });
  element('lines-next').addEventListener('click', () => { state.linePage++; renderLines(); });
  element('try-january').addEventListener('click', () => {
    selectMonth(jan);
    scenario.focus();
  });

  element('load-status').hidden = true;
  element('investigation').hidden = false;
  const story = element('invoice-story');
  const intro = story.parentElement;
  const phoneLayout = matchMedia('(max-width: 700px)');
  function placeStory() {
    const focused = story.contains(document.activeElement) ? document.activeElement : null;
    if (phoneLayout.matches) element('monthly').after(story);
    else if (story.parentElement !== intro) intro.append(story);
    focused?.focus({ preventScroll: true });
  }
  placeStory();
  phoneLayout.addEventListener('change', placeStory);
  selectMonth(jan);
}

try {
  const index = await data('index.json');
  if (element('investigation')) buildCase(index);
  if (element('featured-metric')) buildFeature(index);
} catch {
  if (element('load-status')) out('load-status', 'The explorer couldn’t load. Open the SQL or reload this page from the local preview server.');
}
