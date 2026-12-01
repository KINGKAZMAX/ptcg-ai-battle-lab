'use strict';

const REPO = 'https://github.com/KINGKAZMAX/ptcg-ai-battle-lab';
const CARD_DB = 'https://www.pokemon.com/us/pokemon-tcg/pokemon-cards/series';
const TRAINING_GUIDE = REPO + '/blob/main/docs/library/05-deck-training.md';
const types = {metal:'金属', dragon:'龙', psychic:'超能力', lightning:'雷', fighting:'斗', grass:'草', darkness:'恶', water:'水', colorless:'无色'};
const extraDecks = {general:'通用', framework:'团队框架', 'meta-router':'Meta Router', rmy:'Mega Lopunny / RMY'};
const categories = {ai_competition:'Kaggle AI 赛道', world_championship:'世界赛', season:'赛季', regional_calendar:'地区与国际赛'};
const states = {active:'进行中', completed:'已结束', reference:'官方资料', needs_verification:'待核验', upcoming:'即将开始'};
const byId = id => document.getElementById(id);
const repoURL = path => REPO + '/blob/main/' + path;
const seq = value => String(value).padStart(2, '0');
const localLabels = {...extraDecks};
const collections = {decks:[], covers:{}, downloads:{items:[]}, workflow:[], gallery:[]};
const dialog = byId('detail');
let modalRoute = '';

function node(tag, text, cssClass) {
  const element = document.createElement(tag);
  if (text !== undefined && text !== null) element.textContent = text;
  if (cssClass) element.className = cssClass;
  return element;
}

function link(label, url, cssClass) {
  const element = node('a', label, cssClass);
  try {
    const target = new URL(url, location.href);
    if (target.protocol === 'https:' || target.origin === location.origin) element.href = target.href;
  } catch { /* An unavailable source remains a readable label. */ }
  return element;
}

function downloadLink(label, path, cssClass) {
  const anchor = link(label, path, cssClass);
  anchor.download = path.split('/').pop();
  return anchor;
}

