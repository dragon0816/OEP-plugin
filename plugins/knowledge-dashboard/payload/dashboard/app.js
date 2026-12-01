/* Knowledge dashboard: a static, offline page. Data comes from data.js (window.KD_DATA), written by the
 * compiler. Every render function is pure (data, route, language) -> HTML string, so the page can be checked
 * without a browser. All dynamic text goes through esc(); links only allow http(s). */
(function (root) {
  'use strict';

  var LANGS = ['zh-TW', 'en'];
  var I18N = {
    en: {
      title: 'Knowledge dashboard', dataDate: 'Data date', edition: 'Edition', compiled: 'Compiled',
      map: 'Architecture map', companies: 'Companies', products: 'Products', gaps: 'Spec gaps', changes: 'Latest changes',
      data: 'Data and sources', tree: 'Architecture', levels: 'Levels', children: 'Next level', noChildren: 'No lower levels.',
      companiesHere: 'Companies at this level', noCompanies: 'No companies recorded at this level.',
      technologies: 'Key technologies', noTechnologies: 'No technologies on this level.',
      subtreeHint: '{n} measurement requirements in lower levels.', requirements: 'Measurement requirements',
      noRequirements: 'No measurement requirements.', mapped: 'Products and solutions', noMapped: 'No product meets this requirement yet.',
      specCompare: 'Spec comparison', parameter: 'Parameter', required: 'Required', offered: 'Offered', result: 'Result', note: 'Note',
      basis: 'Basis', reason: 'Reviewer or model note', standard: 'Standard', source: 'Source', sources: 'Sources',
      position: 'Where they work', likely: 'Likely measurement requirements', suggested: 'Suggested product set',
      uncovered: 'Requirements without a matching product', none: 'None', aliases: 'Also known as', website: 'Website',
      covers: 'Covers', specs: 'Specifications', condition: 'Condition', productLine: 'Product line', type: 'Type',
      baseProducts: 'Extends', mappedRequirements: 'Mapped requirements', gapIntro: 'Requirements that no product fully meets. Use them for product planning.',
      noGaps: 'Every requirement has a full match.', bestCandidates: 'Closest candidates', noCandidate: 'No candidate',
      partialOnly: 'Partial matches only', changesIntro: 'Changes since edition {from}.', baseline: 'First compile: no earlier edition to compare.',
      noChanges: 'No changes since the previous edition.', validation: 'Validation report', errors: 'Errors', warnings: 'Warnings',
      noIssues: 'No problems found.', counts: 'Counts', skills: 'Matching Skills', dictionary: 'Parameter dictionary',
      model: 'Model judgment', calls: 'calls', judged: 'judged', pending: 'pending review', selectNode: 'Choose a level on the left.',
      selectCompany: 'Choose a company.', selectProduct: 'Choose a product.', notFound: 'This item is not in the current edition.',
      gap: 'Gap', subtree: 'incl. lower levels', excludedCount: '{n} excluded relation(s) hidden.', reviewNote: 'Unreviewed results are proposals until a reviewer confirms them in OEP.',
      nodes: 'Levels', relations: 'Relations', mappings: 'Mappings', reviewed: 'reviewed'
    },
    'zh-TW': {
      title: '知識庫儀表板', dataDate: '資料日期', edition: '版本', compiled: '編譯時間',
      map: '架構地圖', companies: '公司', products: '產品', gaps: '規格缺口', changes: '最新動態',
      data: '資料與出處', tree: '架構', levels: '層級', children: '下一層', noChildren: '沒有更下層。',
      companiesHere: '這一層的公司', noCompanies: '這一層尚無公司資料。',
      technologies: '關鍵技術', noTechnologies: '這一層沒有關鍵技術。',
      subtreeHint: '下層共有 {n} 項量測需求。', requirements: '量測需求',
      noRequirements: '沒有量測需求。', mapped: '可對應的產品與方案', noMapped: '目前沒有產品符合這項需求。',
      specCompare: '規格比對', parameter: '參數', required: '需求', offered: '產品規格', result: '結果', note: '說明',
      basis: '判定依據', reason: '審核或模型說明', standard: '適用標準', source: '出處', sources: '出處清單',
      position: '所在層級', likely: '可能遇到的量測需求', suggested: '建議產品組合',
      uncovered: '尚無對應產品的需求', none: '無', aliases: '別名', website: '網站',
      covers: '涵蓋', specs: '規格', condition: '條件', productLine: '產品線', type: '類型',
      baseProducts: '適用主機', mappedRequirements: '對應的需求', gapIntro: '目前沒有產品完全符合的量測需求，可作為產品規劃參考。',
      noGaps: '每項需求都有完全符合的產品。', bestCandidates: '最接近的產品', noCandidate: '沒有候選產品',
      partialOnly: '只有部分符合', changesIntro: '相較於版本 {from} 的變更。', baseline: '第一次編譯，沒有可比較的舊版本。',
      noChanges: '和上一版相比沒有變更。', validation: '驗證報告', errors: '錯誤', warnings: '警告',
      noIssues: '沒有發現問題。', counts: '數量', skills: '比對 Skill', dictionary: '參數字典',
      model: '模型判斷', calls: '次呼叫', judged: '筆已判斷', pending: '筆待審核', selectNode: '請從左側選擇一個層級。',
      selectCompany: '請選擇一家公司。', selectProduct: '請選擇一項產品。', notFound: '目前版本沒有這筆資料。',
      gap: '缺口', subtree: '含下層', excludedCount: '已隱藏 {n} 筆已排除的關係。', reviewNote: '未審核的結果僅為提案，須在 OEP 審核確認。',
      nodes: '層級節點', relations: '關係', mappings: '對應', reviewed: '已審核'
    }
  };
  var ENUMS = {
    en: {
      verdict: { full: 'Full match', partial: 'Partial', none: 'No match' },
      status: { confirmed: 'Reviewed', overridden: 'Reviewer override', model: 'Model judgment, unreviewed', precheck: 'Auto precheck, unreviewed' },
      relation: { inferred: 'Inferred', confirmed: 'Confirmed', excluded: 'Excluded' },
      result: { full: 'full', partial: 'partial', none: 'none', missing: 'missing' },
      level: { application: 'Application', system: 'System', rack: 'Rack', module: 'Module', component: 'Component', ic: 'IC', 'power-semiconductor': 'Power semiconductor' },
      type: { instrument: 'Instrument', option: 'Option', software: 'Software', solution: 'Solution' },
      reason: { 'partial-only': 'Partial matches only', 'no-candidate': 'No candidate' },
      change: {
        'company-added': 'New company {label}', 'company-removed': 'Company removed: {label}',
        'requirement-added': 'New requirement {label}', 'requirement-removed': 'Requirement removed: {label}',
        'relation-added': '{company} added at {node} ({after})', 'relation-removed': '{company} removed from {node}',
        'relation-status': '{company} at {node}: {before} → {after}',
        'product-added': 'New product {label}', 'product-removed': 'Product removed: {label}',
        'product-updated': 'Product updated: {label} ({before} → {after})',
        'mapping-added': '{product} now meets {requirement} ({after})', 'mapping-removed': '{product} no longer listed for {requirement}',
        'mapping-changed': '{product} for {requirement}: {before} → {after}',
        'gap-opened': 'New gap: {label}', 'gap-closed': 'Gap closed: {label}'
      }
    },
    'zh-TW': {
      verdict: { full: '完全符合', partial: '部分符合', none: '不符合' },
      status: { confirmed: '已審核', overridden: '審核改判', model: '模型判斷（未審核）', precheck: '程式初判（未審核）' },
      relation: { inferred: '公開推測', confirmed: '已確認', excluded: '已排除' },
      result: { full: '符合', partial: '部分', none: '不符', missing: '缺資料' },
      level: { application: '應用', system: '系統', rack: '機櫃', module: '模組', component: '元件', ic: 'IC', 'power-semiconductor': '功率半導體' },
      type: { instrument: '儀器', option: '選配', software: '軟體', solution: '解決方案' },
      reason: { 'partial-only': '只有部分符合', 'no-candidate': '沒有候選產品' },
      change: {
        'company-added': '新增公司：{label}', 'company-removed': '移除公司：{label}',
        'requirement-added': '新增需求：{label}', 'requirement-removed': '移除需求：{label}',
        'relation-added': '{company} 新增於 {node}（{after}）', 'relation-removed': '{company} 已從 {node} 移除',
        'relation-status': '{company} 在 {node}：{before} → {after}',
        'product-added': '新增產品：{label}', 'product-removed': '移除產品：{label}',
        'product-updated': '產品更新：{label}（{before} → {after}）',
        'mapping-added': '{product} 可對應 {requirement}（{after}）', 'mapping-removed': '{product} 不再對應 {requirement}',
        'mapping-changed': '{product} 對 {requirement}：{before} → {after}',
        'gap-opened': '新的缺口：{label}', 'gap-closed': '缺口已補上：{label}'
      }
    }
  };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fill(template, vars) {
    return template.replace(/\{(\w+)\}/g, function (_, key) { return vars && vars[key] != null ? vars[key] : ''; });
  }
  function tr(lang, key, vars) { return fill((I18N[lang] || I18N.en)[key] || I18N.en[key] || key, vars); }
  function en(lang, group, key) {
    var table = (ENUMS[lang] || ENUMS.en)[group] || {};
    return table[key] || (ENUMS.en[group] || {})[key] || key;
  }
  function txt(value, lang) {
    if (value == null) return '';
    if (typeof value === 'object') return value[lang] || value.en || value['zh-TW'] || '';
    return String(value);
  }
  function safeUrl(url) { return typeof url === 'string' && /^https?:\/\/[^\s"'<>]+$/i.test(url) ? url : null; }
  function link(route, label) { return '<a href="#' + esc(route) + '">' + label + '</a>'; }
  function routeOf(kind, id) { return kind + '/' + encodeURIComponent(id); }
  function badge(cls, label) { return '<span class="badge ' + esc(cls) + '">' + esc(label) + '</span>'; }
  function verdictBadge(lang, verdict) { return badge(verdict, en(lang, 'verdict', verdict)); }
  function reviewBadge(lang, status) {
    var reviewed = status === 'confirmed' || status === 'overridden';
    return badge(reviewed ? 'reviewed' : 'auto', en(lang, 'status', status));
  }
  function empty(text) { return '<p class="empty">' + esc(text) + '</p>'; }

  function nodeName(data, id, lang) { var n = data.tree.nodes[id]; return n ? txt(n.name, lang) : id; }
  function companyName(data, id, lang) { var c = data.companies.companies[id]; return c ? txt(c.name, lang) : id; }
  function productName(data, id, lang) { var p = data.products.products[id]; return p ? txt(p.name, lang) : id; }
  function requirementName(data, id, lang) { var r = data.tree.requirements[id]; return r ? txt(r.name, lang) : id; }
  function paramLabel(data, name, lang) {
    var entry = data.meta.dictionary && data.meta.dictionary.parameters[name];
    return entry ? txt(entry.label, lang) || name : name;
  }
  function num(value) { return typeof value === 'number' ? String(Math.round(value * 10000) / 10000) : String(value); }

  function paramText(data, entry, lang) {
    var unit = entry.unit ? ' ' + entry.unit : '';
    var label = paramLabel(data, entry.parameter, lang);
    var value;
    if (entry.values) value = entry.values.join(', ');
    else if (entry.min != null && entry.max != null) value = num(entry.min) + ' – ' + num(entry.max) + unit;
    else if (entry.min != null) value = '≥ ' + num(entry.min) + unit;
    else if (entry.max != null) value = '≤ ' + num(entry.max) + unit;
    else if (entry.value != null) value = num(entry.value) + unit;
    else value = '';
    return label + ' ' + value + (entry.condition ? ' (' + entry.condition + ')' : '');
  }

  function sourceLink(lang, source, date) {
    if (!source) return '';
    var url = safeUrl(source.url);
    var label = esc(source.title) + (source.locator ? ', ' + esc(source.locator) : '');
    var html = url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + label + '</a>' : label;
    return '<span class="small muted">' + esc(tr(lang, 'source')) + ': ' + html + (date ? ' · ' + esc(date) : '') + '</span>';
  }

  // ---- layout ------------------------------------------------------------------------------------

  function header(data, lang, view) {
    var meta = data.meta;
    var edition = meta.edition || {};
    var title = edition.name || tr(lang, 'title');
    var tabs = [['map', 'map'], ['companies', 'companies'], ['products', 'products'], ['gaps', 'gaps'], ['changes', 'changes'], ['data', 'data']];
    var html = '<header class="topbar"><div class="title"><h1>' + esc(title) + '</h1><div class="sub">' +
      esc(tr(lang, 'dataDate')) + ' ' + esc(meta.dataDate || '—') + ' · ' + esc(tr(lang, 'edition')) + ' ' + esc(edition.editionId || '—') +
      '</div></div><div class="lang" role="group" aria-label="Language">';
    LANGS.forEach(function (code) {
      html += '<button type="button" data-lang="' + esc(code) + '" aria-pressed="' + (code === lang) + '">' + (code === 'en' ? 'EN' : '中文') + '</button>';
    });
    html += '</div></header><nav class="tabs" aria-label="Views">';
    tabs.forEach(function (tab) {
      html += '<a href="#' + tab[0] + '"' + (view === tab[0] ? ' aria-current="page"' : '') + '>' + esc(tr(lang, tab[1])) + '</a>';
    });
    return html + '</nav>';
  }

  function footer(data, lang) {
    var meta = data.meta;
    return '<footer class="footer">' + esc(tr(lang, 'compiled')) + ' ' + esc(meta.compiledAt || '') + ' · ' +
      esc(tr(lang, 'reviewNote')) + '</footer>';
  }

  // ---- architecture map --------------------------------------------------------------------------

  function ancestors(data, id) {
    var chain = [];
    var seen = {};
    var node = data.tree.nodes[id];
    while (node && !seen[node.id]) {
      seen[node.id] = true;
      chain.unshift(node.id);
      node = node.parent ? data.tree.nodes[node.parent] : null;
    }
    return chain;
  }

  function treeList(data, ids, lang, selected, open, depth) {
    if (!ids.length || depth > 12) return '';
    var html = '<ul' + (depth === 0 ? ' class="tree"' : '') + '>';
    ids.forEach(function (id) {
      var node = data.tree.nodes[id];
      if (!node) return;
      var count = node.subtree ? node.subtree.companies : 0;
      html += '<li><a href="#' + esc(routeOf('node', id)) + '"' + (id === selected ? ' aria-current="true"' : '') + '>' +
        '<span><span class="lvl">' + esc(en(lang, 'level', node.level)) + '</span><br>' + esc(txt(node.name, lang)) + '</span>' +
        '<span class="count" title="' + esc(tr(lang, 'companies')) + '">' + esc(count) + '</span></a>';
      if (open[id] || depth === 0) html += treeList(data, node.children || [], lang, selected, open, depth + 1);
      html += '</li>';
    });
    return html + '</ul>';
  }

  function renderTree(data, lang, selected) {
    var open = {};
    ancestors(data, selected).forEach(function (id) { open[id] = true; });
    return '<aside class="side"><h2>' + esc(tr(lang, 'tree')) + '</h2>' + treeList(data, data.tree.roots || [], lang, selected, open, 0) + '</aside>';
  }

  function crumbs(data, id, lang) {
    var chain = ancestors(data, id);
    return '<nav class="crumbs" aria-label="Path">' + chain.map(function (item, index) {
      return index === chain.length - 1 ? '<span>' + esc(nodeName(data, item, lang)) + '</span>' :
        link(routeOf('node', item), esc(nodeName(data, item, lang)));
    }).join('') + '</nav>';
  }

  function comparison(lang, mapping) {
    if (!mapping.params || !mapping.params.length) return '';
    var rows = mapping.params.map(function (row) {
      return '<tr><td>' + esc(row.parameter) + '</td><td>' + esc(row.required) + '</td><td>' + esc(row.offered || '—') + '</td>' +
        '<td class="result-' + esc(row.result) + '">' + esc(en(lang, 'result', row.result)) + '</td><td>' + esc(row.note || '') + '</td></tr>';
    }).join('');
    return '<div class="table-wrap"><table><thead><tr><th>' + esc(tr(lang, 'parameter')) + '</th><th>' + esc(tr(lang, 'required')) +
      '</th><th>' + esc(tr(lang, 'offered')) + '</th><th>' + esc(tr(lang, 'result')) + '</th><th>' + esc(tr(lang, 'note')) +
      '</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }

  function mappingBlock(data, lang, mapping, showProduct) {
    var product = data.products.products[mapping.product];
    var title = showProduct ? link(routeOf('product', mapping.product), esc(productName(data, mapping.product, lang))) +
      (product ? ' <span class="small muted">' + esc(en(lang, 'type', product.type)) + ' · ' + esc(product.productLine) + '</span>' : '') :
      link(routeOf('requirement', mapping.requirement), esc(requirementName(data, mapping.requirement, lang)));
    return '<div class="mapping"><div class="row">' + title + verdictBadge(lang, mapping.verdict) + reviewBadge(lang, mapping.status) +
      '</div><details><summary class="small">' + esc(tr(lang, 'specCompare')) + '</summary>' + comparison(lang, mapping) +
      '<p class="small"><b>' + esc(tr(lang, 'basis')) + ':</b> ' + esc(mapping.basis) + '</p>' +
      (mapping.reason ? '<p class="small"><b>' + esc(tr(lang, 'reason')) + ':</b> ' + esc(mapping.reason) + '</p>' : '') +
      '</details></div>';
  }

  function requirementBlock(data, lang, id) {
    var req = data.tree.requirements[id];
    if (!req) return '';
    var params = (req.parameters || []).map(function (entry) { return '<span class="param">' + esc(paramText(data, entry, lang)) + '</span>'; }).join('');
    var mappings = (req.mappings || []).map(function (key) { return data.products.mappings[key]; })
      .filter(function (m) { return m && m.verdict !== 'none'; });
    return '<div class="req" id="req-' + esc(id) + '"><div class="row"><h4>' + esc(txt(req.name, lang)) + '</h4>' +
      (req.gap ? badge('gap', tr(lang, 'gap')) : '') + '</div><div class="params">' + params + '</div>' +
      (req.standard ? '<div class="small muted">' + esc(tr(lang, 'standard')) + ': ' + esc(req.standard) + '</div>' : '') +
      '<div>' + sourceLink(lang, req.source, req.date) + '</div>' +
      (mappings.length ? mappings.map(function (m) { return mappingBlock(data, lang, m, true); }).join('') : empty(tr(lang, 'noMapped'))) +
      '</div>';
  }

  function renderNode(data, id, lang) {
    var node = data.tree.nodes[id];
    if (!node) return '<section class="panel">' + empty(tr(lang, 'notFound')) + '</section>';
    var html = '<section class="panel">' + crumbs(data, id, lang) + '<div class="row"><h2>' + esc(txt(node.name, lang)) + '</h2>' +
      badge('level', en(lang, 'level', node.level)) + '</div>';
    if (node.description) html += '<p class="muted">' + esc(txt(node.description, lang)) + '</p>';
    html += '<div class="stats"><span class="stat"><b>' + esc(node.subtree.companies) + '</b>' + esc(tr(lang, 'companies')) + '</span>' +
      '<span class="stat"><b>' + esc(node.subtree.requirements) + '</b>' + esc(tr(lang, 'requirements')) + '</span>' +
      '<span class="stat"><b>' + esc(node.subtree.gaps) + '</b>' + esc(tr(lang, 'gaps')) + '</span>' +
      '<span class="stat muted">' + esc(tr(lang, 'subtree')) + '</span></div>';

    html += '<h3>' + esc(tr(lang, 'children')) + '</h3>';
    if (node.children && node.children.length) {
      html += '<div class="grid">' + node.children.map(function (child) {
        var c = data.tree.nodes[child];
        return '<div class="card">' + link(routeOf('node', child), esc(txt(c.name, lang))) + '<div class="meta">' +
          esc(en(lang, 'level', c.level)) + ' · ' + esc(c.subtree.companies) + ' ' + esc(tr(lang, 'companies')) + ' · ' +
          esc(c.subtree.requirements) + ' ' + esc(tr(lang, 'requirements')) + '</div></div>';
      }).join('') + '</div>';
    } else html += empty(tr(lang, 'noChildren'));

    html += '<h3>' + esc(tr(lang, 'companiesHere')) + '</h3>';
    if (node.companies.length) {
      html += '<ul class="list">' + node.companies.map(function (row) {
        return '<li><div class="row">' + link(routeOf('company', row.company), esc(companyName(data, row.company, lang))) +
          badge(row.status, en(lang, 'relation', row.status)) + '</div>' + sourceLink(lang, row.source, row.date) +
          (row.note ? '<div class="small muted">' + esc(txt(row.note, lang)) + '</div>' : '') + '</li>';
      }).join('') + '</ul>';
    } else html += empty(tr(lang, 'noCompanies'));
    if (node.excluded) html += '<p class="small muted">' + esc(tr(lang, 'excludedCount', { n: node.excluded })) + '</p>';

    html += '<h3>' + esc(tr(lang, 'technologies')) + '</h3>';
    if (node.technologies.length) {
      node.technologies.forEach(function (techId) {
        var tech = data.tree.technologies[techId];
        if (!tech) return;
        html += '<h4>' + esc(txt(tech.name, lang)) + '</h4>' + (tech.description ? '<p class="small muted">' + esc(txt(tech.description, lang)) + '</p>' : '');
        html += tech.requirements.length ? tech.requirements.map(function (req) { return requirementBlock(data, lang, req); }).join('') :
          empty(tr(lang, 'noRequirements'));
      });
    } else {
      html += empty(tr(lang, 'noTechnologies'));
      if (node.subtree.requirements) html += '<p class="small muted">' + esc(tr(lang, 'subtreeHint', { n: node.subtree.requirements })) + '</p>';
    }
    return html + '</section>';
  }

  // ---- companies ---------------------------------------------------------------------------------

  function companyList(data, lang, selected) {
    var html = '<aside class="side"><h2>' + esc(tr(lang, 'companies')) + '</h2><ul class="tree">';
    data.companies.order.forEach(function (id) {
      var company = data.companies.companies[id];
      html += '<li><a href="#' + esc(routeOf('company', id)) + '"' + (id === selected ? ' aria-current="true"' : '') + '><span>' +
        esc(txt(company.name, lang)) + '<br><span class="lvl">' + company.levels.map(function (level) { return esc(en(lang, 'level', level)); }).join(' · ') +
        '</span></span></a></li>';
    });
    return html + '</ul></aside>';
  }

  function renderCompany(data, id, lang) {
    var company = data.companies.companies[id];
    if (!company) return '<section class="panel">' + empty(id ? tr(lang, 'notFound') : tr(lang, 'selectCompany')) + '</section>';
    var html = '<section class="panel"><div class="row"><h2>' + esc(txt(company.name, lang)) + '</h2>' +
      company.levels.map(function (level) { return badge('level', en(lang, 'level', level)); }).join('') + '</div>';
    if (company.description) html += '<p class="muted">' + esc(txt(company.description, lang)) + '</p>';
    if (company.aliases && company.aliases.length) html += '<p class="small">' + esc(tr(lang, 'aliases')) + ': ' + esc(company.aliases.join(', ')) + '</p>';
    var site = safeUrl(company.website);
    if (site) html += '<p class="small">' + esc(tr(lang, 'website')) + ': <a href="' + esc(site) + '" target="_blank" rel="noopener noreferrer">' + esc(site) + '</a></p>';

    html += '<h3>' + esc(tr(lang, 'position')) + '</h3><ul class="list">' + company.relations.map(function (row) {
      var path = ancestors(data, row.node).map(function (item) { return esc(nodeName(data, item, lang)); }).join(' › ');
      return '<li' + (row.status === 'excluded' ? ' class="excluded-row"' : '') + '><div class="row">' +
        link(routeOf('node', row.node), path) + badge(row.status, en(lang, 'relation', row.status)) + '</div>' +
        sourceLink(lang, row.source, row.date) + '</li>';
    }).join('') + '</ul>';

    html += '<h3>' + esc(tr(lang, 'likely')) + '</h3>';
    if (company.requirements.length) {
      html += '<ul class="list">' + company.requirements.map(function (req) {
        var info = data.tree.requirements[req];
        return '<li><div class="row">' + link(routeOf('requirement', req), esc(requirementName(data, req, lang))) +
          (info && info.best ? verdictBadge(lang, info.best) : badge('none', tr(lang, 'noCandidate'))) +
          (info && info.gap ? badge('gap', tr(lang, 'gap')) : '') + '</div></li>';
      }).join('') + '</ul>';
    } else html += empty(tr(lang, 'noRequirements'));

    html += '<h3>' + esc(tr(lang, 'suggested')) + '</h3>';
    if (company.suggested.length) {
      html += '<div class="grid">' + company.suggested.map(function (slot) {
        var product = data.products.products[slot.product];
        return '<div class="card">' + link(routeOf('product', slot.product), esc(productName(data, slot.product, lang))) +
          '<div class="meta">' + (product ? esc(en(lang, 'type', product.type)) + ' · ' + esc(product.productLine) : '') + '</div>' +
          '<div class="small">' + esc(tr(lang, 'covers')) + ':</div><ul class="list small">' + slot.requirements.map(function (req) {
            return '<li><div class="row">' + esc(requirementName(data, req, lang)) + verdictBadge(lang, slot.verdicts[req]) + '</div></li>';
          }).join('') + '</ul></div>';
      }).join('') + '</div>';
    } else html += empty(tr(lang, 'none'));

    html += '<h3>' + esc(tr(lang, 'uncovered')) + '</h3>';
    html += company.uncovered.length ? '<ul class="list">' + company.uncovered.map(function (req) {
      return '<li>' + link(routeOf('requirement', req), esc(requirementName(data, req, lang))) + '</li>';
    }).join('') + '</ul>' : empty(tr(lang, 'none'));
    return html + '</section>';
  }

  // ---- products ----------------------------------------------------------------------------------

  function productList(data, lang, selected) {
    var html = '<aside class="side"><h2>' + esc(tr(lang, 'products')) + '</h2>';
    data.products.productLines.forEach(function (line) {
      html += '<h4>' + esc(line.name) + (line.skill ? ' <span class="small muted">' + esc(line.skill.name) + '@' + esc(line.skill.version) + '</span>' : '') +
        '</h4><ul class="tree">' + line.products.map(function (id) {
          return '<li><a href="#' + esc(routeOf('product', id)) + '"' + (id === selected ? ' aria-current="true"' : '') + '><span>' +
            esc(productName(data, id, lang)) + '</span></a></li>';
        }).join('') + '</ul>';
    });
    return html + '</aside>';
  }

  function renderProduct(data, id, lang) {
    var product = data.products.products[id];
    if (!product) return '<section class="panel">' + empty(id ? tr(lang, 'notFound') : tr(lang, 'selectProduct')) + '</section>';
    var html = '<section class="panel"><div class="row"><h2>' + esc(txt(product.name, lang)) + '</h2>' + badge('level', en(lang, 'type', product.type)) +
      '</div><p class="small">' + esc(tr(lang, 'productLine')) + ': ' + esc(product.productLine) + '</p>' +
      '<div>' + sourceLink(lang, product.source, product.versionDate) + '</div>';
    if (product.baseProducts && product.baseProducts.length) {
      html += '<p class="small">' + esc(tr(lang, 'baseProducts')) + ': ' + product.baseProducts.map(function (base) {
        return link(routeOf('product', base), esc(productName(data, base, lang)));
      }).join(', ') + '</p>';
    }
    html += '<h3>' + esc(tr(lang, 'specs')) + '</h3><div class="table-wrap"><table><thead><tr><th>' + esc(tr(lang, 'parameter')) +
      '</th><th>' + esc(tr(lang, 'offered')) + '</th><th>' + esc(tr(lang, 'condition')) + '</th></tr></thead><tbody>' +
      product.specs.map(function (entry) {
        var value = entry.values ? entry.values.join(', ') : entry.min != null || entry.max != null ?
          num(entry.min) + ' – ' + num(entry.max) : num(entry.value);
        return '<tr><td>' + esc(entry.parameter) + '</td><td>' + esc(value) + (entry.unit ? ' ' + esc(entry.unit) : '') + '</td><td>' +
          esc(entry.condition || '') + '</td></tr>';
      }).join('') + '</tbody></table></div>';
    var mappings = product.mappings.map(function (key) { return data.products.mappings[key]; })
      .filter(function (m) { return m && m.verdict !== 'none'; });
    html += '<h3>' + esc(tr(lang, 'mappedRequirements')) + '</h3>' +
      (mappings.length ? mappings.map(function (m) { return mappingBlock(data, lang, m, false); }).join('') : empty(tr(lang, 'none')));
    return html + '</section>';
  }

  function renderRequirement(data, id, lang) {
    var req = data.tree.requirements[id];
    if (!req) return '<section class="panel">' + empty(tr(lang, 'notFound')) + '</section>';
    var tech = data.tree.technologies[req.technology];
    return '<section class="panel"><p class="small">' + esc(tr(lang, 'levels')) + ': ' + req.nodes.map(function (node) {
      return link(routeOf('node', node), esc(nodeName(data, node, lang)));
    }).join(', ') + '</p>' + (tech ? '<p class="small muted">' + esc(tr(lang, 'technologies')) + ': ' + esc(txt(tech.name, lang)) + '</p>' : '') +
      requirementBlock(data, lang, id) + '</section>';
  }

  // ---- gaps, changes, data -----------------------------------------------------------------------

  function renderGaps(data, lang) {
    var gaps = data.gaps.gaps;
    var html = '<section class="panel"><h2>' + esc(tr(lang, 'gaps')) + '</h2><p class="muted">' + esc(tr(lang, 'gapIntro')) + '</p>';
    if (!gaps.length) return html + empty(tr(lang, 'noGaps')) + '</section>';
    html += '<div class="table-wrap"><table><thead><tr><th>' + esc(tr(lang, 'requirements')) + '</th><th>' + esc(tr(lang, 'levels')) +
      '</th><th>' + esc(tr(lang, 'result')) + '</th><th>' + esc(tr(lang, 'bestCandidates')) + '</th></tr></thead><tbody>';
    gaps.forEach(function (gap) {
      html += '<tr><td>' + link(routeOf('requirement', gap.requirement), esc(requirementName(data, gap.requirement, lang))) + '</td><td>' +
        gap.nodes.map(function (node) { return link(routeOf('node', node), esc(nodeName(data, node, lang))); }).join(', ') + '</td><td>' +
        esc(en(lang, 'reason', gap.reason)) + '</td><td>' + (gap.best.length ? gap.best.map(function (row) {
          return link(routeOf('product', row.product), esc(productName(data, row.product, lang))) + ' ' + verdictBadge(lang, row.verdict);
        }).join('<br>') : esc(tr(lang, 'noCandidate'))) + '</td></tr>';
    });
    return html + '</tbody></table></div></section>';
  }

  function changeText(data, lang, change) {
    var vars = {
      label: esc(txt(change.label, lang)),
      company: esc(txt(change.companyLabel, lang)), node: esc(txt(change.nodeLabel, lang)),
      product: esc(txt(change.productLabel, lang)), requirement: esc(txt(change.requirementLabel, lang))
    };
    ['before', 'after'].forEach(function (key) {
      var value = change[key];
      if (value == null) return;
      var group = change.kind.indexOf('relation') === 0 ? 'relation' : change.kind.indexOf('mapping') === 0 ? 'verdict' : null;
      vars[key] = esc(group ? en(lang, group, value) : value);
    });
    return fill(en(lang, 'change', change.kind), vars);
  }

  function changeLink(change) {
    if (change.kind.indexOf('relation') === 0) return routeOf('node', change.node);
    if (change.kind.indexOf('mapping') === 0 || change.kind.indexOf('gap') === 0 || change.kind.indexOf('requirement') === 0) {
      return routeOf('requirement', change.requirement || change.id);
    }
    if (change.kind.indexOf('product') === 0) return routeOf('product', change.id);
    if (change.kind.indexOf('company') === 0) return routeOf('company', change.id);
    return 'changes';
  }

  function renderChanges(data, lang) {
    var changes = data.changes;
    var html = '<section class="panel"><h2>' + esc(tr(lang, 'changes')) + '</h2>';
    if (changes.baseline) return html + empty(tr(lang, 'baseline')) + '</section>';
    html += '<p class="muted">' + esc(tr(lang, 'changesIntro', { from: changes.from || '—' })) + '</p>';
    if (!changes.changes.length) return html + empty(tr(lang, 'noChanges')) + '</section>';
    return html + '<ul class="list">' + changes.changes.map(function (change) {
      return '<li><a href="#' + esc(changeLink(change)) + '">' + changeText(data, lang, change) + '</a></li>';
    }).join('') + '</ul></section>';
  }

  function collectSources(data) {
    var seen = {};
    var list = [];
    function add(source, date) {
      if (!source) return;
      var key = (source.url || '') + '|' + source.title;
      if (seen[key]) return;
      seen[key] = true;
      list.push({ source: source, date: date });
    }
    Object.keys(data.tree.nodes).forEach(function (id) { data.tree.nodes[id].companies.forEach(function (row) { add(row.source, row.date); }); });
    Object.keys(data.tree.requirements).forEach(function (id) { add(data.tree.requirements[id].source, data.tree.requirements[id].date); });
    Object.keys(data.products.products).forEach(function (id) { add(data.products.products[id].source, data.products.products[id].versionDate); });
    return list.sort(function (a, b) { return a.source.title < b.source.title ? -1 : a.source.title > b.source.title ? 1 : 0; });
  }

  function renderData(data, lang) {
    var meta = data.meta;
    var counts = meta.counts;
    var report = data.report;
    var html = '<section class="panel"><h2>' + esc(tr(lang, 'data')) + '</h2><div class="stats">' +
      [['nodes', counts.nodes], ['companies', counts.companies], ['requirements', counts.requirements], ['products', counts.products],
        ['gaps', counts.gaps], ['sources', counts.sources]].map(function (item) {
        return '<span class="stat"><b>' + esc(item[1]) + '</b>' + esc(tr(lang, item[0])) + '</span>';
      }).join('') + '</div>';
    html += '<p class="small">' + esc(tr(lang, 'relations')) + ': ' + ['confirmed', 'inferred', 'excluded'].map(function (key) {
      return esc(en(lang, 'relation', key)) + ' ' + esc(counts.relations[key]);
    }).join(' · ') + '<br>' + esc(tr(lang, 'mappings')) + ': ' + ['full', 'partial'].map(function (key) {
      return esc(en(lang, 'verdict', key)) + ' ' + esc(counts.mappings[key]);
    }).join(' · ') + ' · ' + esc(counts.reviewedMappings) + ' ' + esc(tr(lang, 'reviewed')) + '</p>';
    html += '<h3>' + esc(tr(lang, 'validation')) + '</h3>';
    var issues = report.errors.concat(report.warnings);
    html += issues.length ? '<ul class="list small">' + issues.map(function (item) {
      return '<li class="' + (item.level === 'error' ? 'issue-error' : '') + '"><b>' + esc(item.level === 'error' ? tr(lang, 'errors') : tr(lang, 'warnings')) +
        '</b> · ' + esc(item.code) + ' · ' + esc(item.card) + ': ' + esc(item.message) + '</li>';
    }).join('') + '</ul>' : empty(tr(lang, 'noIssues'));
    html += '<h3>' + esc(tr(lang, 'skills')) + '</h3><ul class="list small">' + (meta.skills || []).map(function (skill) {
      return '<li>' + esc(skill.name) + '@' + esc(skill.version) + ' — ' + skill.parameters.map(function (p) { return esc(paramLabel(data, p, lang)); }).join(', ') + '</li>';
    }).join('') + '</ul><p class="small">' + esc(tr(lang, 'dictionary')) + ' ' + esc(meta.dictionary ? meta.dictionary.version : '') + '</p>';
    if (meta.model && meta.model.calls != null) {
      html += '<p class="small">' + esc(tr(lang, 'model')) + ': ' + esc(meta.model.calls) + ' ' + esc(tr(lang, 'calls')) + ', ' +
        esc(meta.model.judged) + ' ' + esc(tr(lang, 'judged')) + ', ' + esc(meta.model.pending) + ' ' + esc(tr(lang, 'pending')) + '</p>';
    }
    html += '<h3>' + esc(tr(lang, 'sources')) + '</h3><ul class="list small">' + collectSources(data).map(function (item) {
      return '<li>' + sourceLink(lang, item.source, item.date) + '</li>';
    }).join('') + '</ul>';
    return html + '</section>';
  }

  // ---- routing -----------------------------------------------------------------------------------

  function parseRoute(hash) {
    var value = String(hash || '').replace(/^#/, '');
    var slash = value.indexOf('/');
    var view = slash < 0 ? value : value.slice(0, slash);
    var id = null;
    if (slash >= 0) {
      try { id = decodeURIComponent(value.slice(slash + 1)); } catch (error) { id = null; }
    }
    var known = { map: 1, node: 1, companies: 1, company: 1, products: 1, product: 1, requirement: 1, gaps: 1, changes: 1, data: 1 };
    if (!known[view]) view = 'map';
    return { view: view, id: id };
  }

  function renderView(data, route, lang) {
    lang = I18N[lang] ? lang : 'en';
    var view = route.view;
    var tab = { node: 'map', company: 'companies', product: 'products', requirement: 'map' }[view] || view;
    var body;
    if (view === 'map' || view === 'node') {
      var id = route.id && data.tree.nodes[route.id] ? route.id : (view === 'node' ? route.id : data.tree.roots[0]);
      body = '<div class="layout">' + renderTree(data, lang, id) + (id ? renderNode(data, id, lang) :
        '<section class="panel">' + empty(tr(lang, 'selectNode')) + '</section>') + '</div>';
    } else if (view === 'companies' || view === 'company') {
      var company = route.id || data.companies.order[0];
      body = '<div class="layout">' + companyList(data, lang, company) + renderCompany(data, company, lang) + '</div>';
    } else if (view === 'products' || view === 'product') {
      var first = data.products.productLines.length && data.products.productLines[0].products[0];
      var product = route.id || first;
      body = '<div class="layout">' + productList(data, lang, product) + renderProduct(data, product, lang) + '</div>';
    } else if (view === 'requirement') {
      var req = data.tree.requirements[route.id];
      body = '<div class="layout">' + renderTree(data, lang, req && req.nodes[0]) + renderRequirement(data, route.id, lang) + '</div>';
    } else if (view === 'gaps') body = '<div class="layout single">' + renderGaps(data, lang) + '</div>';
    else if (view === 'changes') body = '<div class="layout single">' + renderChanges(data, lang) + '</div>';
    else body = '<div class="layout single">' + renderData(data, lang) + '</div>';
    return header(data, lang, tab) + '<main>' + body + '</main>' + footer(data, lang);
  }

  function pickLanguage(storage, navigatorLanguage) {
    var saved = null;
    try { saved = storage && storage.getItem('kd-lang'); } catch (error) { saved = null; }
    if (saved && I18N[saved]) return saved;
    return /^zh/i.test(navigatorLanguage || '') ? 'zh-TW' : 'en';
  }

  function mount(element, data, env) {
    env = env || {};
    var win = env.window || root;
    var doc = env.document || win.document;
    var storage = null;
    try { storage = win.localStorage; } catch (error) { storage = null; }
    var state = { lang: pickLanguage(storage, win.navigator && win.navigator.language) };
    function draw() {
      var route = parseRoute(win.location ? win.location.hash : '');
      element.innerHTML = renderView(data, route, state.lang);
      if (doc && doc.documentElement) doc.documentElement.lang = state.lang;
      if (doc) doc.title = ((data.meta.edition || {}).name || tr(state.lang, 'title')) + ' · ' + tr(state.lang, 'title');
    }
    element.addEventListener('click', function (event) {
      var target = event.target && event.target.closest ? event.target.closest('[data-lang]') : null;
      if (!target) return;
      state.lang = I18N[target.getAttribute('data-lang')] ? target.getAttribute('data-lang') : 'en';
      try { if (storage) storage.setItem('kd-lang', state.lang); } catch (error) { /* private window */ }
      draw();
    });
    if (win.addEventListener) {
      win.addEventListener('hashchange', function () {
        draw();
        if (win.scrollTo) win.scrollTo(0, 0);
      });
    }
    draw();
    return { draw: draw, state: state };
  }

  var api = {
    version: '0.1.0', I18N: I18N, ENUMS: ENUMS, esc: esc, safeUrl: safeUrl, parseRoute: parseRoute, renderView: renderView,
    renderNode: renderNode, renderCompany: renderCompany, renderProduct: renderProduct, renderRequirement: renderRequirement,
    renderGaps: renderGaps, renderChanges: renderChanges, renderData: renderData, changeText: changeText, mount: mount
  };
  root.KD = api;
  if (typeof document !== 'undefined' && root.KD_DATA && document.getElementById('app')) {
    mount(document.getElementById('app'), root.KD_DATA);
  }
})(typeof window !== 'undefined' ? window : globalThis);
