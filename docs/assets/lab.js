const REPO = 'https://github.com/KINGKAZMAX/ptcg-ai-battle-lab';
const CARD_DB = 'https://www.pokemon.com/us/pokemon-tcg/pokemon-cards/series';
const types = {metal:'金属', dragon:'龙', psychic:'超能力', lightning:'雷', fighting:'斗', grass:'草', darkness:'恶', water:'水', colorless:'无色'};
const extraDecks = {general:'通用', framework:'团队框架', 'meta-router':'Meta Router', rmy:'RMY'};
const categories = {ai_competition:'Kaggle AI 赛道', world_championship:'世界赛', season:'赛季', regional_calendar:'地区与国际赛'};
const states = {active:'进行中', completed:'已结束', reference:'官方资料', needs_verification:'待核验', upcoming:'即将开始'};
const byId = id => document.getElementById(id);
const repoURL = path => `${REPO}/blob/main/${path}`;
const seq = value => String(value).padStart(2, '0');
const localLabels = {...extraDecks};
const collections = {decks:[], workflow:[], gallery:[]};
const dialog = byId('detail');

function node(tag, text, cssClass) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (cssClass) element.className = cssClass;
  return element;
}

function link(label, url, cssClass) {
  const element = node('a', label, cssClass);
  const target = new URL(url, location.href);
  if (target.protocol === 'https:' || target.origin === location.origin) element.href = target.href;
  return element;
}

function filters(id, entries, onChange) {
  const parent = byId(id);
  for (const [value, label] of [['all', '全部'], ...entries]) {
    const button = node('button', label, 'chip');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(value === 'all'));
    button.addEventListener('click', () => {
      for (const chip of parent.children) chip.setAttribute('aria-pressed', String(chip === button));
      onChange(value);
    });
    parent.append(button);
  }
}

function show(id, rows, render, empty = '此分类暂无公开资料。') {
  byId(id).replaceChildren(...(rows.length ? rows.map(render) : [node('p', empty, 'empty')]));
}

