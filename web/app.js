'use strict';

// Catalog fields are always plain text. Browsing a card never visits its entry.
const words = {
  jump: ['跳到内容', 'Skip to content'],
  refresh: ['刷新', 'Refresh'],
  updated: ['读取于', 'Read at'],
  language: ['Switch to English', '切换至中文'],
  portal: ['工作台门户', 'Workspace'],
  catalog: ['目录', 'Catalog'],
  coverage: ['职责', 'Coverage'],
  flows: ['交接', 'Handoffs'],
  audit: ['检查', 'Checks'],
  total: ['个工作台', 'workbenches'],
  covered: ['项职责有唯一主责', 'uniquely owned'],
  steps: ['条交接', 'handoffs'],
  current: ['目录视图', 'Catalog views'],
  search: ['搜索当前视图', 'Search this view'],
  find: ['搜索名称、别名、职责或交付物', 'Find a name, role or output'],
  results: ['项匹配', 'results'],
  empty: ['暂无工作台', 'Empty catalog'],
  hint: ['登记已有工作台，或在新的空工作区运行 python3 portal.py init --demo', 'Register a workbench or run python3 portal.py init --demo in a new workspace.'],
  noMatch: ['本视图没有匹配项', 'No matches in this view'],
  reset: ['清除搜索', 'Clear search'],
  blankRoles: ['未声明职责', 'No responsibilities declared'],
  blankLinks: ['未声明交接', 'No handoffs declared'],
  clean: ['此次检查没有待处理项', 'No open findings in this check'],
  error: ['读取目录失败，请检查门户服务后刷新。', 'Could not read the catalog. Check the portal service and refresh.'],
  unique: ['唯一主责', 'Unique'],
  gap: ['无主责', 'Gap'],
  overlap: ['多方主责', 'Overlap'],
  candidate: ['待判定', 'Candidate'],
  issue: ['待核对', 'Review'],
  local: ['本地', 'Local'],
  hybrid: ['Hybrid', 'Hybrid'],
  demo: ['示例', 'Demo'],
  detail: ['工作台详情', 'Workbench details'],
  unknown: ['未找到该工作台', 'Workbench not found'],
  close: ['关闭', 'Close'],
  open: ['访问登记入口 ↗', 'Open listed URL ↗'],
  type: ['类型', 'Type'],
  primary: ['主要职责', 'Primary key'],
  also: ['兼任职责', 'Also owns'],
  aliases: ['别名', 'Aliases'],
  output: ['交付物', 'Output'],
  boundary: ['职责边界', 'Boundary'],
  accept: ['验收条件', 'Acceptance'],
  upstream: ['上游来源', 'Receives from'],
  downstream: ['下游去向', 'Delivers to'],
  scope: ['只读目录 · 登记与职责归属不代表服务在线或业务已验收。', 'Read-only catalog · Availability and acceptance require separate verification.'],
  noEntry: ['未提供访问地址', 'No URL provided'],
  duplicate_id: ['工作台 ID 重复，请先核对登记', 'Duplicate ID. Check the registry.'],
  duplicate_domain: ['业务域重复', 'Duplicate domain'],
  missing_receiver: ['接收方尚未登记', 'Missing receiver'],
  missing_manifest: ['缺少工作台清单', 'Missing manifest'],
  manifest_mismatch: ['工作台清单与登记不一致', 'Manifest differs from registration'],
  ambiguous_alias: ['名称或别名有歧义', 'Ambiguous name or alias'],
  unlisted_key: ['职责未列入需求清单', 'Unlisted responsibility'],
  address: ['入口', 'Entry'],
};
const pages = ['catalog', 'coverage', 'flows', 'audit'];
const icons = [
  'M3 5h18v14H3z M3 6l9 7 9-7',
  'M12 20h9 M4 20l4-1L21 6l-4-4L4 15z M14 5l4 4',
  'M2 10L22 2 14 22 11 13z M11 13L22 2',
  'M3 4v17h18 M8 16v-5 M13 16V5 M18 16V8',
  'M4 3h6v7H4z M14 3h6v7h-6z M4 14h6v7H4z M14 14h6v7h-6z',
];
const $ = id => document.getElementById(id);
const dialog = $('detail');
const query = $('query');
const ns = 'http://www.w3.org/2000/svg';
let language = 0;
let page = 'catalog';
let catalog;
let boards;
let flows;
let findings;
let failed = false;
const t = key => words[key][language];
const fold = value => String(value).normalize('NFKC').toLowerCase();

function tag(type, css, text) {
  const node = document.createElement(type);
  if (css) node.className = css;
  if (text != null) node.textContent = text;
  return node;
}