function filters(id, entries, onChange) {
  const parent = byId(id);
  parent.replaceChildren();
  for (const [value, label] of [['all', '全部'], ...entries]) {
    const button = node('button', label, 'chip');
    button.type = 'button';
    button.dataset.value = value;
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

function openDetail(route, ...content) {
  modalRoute = route;
  byId('detail-content').replaceChildren(...content);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

function navigate(route) {
  if (location.hash !== route) history.pushState(null, '', route);
  syncRoute();
}

function routeLink(label, route, cssClass) {
  const anchor = link(label, route, cssClass);
  anchor.addEventListener('click', event => {
    if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      navigate(route);
    }
  });
  return anchor;
}

function deckVariants(deck) {
  return (collections.downloads.items || []).filter(item => item.deck_id === deck.id);
}

function coverFor(deck) {
  return collections.covers[deck.id] || {
    source_url: deck.card_reference || (deck.card ? CARD_DB + '/' + deck.card + '/' : CARD_DB),
    alt: deck.zh + '官方代表图',
    kind: 'representative_character_art'
  };
}

function coverArt(deck, detail = false) {
  const cover = coverFor(deck);
  const art = detail ? node('div', undefined, 'deck-art detail-art') : routeLink('', '#deck/' + deck.id, 'deck-art');
  art.dataset.type = deck.type;
  art.classList.toggle('is-card', cover.kind === 'representative_card_art');
  if (!detail) art.setAttribute('aria-label', '打开 ' + deck.zh + ' 的牌表和训练详情');
  art.append(node('span', '#' + seq(deck.order), 'deck-number'));
  const caption = node('div', undefined, 'cover-source');
  function captionFor(asset, fallback = false) {
    const kind = asset.kind === 'representative_card_art' ? '官方单卡示意' : '官方角色示意';
    caption.replaceChildren(node('span', kind), link('官方来源', asset.source_url || cover.source_url));
    const other = fallback ? cover : cover.alternative;
    if (other?.source_url && other.source_url !== asset.source_url) caption.append(link(fallback ? '原始来源' : '备用来源', other.source_url));
  }
  captionFor(cover);
  if (cover.src) {
    const image = node('img');
    image.alt = cover.alt || deck.zh + '官方代表图';
    image.referrerPolicy = 'no-referrer';
    image.loading = 'eager';
    image.decoding = 'async';
    if (detail || deck.order === 1) image.fetchPriority = 'high';
    let usingAlternative = false;
    image.addEventListener('error', () => {
      if (!usingAlternative && cover.alternative?.src) {
        usingAlternative = true;
        image.src = cover.alternative.src;
        image.alt = cover.alternative.alt || deck.zh + '官方备用代表图';
        art.classList.toggle('is-card', cover.alternative.kind === 'representative_card_art');
        captionFor(cover.alternative, true);
      } else {
        image.hidden = true;
        art.append(node('span', '图片暂不可用，可使用下方官方来源查看。', 'cover-fallback'));
      }
    });
    image.src = cover.src;
    art.append(image);
  } else {
    art.append(node('span', '查看官方角色与卡牌资料', 'cover-fallback'));
  }
  return {art, caption};
}

function relatedLinks(deck) {
  const group = node('div', undefined, 'detail-links');
  if (deck.card) group.append(link('官方核心卡', CARD_DB + '/' + deck.card + '/'));
  if (deck.card_reference) group.append(link('官方卡组资料', deck.card_reference));
  if (deck.file) group.append(link('仓库牌表', repoURL(deck.file)));
  if (deck.agent) group.append(link('Agent 源码', repoURL(deck.agent)));
  if (deck.source) group.append(link('官方数据下载', deck.source));
  if (deck.event) group.append(link('官方世锦赛牌表', deck.event));
  return group;
}

function copyControl(text, label = '复制命令') {
  const button = node('button', label, 'chip');
  button.type = 'button';
  button.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(text); button.textContent = '已复制'; }
    catch { button.textContent = '请选择文字复制'; }
  });
  return button;
}

function trainingCommand(label, code) {
  const block = node('div', undefined, 'command');
  block.append(node('label', label), node('pre', code), copyControl(code));
  return block;
}

