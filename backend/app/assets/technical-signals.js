'use strict';
(() => {
    const $ = (id) => document.getElementById(id);
    const configNode = $('signal-config');
    if (!configNode) return;
    const config = JSON.parse(configNode.textContent);
    const meta = new Map(config.catalog.map((rule) => [rule.id, rule]));
    const browse = config.names.includes('browse');
    const ui = {
        state: $('signal-state'), search: $('signal-search'), category: $('signal-category'),
        filter: $('signal-filter'), mode: $('signal-mode'), sort: $('signal-sort'),
        strategy: $('signal-strategy'), experimental: $('signal-experimental'), panel: $('signal-panel')
    };
    const candidateRows = [...document.querySelectorAll('tr[data-signal-code]')];
    const tags = new Map();
    const stockCounts = new Map();
    let lastFocus;
    let request = 0;
    let detailRequest = 0;
    let loaded = false;
    const statuses = {triggered: '命中', not_triggered: '未命中', insufficient_data: '数据不足',
        unavailable: '不可用', error: '计算异常'};
    function add(parent, type, text, cls) {
        const node = document.createElement(type);
        if (text !== undefined) node.textContent = text;
        if (cls) node.className = cls;
        parent.append(node);
        return node;
    }
    function option(control, value, text) {
        control.add(new Option(text, value));
    }
    function enabled(rule) {
        return ui.experimental.checked || rule.lifecycle === 'active';
    }
    function setOptions() {
        const selected = new Set([...ui.filter.selectedOptions].map((o) => o.value));
        ui.filter.replaceChildren();
        option(ui.filter, '', browse ? '请选择信号' : '全部信号');
        for (const rule of config.catalog) {
            if (!enabled(rule) || (ui.category.value && rule.category !== ui.category.value)) continue;
            option(ui.filter, rule.id, rule.name + (rule.blocked ? '（不可用）' : ''));
            if (selected.has(rule.id)) ui.filter.options[ui.filter.options.length - 1].selected = true;
        }
    }
    for (const category of new Set(config.catalog.map((rule) => rule.category))) option(ui.category, category, category);
    for (const rule of new Set(candidateRows.map((row) => row.dataset.strategy).filter(Boolean))) option(ui.strategy, rule, rule);
    if (browse) {
        for (const control of [ui.strategy, ui.mode, ui.sort]) control.closest('label').hidden = true;
    }
    setOptions();
    async function api(mode, options, signal) {
        const query = new URLSearchParams({mode, ...options});
        const day = browse ? $('signal-date').value : config.date;
        if (day) query.set('date', day);
        if (config.before) query.set('before', '1');
        const response = await fetch('/api/technical-signals?' + query, {signal});
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || '读取失败');
        return payload;
    }
    function tagCells() {
        for (const row of candidateRows) {
            const box = row.querySelector('.signal-tags');
            if (!box) continue;
            box.replaceChildren();
            const matched = (tags.get(row.dataset.signalCode) || []).filter((id) => enabled(meta.get(id)));
            for (const id of matched.slice(0, 2)) {
                const button = add(box, 'button', meta.get(id).name);
                button.type = 'button';
                button.onclick = () => detail(row.dataset.signalCode, id);
            }
            const label = matched.length > 2 ? '+' + (matched.length - 2) : '详情';
            const button = add(box, 'button', label);
            button.type = 'button';
            button.onclick = () => detail(row.dataset.signalCode);
            if (loaded && !matched.length) add(box, 'span', ' 无命中标签');
            const counts = stockCounts.get(row.dataset.signalCode);
            if (counts && (counts.error || counts.insufficient_data)) {
                add(box, 'span', counts.error ? ' 含异常' : ' 含数据不足', 'signal-warning');
            }
        }
    }
    function filterRows() {
        const input = ui.search.value.toLocaleLowerCase().trim();
        const selected = [...ui.filter.selectedOptions].map((o) => o.value).filter(Boolean);
        const rows = browse ? [...$('signal-browse-rows').rows] : candidateRows.slice();
        let shown = 0;
        for (const row of rows) {
            const code = row.dataset.signalCode;
            const matched = (tags.get(code) || []).filter((id) => enabled(meta.get(id)));
            const category = !ui.category.value || matched.some((id) => meta.get(id).category === ui.category.value);
            const matches = !selected.length || (ui.mode.value === 'and'
                ? selected.every((id) => matched.includes(id)) : selected.some((id) => matched.includes(id)));
            const strategy = !ui.strategy.value || row.dataset.strategy === ui.strategy.value;
            const text = (code + ' ' + (row.dataset.name || '')).toLocaleLowerCase();
            row.hidden = !(text.includes(input) && strategy && (browse || category && matches));
            if (!row.hidden) shown++;
        }
        if (!browse && rows.length) {
            if (ui.sort.value) {
                const field = ui.sort.value;
                rows.sort((left, right) => Number(right.dataset[field] || '-Infinity') - Number(left.dataset[field] || '-Infinity'));
            }
            rows.forEach((row) => row.parentNode.append(row));
        }
        $('signal-empty').hidden = !rows.length || shown > 0;
    }
    async function detail(code, selected) {
        const number = ++detailRequest;
        const area = $('signal-detail');
        if (ui.panel.hidden) lastFocus = document.activeElement;
        ui.panel.hidden = false;
        ui.panel.focus();
        area.replaceChildren();
        add(area, 'h2', code);
        add(area, 'p', '正在读取判定依据', 'source').setAttribute('role', 'status');
        try {
            const payload = await api('detail', {codes: code, scope: config.codes.join(',')});
            if (number !== detailRequest) return;
            const item = payload.stocks[0];
            area.replaceChildren();
            add(area, 'h2', code + ' ' + (item.name || ''));
            add(area, 'p', '行情截至 ' + payload.asOf + ' 收盘');
            const row = candidateRows.find((candidate) => candidate.dataset.signalCode === code);
            if (row && row.dataset.why) add(area, 'p', '原有入选依据：' + row.dataset.why);
            const sections = new Map();
            for (const signal of item.signals.filter(enabled)) {
                if (!sections.has(signal.category)) {
                    add(area, 'h3', signal.category);
                    sections.set(signal.category, add(area, 'div'));
                }
                const disclosure = add(sections.get(signal.category), 'details');
                disclosure.open = signal.id === selected;
                add(disclosure, 'summary', signal.name + ' · ' + statuses[signal.status]
                    + (signal.lifecycle === 'experimental' ? ' · 实验性' : ''), signal.status);
                add(disclosure, 'p', signal.interpretation);
                const checks = add(disclosure, 'ul');
                for (const check of signal.conditions) {
                    const mark = check.passed == null ? '未评估' : check.passed ? '满足' : '未满足';
                    const values = [check.actualValue, check.operator, check.threshold].filter((value) => value != null).join(' ');
                    add(checks, 'li', [check.name, mark, values, check.explanation].filter(Boolean).join(' · '));
                }
                for (const proof of signal.evidence) add(checks, 'li', proof);
                if (signal.criteria.length || Object.keys(signal.parameters).length) {
                    const all = add(disclosure, 'details');
                    add(all, 'summary', '完整规则说明');
                    const list = add(all, 'ul');
                    signal.criteria.forEach((line) => add(list, 'li', line));
                    for (const [key, value] of Object.entries(signal.parameters)) {
                        add(list, 'li', key + ' = ' + JSON.stringify(value));
                    }
                }
                signal.limits.forEach((line) => add(disclosure, 'p', line));
                const source = add(disclosure, 'a', '规则源码 · ' + signal.source.commit.slice(0, 7));
                source.href = signal.source.repository + '/blob/' + signal.source.commit + '/' + signal.source.file;
                add(disclosure, 'p', '计算时间 ' + new Date(signal.evaluatedAt).toLocaleString('zh-CN', {timeZone: 'Asia/Shanghai'}));
            }
        } catch (error) {
            if (number === detailRequest) area.textContent = error.message;
        }
    }
    let controller;
    async function load() {
        const id = ++request;
        if (controller) controller.abort();
        controller = new AbortController();
        if (browse && !ui.filter.value) {
            $('signal-browse-rows').replaceChildren();
            ui.state.textContent = '请选择一个技术信号。';
            return;
        }
        if (!browse && !config.codes.length) {
            ui.state.textContent = '当前列表没有可关联的候选。';
            return;
        }
        ui.state.textContent = browse ? '正在扫描实际有行情的沪深股票…' : '正在读取收盘日线和技术信号…';
        try {
            const result = await api(browse ? 'scan' : 'tags', browse ? {rule: ui.filter.value}
                : {codes: config.codes.join(',')}, controller.signal);
            if (id !== request) return;
            tags.clear();
            if (browse) {
                const body = $('signal-browse-rows');
                body.replaceChildren();
                for (const item of result.stocks) {
                    const row = add(body, 'tr');
                    row.dataset.signalCode = item.code;
                    row.dataset.name = item.name || '';
                    add(row, 'td', item.code); add(row, 'td', item.name || '缺失');
                    add(row, 'td', item.close.toFixed(2));
                    const button = add(add(row, 'td', undefined, 'signal-tags'), 'button', '判定依据');
                    button.type = 'button';
                    button.onclick = () => detail(item.code, ui.filter.value);
                }
                const counts = Object.entries(result.counts).map(([key, count]) => statuses[key] + ' ' + count);
                ui.state.textContent = result.unavailable || result.asOf + ' 收盘 · 实际扫描 ' + result.scanned +
                    ' 只 · ' + (counts.join(' / ') || '未取得日线');
            } else {
                let total = 0;
                let evaluated = 0;
                for (const stock of result.stocks) {
                    tags.set(stock.code, stock.signals.map((value) => value.id));
                    stockCounts.set(stock.code, stock.counts);
                    total += Object.values(stock.counts).reduce((a, b) => a + b, 0);
                    evaluated += (stock.counts.triggered || 0) + (stock.counts.not_triggered || 0);
                }
                loaded = true;
                tagCells();
                ui.state.textContent = result.asOf + ' 收盘 · 已关联 ' + result.stocks.length
                    + ' 只候选 · ' + evaluated + '/' + total + ' 项有判定' +
                    (config.before ? ' · 使用信号日前一已收盘日' : '');
            }
            filterRows();
        } catch (error) {
            if (id === request) ui.state.textContent = '技术信号读取失败：' + error.message;
        }
    }
    $('signal-close').onclick = () => {
        ui.panel.hidden = true;
        detailRequest++;
        if (lastFocus) lastFocus.focus();
    };
    ui.panel.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') $('signal-close').click();
    });
    ui.search.addEventListener('input', filterRows);
    [ui.category, ui.experimental].forEach((control) => control.addEventListener('change', () => {
        setOptions(); tagCells(); filterRows();
    }));
    [ui.filter, ui.strategy, ui.mode, ui.sort].forEach((control) => control.addEventListener('change', filterRows));
    if (browse) {
        const invalidate = () => {
            request++;
            if (controller) controller.abort();
            $('signal-browse-rows').replaceChildren();
            ui.state.textContent = '条件已更改，点击扫描。';
            filterRows();
        };
        ui.filter.addEventListener('change', invalidate);
        ui.category.addEventListener('change', invalidate);
        ui.experimental.addEventListener('change', invalidate);
        $('signal-date').addEventListener('change', invalidate);
    }
    $('signal-refresh').onclick = load;
    $('signal-clear').onclick = () => {
        ui.search.value = ''; ui.category.value = ''; ui.strategy.value = ''; ui.sort.value = '';
        ui.mode.value = 'or'; ui.experimental.checked = false; setOptions(); ui.filter.value = '';
        if (browse) load();
        else { tagCells(); filterRows(); }
    };
    const empty = add(ui.state.parentNode, 'p', '没有符合当前筛选条件的股票。');
    empty.id = 'signal-empty';
    empty.hidden = true;
    candidateRows.forEach((row) => row.addEventListener('click', (event) => {
        if (!event.target.closest('button,a,select,input')) detail(row.dataset.signalCode);
    }));
    tagCells();
    if (!browse) load();
})();