function icon(d) {
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

function link(hash, text, css) {
  const a = tag('a', css, text);
  a.href = '#' + hash;
  return a;
}

function boardLink(id, label) {
  if (!boards.has(id)) return tag('span', 'quiet', id);
  return link('wb=' + encodeURIComponent(id), label ?? displayedName(id));
}

function displayedName(id) {
  return boards.get(id)?.name || id;
}

function tile(item) {
  const a = boardLink(item.id);
  a.className = 'tile';
  const head = tag('div', 'wb');
  const ix = ['signal', 'draft', 'publish-demo', 'review'].indexOf(item.id);
  const mark = tag('span', 'symbol s' + (ix < 0 ? 0 : ix));
  mark.append(icon(icons[ix < 0 ? 4 : ix]));
  const title = tag('div');
  title.append(tag('h2', '', item.name), tag('p', 'id', item.primaryKey));
  head.append(mark, title, icon('M9 5l7 7-7 7'));
  const foot = tag('div', 'bottom');
  const output = tag('span');
  output.append(tag('span', 'label', t('output')), item.deliverable);
  foot.append(output, tag('span', 'chip neutral', t(item.kind)));
  a.replaceChildren(head, tag('p', 'role', item.role), foot);
  return a;
}

function entry(item) {
  if (!item.entry) return null;
  let url;
  try {
    url = new URL(item.entry);
  } catch { return null; }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return null;
  const a = tag('a', 'open', t('open') + ' · ' + url.host);
  a.href = url.href;
  a.rel = 'noopener noreferrer';
  a.target = '_blank';
  return a;
}

function showDetail(id) {
  const body = $('body');
  const item = boards.get(id);
  const name = tag('h2', '', item ? item.name : t(boards.has(id) ? 'duplicate_id' : 'unknown'));
  name.id = 'detail-title';
  body.replaceChildren(name, tag('p', 'id', id));
  if (item) {
    const fields = tag('dl');
    function field(key, value) {
      if (!value) return;
      const val = tag('dd');
      val.append(value);
      fields.append(tag('dt', '', t(key)), val);
    }
    function relatives(up) {
      const lines = tag('div');
      for (const edge of flows) {
        if ((up ? edge.to : edge.from) !== id) continue;
        const part = tag('div');
        part.append(boardLink(up ? edge.from : edge.to), ' · ', edge.artifact);
        lines.append(part);
      }
      if (lines.childElementCount) field(up ? 'upstream' : 'downstream', lines);
    }
    field('type', t(item.kind));
    field('primary', item.primaryKey);
    field('also', item.alsoOwns.join(' / '));
    field('aliases', item.aliases.join(' / '));
    field('output', item.deliverable);
    field('boundary', item.boundary);
    field('accept', item.acceptance);
    relatives(true);
    relatives(false);
    field('address', entry(item) || t('noEntry'));
    body.append(tag('p', 'role', item.role), fields, tag('p', 'quiet', t('scope')));
  }
  $('close').setAttribute('aria-label', t('close'));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  $('close').focus();
}

function coverageRow(item) {
  const line = tag('div', 'row');
  const owners = tag('div', 'links');
  owners.append(...item.ids.map(id => boardLink(id)));
  const state = item.state;
  line.append(tag('code', '', item.key),
    tag('span', 'chip ' + (state === 'unique' ? 'good' : 'warn'), t(state)), owners);
  return line;
}

function handoff(edge) {
  const line = tag('div', 'row transfer');
  const via = tag('code', 'route', edge.artifact);
  via.append(icon('M3 12h18m-7-7 7 7-7 7'));
  line.append(boardLink(edge.from), via, boardLink(edge.to));
  return line;
}

function finding(item) {
  const line = tag('div', 'row');
  const links = tag('div', 'links');
  links.append(...(item.ids || []).map(id => boardLink(id)));
  const label = item.code && Object.hasOwn(words, item.code)
    ? t(item.code) + ' · ' + item.label : item.label;
  line.append(tag('span', 'chip warn', t(item.type)), tag('span', '', label), links);
  return line;
}

function paintList() {
  const views = {
    catalog: [catalog.workbenches, tile, 'empty'],
    coverage: [catalog.coverage.matrix, coverageRow, 'blankRoles'],
    flows: [flows, handoff, 'blankLinks'],
    audit: [findings, finding, 'clean'],
  };
  const [rows, draw, blank] = views[page];
  const terms = fold(query.value.trim()).split(/\s+/).filter(Boolean);
  const matches = rows.filter(item => {
    if (!terms.length) return true;
    const tokens = [item.id, item.name, item.primaryKey, item.role, item.boundary,
      item.acceptance, item.deliverable, item.key, item.state, item.label, item.code,
      item.from, item.to, item.artifact, displayedName(item.to), displayedName(item.from),
      ...(item.aliases || []), ...(item.alsoOwns || []), ...(item.ids || []),
      ...(item.ids || []).map(displayedName)];
    if (item.state) tokens.push(t(item.state));
    if (item.code && Object.hasOwn(words, item.code)) tokens.push(t(item.code));
    const value = fold(tokens.join(' '));
    return terms.every(term => value.includes(term));
  });
  const list = $('list');
  list.className = page;
  $('results').textContent = terms.length ? matches.length + ' ' + t('results') : '';
  list.replaceChildren(...matches.map(draw));
  if (!matches.length) {
    const empty = tag('div', 'empty');
    empty.append(tag('strong', '', terms.length ? t('noMatch') : t(blank)));
    if (terms.length) {
      const reset = tag('button', '', t('reset'));
      reset.onclick = () => { query.value = ''; paintList(); query.focus(); };
      empty.append(reset);
    } else if (page === 'catalog') {
      empty.append(t('hint'));
    }
    list.append(empty);
  }
}

function route() {
  if (!catalog) return;
  const hash = location.hash.slice(1);
  if (hash.startsWith('wb=')) {
    let id;
    try { id = decodeURIComponent(hash.slice(3)); } catch { id = ''; }
    showDetail(id);
  } else {
    dialog.close();
    const target = pages.includes(hash) ? hash : 'catalog';
    if (page !== target) query.value = '';
    page = target;
  }
  query.placeholder = t(page === 'catalog' ? 'find' : 'search');
  query.setAttribute('aria-label', t('search'));
  const links = $('views').children;
  for (const [index, el] of [...links].entries()) {
    if (pages[index] === page) el.setAttribute('aria-current', 'page');
    else el.removeAttribute('aria-current');
  }
}

function render() {
  document.documentElement.lang = language ? 'en' : 'zh-CN';
  document.title = [catalog?.name, 'Workbench Portal'].filter(Boolean).join(' · ');
  document.querySelectorAll('[data-copy]').forEach(el => { el.textContent = t(el.dataset.copy); });
  $('language').textContent = language ? '中文' : 'EN';
  $('language').lang = language ? 'zh-CN' : 'en';
  $('language').setAttribute('aria-label', t('language'));
  $('refresh').setAttribute('aria-label', t('refresh'));
  $('error').hidden = !failed;
  $('error').textContent = failed ? t('error') : '';
  $('workspace').hidden = !catalog;
  $('name').textContent = catalog?.name ?? 'Workbench Portal';
  $('summary').replaceChildren();
  $('checked').textContent = '';
  if (!catalog) return;
  const cov = catalog.coverage;
  const metric = (value, key) => {
    const label = tag('span', 'metric');
    label.append(tag('b', '', value), t(key));
    return label;
  };
  const count = cov.matrix.length;
  $('summary').append(metric(boards.size, 'total'),
    metric(cov.balance.unique + ' / ' + count, 'covered'), metric(flows.length, 'steps'));
  const checked = new Date(catalog.checkedAt);
  if (!Number.isNaN(checked.getTime())) {
    $('checked').dateTime = checked.toISOString();
    $('checked').textContent = t('updated') + ' ' + checked.toLocaleString(language ? 'en-GB' : 'zh-CN', {
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
    });
  }
  $('views').setAttribute('aria-label', t('current'));
  $('views').replaceChildren(...pages.map((p, i) => {
    const a = link(p, t(p));
    const n = [boards.size, count, flows.length, findings.length][i];
    a.append(tag('span', 'count' + (n && p === 'audit' ? ' warn' : ''), n));
    return a;
  }));
  route();
  paintList();
}

async function load() {
  $('refresh').disabled = true;
  try {
    const response = await fetch('api/portal', {cache: 'no-store'});
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (data.schemaVersion !== 1) throw new Error();
    boards = new Map();
    for (const item of data.workbenches) {
      // A conflicting ID must never open an arbitrary entry.
      boards.set(item.id, boards.has(item.id) ? null : item);
    }
    flows = data.workbenches.flatMap(item =>
      item.handoffs.map(edge => ({...edge, from: item.id})));
    findings = [
      ...data.coverage.issues.map(item => ({
        type: 'issue', code: item.code, label: item.code + ' · ' + item.detail, ids: item.ids,
      })),
      ...data.coverage.candidates.map(item => ({type: 'candidate', label: item.name + ' · ' + item.id})),
    ];
    catalog = data;
    failed = false;
    render();
  } catch {
    catalog = null;
    failed = true;
    dialog.close();
    $('list').replaceChildren();
    render();
  } finally {
    $('refresh').disabled = false;
  }
}

$('refresh').onclick = load;
$('language').onclick = () => { language = 1 - language; render(); };
query.addEventListener('input', paintList);
window.addEventListener('hashchange', () => {
  const oldPage = page;
  route();
  if (catalog && page !== oldPage) paintList();
});
$('close').onclick = () => { location.hash = page; };
dialog.addEventListener('cancel', event => {
  event.preventDefault();
  location.hash = page;
});
document.addEventListener('keydown', event => {
  if (event.key === '/' && !event.ctrlKey && !event.altKey && !event.metaKey
      && !event.isComposing && !dialog.open && document.activeElement !== query && catalog) {
    event.preventDefault();
    query.focus();
  }
});
render();
load();