function openDeck(deck) {
  const route = '#deck/' + deck.id;
  const visual = coverArt(deck, true);
  const visualColumn = node('div');
  visualColumn.append(visual.art, visual.caption);
  const heading = node('h2', deck.name);
  heading.id = 'detail-title';
  const copy = node('div');
  copy.append(node('span', '#' + seq(deck.order) + ' · ' + (types[deck.type] || deck.type), 'detail-number'), heading,
    node('p', deck.zh, 'detail-zh'), node('p', deck.summary, 'detail-summary'));
  const variants = deckVariants(deck);
  const publicVariant = variants.find(item => item.csv_path);
  const actions = node('div', undefined, 'detail-actions');
  if (publicVariant) actions.append(downloadLink('下载 60 张牌表', publicVariant.csv_path, 'button primary'));
  actions.append(link('本地训练指南', TRAINING_GUIDE, 'button ' + (publicVariant ? 'secondary' : 'primary')));
  if (deck.agent) actions.append(link('查看 Agent', repoURL(deck.agent), 'button secondary'));
  copy.append(actions, relatedLinks(deck));
  const share = copyControl(location.origin + location.pathname + route, '复制卡组链接');
  copy.append(share);
  const hero = node('div', undefined, 'detail-hero');
  hero.append(visualColumn, copy);
  const content = [hero];
  if (variants.length) {
    const downloads = node('section', undefined, 'detail-section');
    downloads.append(node('h3', '牌表与训练入口'));
    for (const variant of variants) {
      const card = node('article', undefined, 'variant');
      card.append(node('h4', variant.name || variant.id),
        node('p', variant.card_count + ' 张 · ' + (variant.access === 'public_bundle' ? '公开研究牌表' : '官方数据，本地恢复')));
      const links = node('div', undefined, 'detail-links');
      if (variant.csv_path) links.append(downloadLink('下载 CSV 牌表', variant.csv_path));
      if (variant.bundle_path) links.append(downloadLink('下载整批公开牌表 JSON（' + collections.downloads.items.filter(item => item.access === 'public_bundle').length + ' 个变体）', variant.bundle_path));
      if (variant.source_path) links.append(link('牌表出处', repoURL(variant.source_path)));
      if (variant.source_url) links.append(link('官方原版来源', variant.source_url));
      if (variant.agent_path) links.append(link('对应 Agent', repoURL(variant.agent_path)));
      card.append(links);
      for (const note of variant.notes || []) card.append(node('p', note, 'detail-note'));
      if (variant.cli) {
        const commands = node('details', undefined, 'commands');
        commands.append(node('summary', '查看本地恢复、采集与训练命令'));
        const labels = {export:'导出牌表', fetch:variant.access === 'official_local' ? '本地恢复官方原版' : '拉取公开牌表', smoke:'运行引擎与合法动作 smoke', collect:'采集本地诊断样本', train:'离线模仿训练'};
        for (const [key, code] of Object.entries(variant.cli)) {
          if (code) commands.append(trainingCommand(labels[key] || key, code));
        }
        card.append(commands);
      }
      downloads.append(card);
    }
    content.push(downloads);
  }
  const composition = publicVariant?.composition || deck.composition;
  if (composition?.length) {
    const cards = node('section', undefined, 'detail-section');
    const list = node('ul', undefined, 'card-counts');
    for (const {id, count} of composition) list.append(node('li', id + ' × ' + count));
    const count = composition.reduce((sum, entry) => sum + entry.count, 0);
    cards.append(node('h3', '牌表构成 · ' + count + ' 张'), node('p', '编号使用比赛模拟器的 cardId。不同研究变体以下载文件为准。', 'detail-note'), list);
    content.push(cards);
  }
  const related = node('section', undefined, 'detail-section');
  related.append(node('h3', '相关工作流与研究图'));
  const relatedGroup = node('div', undefined, 'detail-links');
  for (const item of collections.workflow.filter(item => (item.deck_ids || []).includes(deck.id))) {
    relatedGroup.append(link(item.id + ' ' + item.title, repoURL(item.doc_path)));
  }
  for (const item of collections.gallery.filter(item => (item.deck_slug === 'rmy' ? 'mega-lopunny' : item.deck_slug) === deck.id)) {
    relatedGroup.append(routeLink('图 ' + seq(item.order) + ' · ' + item.title, '#evidence/' + item.id, 'chip'));
  }
  related.append(relatedGroup.childNodes.length ? relatedGroup : node('p', '可从训练指南开始，按当前卡组采集新的对局记录。', 'detail-note'));
  content.push(related);
  const cover = coverFor(deck);
  const credits = node('p', undefined, 'detail-source');
  credits.append('配图：', link(cover.publisher || 'Pokémon 官方', cover.source_url));
  if (cover.terms_url) credits.append(' · ', link('使用条件', cover.terms_url));
  content.push(credits);
  openDetail(route, ...content);
}