function openDetail(title, ...content) {
  const heading = node('h2', title);
  heading.id = 'detail-title';
  byId('detail-content').replaceChildren(heading, ...content);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

function relatedLinks(deck) {
  const group = node('div', undefined, 'detail-links');
  if (deck.card) group.append(link('官方核心卡', `${CARD_DB}/${deck.card}/`));
  if (deck.card_reference) group.append(link('官方核心卡介绍', deck.card_reference));
  if (deck.file) group.append(link('60 张模拟器牌表', repoURL(deck.file)));
  if (deck.agent) group.append(link('Agent 源码', repoURL(deck.agent)));
  if (deck.source) group.append(link('官方数据下载', deck.source));
  if (deck.event) group.append(link('官方世锦赛牌表', deck.event));
  return group;
}

function openDeck(deck) {
  const cards = node('div');
  const related = node('div', undefined, 'detail-links');
  for (const item of collections.workflow.filter(item => item.deck_ids.includes(deck.id))) {
    related.append(link(`${item.id} ${item.title}`, repoURL(item.doc_path)));
  }
  for (const item of collections.gallery.filter(item => item.deck_slug === deck.id)) {
    const control = node('button', `图 ${seq(item.order)} · ${item.title}`, 'chip');
    control.type = 'button';
    control.addEventListener('click', () => openEvidence(item));
    related.append(control);
  }
  openDetail(`${seq(deck.order)} · ${deck.name}`, node('p', deck.summary), relatedLinks(deck), cards, related);
  if (deck.composition?.length) {
    const list = node('ul', undefined, 'card-counts');
    for (const {id, count} of deck.composition) list.append(node('li', `${id} × ${count}`));
    const count = deck.composition.reduce((sum, entry) => sum + entry.count, 0);
    cards.append(node('h3', `牌表构成 · ${count} 张`), node('p', '编号使用比赛模拟器的 cardId。'), list);
  }
}

function deckCard(deck) {
  const button = node('button', undefined, 'deck-card');
  button.type = 'button';
  button.dataset.type = deck.type;
  const footer = node('span', undefined, 'deck-status');
  const arrow = node('span', '→');
  arrow.setAttribute('aria-hidden', 'true');
  footer.append(node('span', deck.status), arrow);
  button.append(node('small', `#${seq(deck.order)}  ·  ${types[deck.type]}`), node('strong', deck.name), node('span', deck.zh, 'local-name'), footer);
  button.addEventListener('click', () => openDeck(deck));
  return button;
}

function buildDecks({items}) {
  collections.decks = items.sort((a, b) => a.order - b.order);
  for (const item of items) localLabels[item.id] = item.zh;
  byId('deck-count').textContent = items.length;
  const input = byId('deck-search');
  let selected = 'all';
  function render() {
    const query = input.value.trim().toLowerCase();
    const requestedNumber = /^#?\d+$/.test(query) ? Number(query.replace('#', '')) : null;
    const result = items.filter(item => (selected === 'all' || item.type === selected) &&
      (requestedNumber === null ? `${item.id} ${item.name} ${item.zh}`.toLowerCase().includes(query) : item.order === requestedNumber));
    byId('deck-results').textContent = `${result.length} 个卡组`;
    show('deck-grid', result, deckCard, '未找到匹配的卡组。');
  }
  filters('deck-filters', Object.entries(types), value => { selected = value; render(); });
  input.addEventListener('input', render);
  render();
}

function buildData({categories: groups, items}) {
  byId('source-count').textContent = items.length;
  const labels = Object.fromEntries(groups.map(group => [group.id, group.label]));
  const render = selected => show('data-grid', items.filter(item => selected === 'all' || item.category === selected), item => {
    const card = node('article', undefined, 'resource');
    const links = node('div', undefined, 'detail-links');
    links.append(link('打开官方来源 ↗', item.url));
    if (item.local) links.append(link('仓库资料 ↗', repoURL(item.local)));
    card.append(node('small', `${item.id} · ${labels[item.category]} · ${item.lang}`), node('h3', item.title),
      node('p', item.summary), node('p', item.access), links);
    return card;
  });
  filters('data-filters', groups.map(item => [item.id, item.label]), render);
  render('all');
}

function buildEvents(data) {
  const status = {ok:'已核实', partial:'部分来源已核实', unavailable:'保留上次快照'}[data.status] || data.status;
  const time = data.generated_at ? new Date(data.generated_at).toLocaleString('zh-HK', {timeZone:'Asia/Hong_Kong', dateStyle:'short', timeStyle:'short'}) : '';
  byId('feed-status').textContent = `${status} · ${time} 香港时间 · 每日同步`;
  function renderCard(item) {
    const card = node('article', undefined, 'event');
    const date = item.date_display || [item.start_date, item.submission_deadline || item.end_date].filter(Boolean).join(' 至 ') || '查看官方日期';
    const text = node('div');
    const label = [categories[item.category], states[item.status], item.location, item.sync_status === 'retained' ? '上次核验资料' : ''].filter(Boolean).join(' · ');
    text.append(node('h3', item.title_zh || item.title), node('small', label));
    if (item.summary_zh) text.append(node('p', item.summary_zh));
    card.append(node('time', date), text, link('官方来源 ↗', item.url));
    return card;
  }
  const render = selected => {
    const rows = data.items.filter(item => selected === 'all' || item.category === selected);
    show('event-list', rows.slice(0, 8), renderCard);
    if (rows.length > 8) {
      const more = node('button', `查看全部 ${rows.length} 条赛事`, 'chip');
      more.type = 'button';
      more.addEventListener('click', () => show('event-list', rows, renderCard));
      byId('event-list').append(more);
    }
  };
  filters('match-filters', Object.entries(categories), render);
  render('all');
}

function buildWorlds(data) {
  const list = node('ul');
  for (const item of data.items) list.append(node('li', `${item.stage} · ${item.deck} · ${item.player}`));
  byId('worlds-list').append(list, link('官网完整结果和牌表 ↗', data.source_url));
}

function groupFilters(id, rows, deckIds, render) {
  const ids = [...new Set(rows.flatMap(deckIds))];
  ids.sort((a, b) => (collections.decks.find(x => x.id === a)?.order ?? 100) - (collections.decks.find(x => x.id === b)?.order ?? 100));
  filters(id, ids.map(id => [id, localLabels[id] || id]), render);
}

function buildWorkflow(data) {
  collections.workflow = data.items.sort((a, b) => a.number - b.number);
  const render = selected => show('workflow-list', data.items.filter(item => selected === 'all' || item.deck_ids.includes(selected)), item => {
    const detail = node('details', undefined, 'workflow');
    const badges = {current_template:'可复用模板', historical_source:'真实历史资料', verified_audit:'本地审计'};
    detail.append(node('summary', `${item.id} · ${item.title}`), node('small', badges[item.status] || item.status), node('p', item.summary));
    if (item.steps?.length) {
      const steps = node('ol');
      for (const step of item.steps) steps.append(node('li', typeof step === 'string' ? step : step.text || step.title));
      detail.append(steps);
    }
    for (const command of item.commands || []) detail.append(node('p', command.label), node('pre', command.code));
    if (item.prompt_text) {
      const copy = node('button', '复制 Prompt', 'chip');
      copy.type = 'button';
      copy.addEventListener('click', async () => {
        try { await navigator.clipboard.writeText(item.prompt_text); copy.textContent = '已复制'; }
        catch { copy.textContent = '可选择下方文字复制'; }
      });
      detail.append(copy, node('pre', item.prompt_text));
    }
    detail.append(link('查看配置、原文与出处 ↗', repoURL(item.doc_path)));
    return detail;
  });
  groupFilters('workflow-filters', data.items, item => item.deck_ids, render);
  render('all');
}

function openEvidence(item) {
  const image = node('img', undefined, 'detail-image');
  image.src = item.src;
  image.alt = item.alt;
  openDetail(`${seq(item.order)} · ${item.title}`, node('p', item.note), image, link('打开原图', item.src, 'textlink'));
}

function buildGallery({items}) {
  collections.gallery = items.sort((a, b) => a.order - b.order);
  byId('image-count').textContent = items.length;
  const render = selected => show('gallery-grid', items.filter(item => selected === 'all' || item.deck_slug === selected), item => {
    const button = node('button', undefined, 'gallery-card');
    button.type = 'button';
    const image = node('img');
    image.src = item.src;
    image.alt = item.alt;
    image.loading = 'lazy';
    const label = node('span');
    label.append(node('small', `${seq(item.order)} · ${localLabels[item.deck_slug] || item.deck_slug}`), node('strong', item.title));
    button.append(image, label);
    button.addEventListener('click', () => openEvidence(item));
    return button;
  });
  groupFilters('gallery-filters', items, item => [item.deck_slug], render);
  render('all');
}

function buildCover(cover) {
  const anchor = link('', cover.source_url, 'cover-art');
  const image = node('img');
  image.src = cover.src;
  image.alt = cover.alt;
  image.fetchPriority = 'high';
  image.addEventListener('error', () => anchor.replaceChildren(node('span', '打开官方封面 ↗', 'button')));
  anchor.append(image);
  const caption = node('figcaption');
  caption.append(link(cover.title, cover.source_url), ' · ', link('使用条件', cover.terms_url));
  byId('official-cover').replaceChildren(anchor, caption);
}

async function load(file, init, target) {
  try {
    const response = await fetch(`data/${file}.json`, {cache: 'no-cache'});
    if (!response.ok) throw new Error(response.status);
    init(await response.json());
  } catch (error) {
    console.error(`Unable to load ${file}`, error);
    const message = node('p', '资料暂时无法加载。', 'empty');
    message.append(' ', link('查看 GitHub 原文件 ↗', repoURL(`docs/data/${file}.json`)));
    byId(target).replaceChildren(message);
  }
}

async function start() {
  const decks = load('deck-atlas', buildDecks, 'deck-grid');
  await Promise.all([
    load('official-cover', buildCover, 'official-cover'),
    load('official-databases', buildData, 'data-grid'),
    load('competition-updates', buildEvents, 'event-list'),
    load('worlds-2026-masters', buildWorlds, 'worlds-list'),
    decks.then(() => load('agent-workflows', buildWorkflow, 'workflow-list')),
    decks.then(() => load('evidence-gallery', buildGallery, 'gallery-grid')),
  ]);
}

start();