function deckCard(deck) {
  const card = node('article', undefined, 'deck-card');
  card.dataset.type = deck.type;
  card.dataset.deckId = deck.id;
  const {art, caption} = coverArt(deck);
  const body = node('div', undefined, 'deck-body');
  const labels = node('div', undefined, 'deck-labels');
  labels.append(node('span', types[deck.type] || deck.type, 'type-tag'), node('span', deck.status, 'deck-status'));
  const title = node('h3', undefined, 'deck-title');
  title.append(routeLink(deck.name, '#deck/' + deck.id));
  body.append(labels, title, node('p', deck.zh, 'local-name'), node('p', deck.summary, 'deck-summary'), caption);
  const actions = node('div', undefined, 'deck-actions');
  actions.append(routeLink('详情与训练', '#deck/' + deck.id, 'button primary'));
  const publicVariant = deckVariants(deck).find(item => item.csv_path);
  actions.append(publicVariant ? downloadLink('下载牌表', publicVariant.csv_path, 'button secondary') :
    routeLink('本地取得牌表', '#deck/' + deck.id, 'button secondary'));
  body.append(actions);
  card.append(art, body);
  return card;
}

function buildDecks({items}) {
  collections.decks = items.slice().sort((a, b) => a.order - b.order);
  for (const item of items) localLabels[item.id] = item.zh;
  byId('deck-count').textContent = items.length;
  const input = byId('deck-search');
  const clear = byId('clear-deck-search');
  let selected = 'all';
  function reset() {
    input.value = '';
    selected = 'all';
    for (const chip of byId('deck-filters').children) chip.setAttribute('aria-pressed', String(chip.dataset.value === 'all'));
    render();
    input.focus();
  }
  function render() {
    const query = input.value.trim().toLocaleLowerCase();
    const requestedNumber = /^#?\d+$/.test(query) ? Number(query.replace('#', '')) : null;
    const cardQuery = /^(?:id|card):\s*(\d+)$/.exec(query);
    const result = collections.decks.filter(item => {
      if (selected !== 'all' && item.type !== selected) return false;
      const variants = deckVariants(item);
      if (cardQuery) return variants.some(variant => (variant.composition || []).some(card => card.id === Number(cardQuery[1])));
      if (requestedNumber !== null) return item.order === requestedNumber;
      return [item.id, item.name, item.zh, item.summary, ...variants.flatMap(variant => [variant.id, variant.name, variant.variant])].join(' ').toLocaleLowerCase().includes(query);
    });
    byId('deck-results').textContent = result.length + ' / ' + items.length + ' 套卡组';
    byId('deck-grid').setAttribute('aria-busy', 'false');
    clear.hidden = !query && selected === 'all';
    show('deck-grid', result, deckCard, '未找到匹配卡组。请尝试中文名称、英文名称或编号，或清除筛选。');
    if (!result.length) {
      const button = node('button', '清除筛选，查看全部卡组', 'button secondary');
      button.type = 'button';
      button.addEventListener('click', reset);
      const wrapper = node('div', undefined, 'empty');
      wrapper.append(button);
      byId('deck-grid').append(wrapper);
    }
  }
  filters('deck-filters', Object.entries(types).filter(([type]) => items.some(item => item.type === type)), value => { selected = value; render(); });
  input.addEventListener('input', render);
  clear.addEventListener('click', reset);
  render();
}

function buildData({categories: groups, items}) {
  byId('source-count').textContent = items.length;
  const labels = Object.fromEntries(groups.map(group => [group.id, group.label]));
  const render = selected => show('data-grid', items.filter(item => selected === 'all' || item.category === selected), item => {
    const card = node('article', undefined, 'resource');
    const links = node('div', undefined, 'detail-links');
    links.append(link('打开官方来源', item.url));
    if (item.local) links.append(link('仓库资料', repoURL(item.local)));
    card.append(node('small', item.id + ' · ' + labels[item.category] + ' · ' + item.lang), node('h3', item.title),
      node('p', item.summary), node('p', item.access), links);
    return card;
  });
  filters('data-filters', groups.map(item => [item.id, item.label]), render);
  render('all');
}

function buildEvents(data) {
  const status = {ok:'已核实', partial:'部分来源已核实', unavailable:'保留上次快照'}[data.status] || data.status;
  const time = data.generated_at ? new Date(data.generated_at).toLocaleString('zh-HK', {timeZone:'Asia/Hong_Kong', dateStyle:'short', timeStyle:'short'}) : '';
  byId('feed-status').textContent = [status, time && time + ' 香港时间', '每日同步'].filter(Boolean).join(' · ');
  function renderCard(item) {
    const card = node('article', undefined, 'event');
    const date = item.date_display || [item.start_date, item.submission_deadline || item.end_date].filter(Boolean).join(' 至 ') || '查看官方日期';
    const text = node('div');
    const label = [categories[item.category], states[item.status], item.location, item.sync_status === 'retained' ? '上次核验资料' : ''].filter(Boolean).join(' · ');
    text.append(node('h3', item.title_zh || item.title), node('small', label));
    if (item.summary_zh) text.append(node('p', item.summary_zh));
    card.append(node('time', date), text, link('官方来源', item.url));
    return card;
  }
  const render = selected => {
    const rows = data.items.filter(item => selected === 'all' || item.category === selected);
    show('event-list', rows.slice(0, 8), renderCard);
    if (rows.length > 8) {
      const more = node('button', '查看全部 ' + rows.length + ' 条赛事', 'chip');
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
  for (const item of data.items) list.append(node('li', item.stage + ' · ' + item.deck + ' · ' + item.player));
  byId('worlds-list').append(list, link('官网完整结果和牌表', data.source_url));
}

function groupFilters(id, rows, deckIds, render) {
  const ids = [...new Set(rows.flatMap(deckIds))];
  ids.sort((a, b) => (collections.decks.find(x => x.id === a)?.order ?? 100) - (collections.decks.find(x => x.id === b)?.order ?? 100));
  filters(id, ids.map(id => [id, localLabels[id] || id]), render);
}

function buildWorkflow(data) {
  collections.workflow = data.items.slice().sort((a, b) => a.number - b.number);
  const render = selected => show('workflow-list', collections.workflow.filter(item => selected === 'all' || (item.deck_ids || []).includes(selected)), item => {
    const detail = node('details', undefined, 'workflow');
    const badges = {current_template:'可复用模板', historical_source:'真实历史资料', verified_audit:'本地审计'};
    detail.append(node('summary', item.id + ' · ' + item.title), node('small', badges[item.status] || item.status), node('p', item.summary));
    if (item.steps?.length) {
      const steps = node('ol');
      for (const step of item.steps) steps.append(node('li', typeof step === 'string' ? step : step.text || step.title));
      detail.append(steps);
    }
    for (const command of item.commands || []) detail.append(trainingCommand(command.label, command.code));
    if (item.prompt_text) detail.append(copyControl(item.prompt_text, '复制 Prompt'), node('pre', item.prompt_text));
    detail.append(link('查看配置、原文与出处', repoURL(item.doc_path)));
    return detail;
  });
  groupFilters('workflow-filters', data.items, item => item.deck_ids || [], render);
  render('all');
}

function openEvidence(item) {
  const image = node('img', undefined, 'detail-image');
  image.src = item.src;
  image.alt = item.alt;
  const heading = node('h2', seq(item.order) + ' · ' + item.title);
  heading.id = 'detail-title';
  const origin = node('p', item.source_project_relative_path || '', 'detail-source');
  openDetail('#evidence/' + item.id, heading, node('span', '历史研究可视化', 'evidence-label'),
    node('p', item.note, 'detail-note'), image, link('打开原图', item.src, 'textlink'), origin);
}

function buildGallery({items}) {
  collections.gallery = items.slice().sort((a, b) => a.order - b.order);
  byId('image-count').textContent = items.length;
  const render = selected => show('gallery-grid', collections.gallery.filter(item => selected === 'all' || item.deck_slug === selected), item => {
    const button = node('button', undefined, 'gallery-card');
    button.type = 'button';
    const image = node('img');
    image.src = item.src;
    image.alt = item.alt;
    image.loading = 'lazy';
    const label = node('span');
    label.append(node('small', seq(item.order) + ' · ' + (localLabels[item.deck_slug] || item.deck_slug)), node('strong', item.title));
    button.append(image, label);
    button.addEventListener('click', () => navigate('#evidence/' + item.id));
    return button;
  });
  groupFilters('gallery-filters', items, item => [item.deck_slug], render);
  render('all');
}

function syncRoute() {
  if (location.hash.startsWith('#deck/')) {
    const deck = collections.decks.find(item => item.id === decodeURIComponent(location.hash.slice(6)));
    if (deck) openDeck(deck);
  } else if (location.hash.startsWith('#evidence/')) {
    const item = collections.gallery.find(item => item.id === decodeURIComponent(location.hash.slice(10)));
    if (item) openEvidence(item);
  } else if (dialog.open) {
    modalRoute = '';
    dialog.close();
  }
}

function buildOfficialCover(cover) {
  const anchor = link('', cover.source_url);
  const image = node('img');
  image.src = cover.src;
  image.alt = cover.alt;
  image.referrerPolicy = 'no-referrer';
  image.decoding = 'async';
  image.addEventListener('error', () => anchor.replaceChildren(node('span', '查看官方公告视频', 'button secondary')));
  anchor.append(image);
  const caption = node('figcaption');
  caption.append(link('Pokémon TCG 官方公告', cover.source_url), ' · ', link('使用条件', cover.terms_url));
  byId('official-cover').replaceChildren(anchor, caption);
}

dialog.addEventListener('close', () => {
  if (location.hash === modalRoute && (modalRoute.startsWith('#deck/') || modalRoute.startsWith('#evidence/'))) {
    history.replaceState(null, '', modalRoute.startsWith('#deck/') ? '#decks' : '#gallery');
  }
  modalRoute = '';
});
window.addEventListener('hashchange', syncRoute);
window.addEventListener('popstate', syncRoute);

async function getJSON(file) {
  const response = await fetch('data/' + file + '.json', {cache:'no-cache'});
  if (!response.ok) throw new Error(file + ': HTTP ' + response.status);
  return response.json();
}

function loadError(file, target) {
  const message = node('p', '资料暂时无法加载。', 'empty');
  message.append(' ', link('查看 GitHub 原文件', repoURL('docs/data/' + file + '.json')));
  byId(target).replaceChildren(message);
}

async function load(file, init, target) {
  try { init(await getJSON(file)); }
  catch (error) { console.warn('Unable to load ' + file, error); loadError(file, target); }
}

async function start() {
  const atlas = Promise.allSettled([getJSON('deck-atlas'), getJSON('deck-covers'), getJSON('deck-downloads')]).then(results => {
    if (results[1].status === 'fulfilled') collections.covers = results[1].value.items || {};
    if (results[2].status === 'fulfilled') {
      collections.downloads = results[2].value;
      if (collections.downloads.batch_path) {
        byId('batch-download').href = collections.downloads.batch_path;
        byId('batch-download').textContent = '下载 ' + collections.downloads.items.filter(item => item.access === 'public_bundle').length + ' 个公开牌表变体';
      }
    }
    if (results[0].status === 'fulfilled') buildDecks(results[0].value);
    else { byId('deck-grid').setAttribute('aria-busy', 'false'); loadError('deck-atlas', 'deck-grid'); }
    syncRoute();
  });
  await Promise.all([
    atlas,
    load('official-cover', buildOfficialCover, 'official-cover'),
    load('official-databases', buildData, 'data-grid'),
    load('competition-updates', buildEvents, 'event-list'),
    load('worlds-2026-masters', buildWorlds, 'worlds-list'),
    atlas.then(() => load('agent-workflows', buildWorkflow, 'workflow-list')),
    atlas.then(() => load('evidence-gallery', buildGallery, 'gallery-grid'))
  ]);
  syncRoute();
}

start();
