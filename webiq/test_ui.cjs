// Regression checks for the actual UI functions with an inert DOM and mocked HTTP, using only Node built-ins.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.join(__dirname, 'public/app.js'), 'utf8')
  .replace(/^import .*;$/gm, '').replace('\ninit();\n', '\n');

function ui() {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {
      value: '', options: [], innerHTML: '', textContent: '', classList: { toggle() {} },
      replaceChildren(...options) { this.options = options; this.value = options[0]?.value ?? ''; },
      querySelectorAll() { return []; }, scrollIntoView() {},
    });
    return elements.get(id);
  };
  const requests = [];
  const context = vm.createContext({
    document: { getElementById: element, querySelectorAll: () => [], querySelector: () => ({ value: 'web' }) },
    Option: function(text, value) { this.textContent = text; this.value = value; },
    t: (key, args = {}) => `${key}${Object.keys(args).length ? ' ' + JSON.stringify(args) : ''}`,
    lang: 'en', LANGS: { en: 'English', zh: '中文' }, SCENARIOS: [],
    setLang(next) { context.lang = next; },
    AbortController, performance: { now: () => 0 }, setInterval: () => 1, clearInterval() {},
    fetch: async (url, options) => {
      requests.push({ url, body: JSON.parse(options.body) });
      return { json: async () => ({ ok: true, results: [], latencyMs: 5, contextChars: 0, cost: 0.007 }) };
    },
    assert,
  });
  vm.runInContext(source, context);
  vm.runInContext(`
    cfg = {defaultJudge:'llm',judges:[{id:'llm',ready:true,kind:'llm',label:'Mock',model:'mock-model'}]};
    lanes = [{id:'webiq',label:'Web IQ',ready:true}];
    picks = new Set(['webiq']);
    els.query.value='Question'; els.market.value='en-US'; els.count.value='3'; els.chars.value='500';
  `, context);
  return { context, element, requests, run: code => vm.runInContext(code, context) };
}

test('initial default works; Off survives language changes and makes no judge request', async () => {
  const page = ui();
  page.run('renderJudges(true)');
  assert.equal(page.element('judge').value, 'llm');
  page.run("els.judge.value=''; switchLang('zh')");
  assert.equal(page.element('judge').value, '');
  assert.equal(page.element('modelChip').innerHTML, 'header.noModel');
  page.run("switchLang('en')");
  await page.run('run()');
  assert.deepEqual(page.requests.map(r => r.url), ['/api/search']);
  assert.equal(page.element('runBtn').disabled, false);
});

test('a configured selection survives rerender, an unavailable one falls back', () => {
  const page = ui();
  page.run("els.judge.value='llm'; renderJudges()");
  assert.equal(page.element('judge').value, 'llm');
  page.run("els.judge.value='removed'; renderJudges()");
  assert.equal(page.element('judge').value, 'llm');
});

test('partial failures show errors and counts; only complete lanes set the speed reference', () => {
  const page = ui();
  page.run(`
    lanes = ['partial','fast','slow','warmup'].map(id=>({id,label:id,ready:true}));
    speed = {spec:{query:'Question'},byLane:{
      partial:{status:'error',latencies:[1],requestedRuns:10,error:'RATE_LIMIT_SENTINEL'},
      fast:{status:'done',latencies:Array(10).fill(100),requestedRuns:10},
      slow:{status:'done',latencies:Array(10).fill(200),requestedRuns:10},
      warmup:{status:'error',latencies:[],requestedRuns:10,error:'WARMUP_SENTINEL'}
    }};
    renderSpeed();
  `);
  const html = page.element('speed').innerHTML;
  assert.ok(html.includes('RATE_LIMIT_SENTINEL') && html.includes('WARMUP_SENTINEL'));
  assert.ok(html.includes('speed.samples {"n":1,"k":10}'));
  assert.ok(html.includes('speed.samples {"n":0,"k":10}'));
  assert.ok(html.includes('speed.partial'));
  assert.ok(html.includes('speed.slower {"x":"2.0"}'));
  assert.ok(!html.includes('"x":"100.0"') && !html.includes('"x":"200.0"'));
  assert.ok(html.indexOf('lane-fast') < html.indexOf('lane-partial'));
});

test('incomplete-only speed tests never compare each other as winners', () => {
  const page = ui();
  page.run(`
    lanes = ['a','b'].map(id=>({id,label:id}));
    speed = {spec:{query:'Question'},byLane:{
      a:{status:'error',latencies:[1],error:'failed'},
      b:{status:'error',latencies:[100],error:'failed'}
    }}; renderSpeed();
  `);
  assert.ok(!page.element('speed').innerHTML.includes('speed.slower'));
});

test('the speed request retains a partial response and displays its cooldown', async () => {
  const page = ui();
  page.context.fetch = async () => ({ json: async () => ({
    ok: false, latencies: [15], requestedRuns: 10, cost: 0.014,
    error: 'RATE_LIMIT_SENTINEL', retryAfterSeconds: 30,
  }) });
  await page.run('speedTest()');
  assert.ok(page.element('speed').innerHTML.includes('notice.retryAfter'));
  assert.ok(page.element('speed').innerHTML.includes('RATE_LIMIT_SENTINEL'));
  assert.equal(page.run('speed.byLane.webiq.cost'), 0.014);
  assert.equal(page.element('speedBtn').disabled, false);
});

test('relevance scoring and useful-date coverage retain their documented semantics', () => {
  const page = ui();
  page.run(`
    ran={count:3,judge:'llm'};
    const graded = grades => ({rel:{ok:true,items:grades.map(grade=>({grade}))}});
    assert.equal(relevanceScore(graded([3,3,3])),10);
    assert.ok(Math.abs(relevanceScore(graded([2,2,2]))-10/3)<1e-12);
    assert.ok(Math.abs(relevanceScore(graded([3]))-10/3)<1e-12);
    assert.equal(relevanceScore(graded([0,1,0])),0);
    assert.equal(relevanceScore({rel:{ok:false}}),null);
    const result = (sources,grades)=>({search:{ok:true,results:sources},rel:{ok:true,items:grades.map(grade=>({grade}))}});
    const old={date:'2020-01-01',dateKind:'published'}, recent={date:'2020-02-01',dateKind:'published'}, missing={date:null};
    assert.equal(freshness(result([old,recent,missing],[3,2,3])).ranked,true);
    assert.equal(freshness(result([old,missing,missing],[3,2,3])).ranked,false);
    assert.equal(freshness(result([old,recent],[3,0])).time,Date.parse(old.date));
    assert.equal(freshness(result([{...recent,dateKind:'crawled'}],[3])).ranked,false);
  `);
});

test('Stop keeps finished searches, skips the judge, and frees the buttons', async () => {
  const page = ui();
  const urls = [];
  page.run("lanes = [{id:'quick',label:'Quick',ready:true},{id:'slow',label:'Slow',ready:true}]; picks = new Set(['quick','slow']); els.judge.value = 'llm';");
  page.context.fetch = (url, { body, signal }) => {
    urls.push(url);
    if (JSON.parse(body).provider === 'quick') return Promise.resolve({ json: async () => ({ ok: true, results: [], latencyMs: 5, contextChars: 0 }) });
    return new Promise((_, reject) => signal.addEventListener('abort', () => reject(new Error('aborted'))));
  };
  const done = page.run('run()');
  await new Promise(setImmediate);
  assert.equal(page.element('stopBtn').hidden, false);
  page.run('stopper.abort()');
  await done;
  assert.deepEqual(urls, ['/api/search', '/api/search']);
  assert.equal(page.run('runs.quick.status'), 'done');
  assert.equal(page.run('runs.slow.status'), 'stopped');
  assert.ok(!page.element('board').innerHTML.includes('skeleton'));
  assert.equal(page.element('stopBtn').hidden, true);
  assert.equal(page.element('runBtn').disabled, false);
});

test('every speed row uses the chart\'s columns, so bars share one scale', () => {
  const css = fs.readFileSync(path.join(__dirname, 'public/styles.css'), 'utf8');
  assert.match(css, /\.sp-row \{[^}]*grid-template-columns: subgrid/);
});

// Relevance results as the page stores them: an answer level plus one grade per result.
const GRADED = `
  els.judge.value = 'llm'; ran = { query: 'Question', count: 3, judge: 'llm' };
  const give = (id, answer, grades) => { runs[id] = { status: 'done', search: { ok: true, results: grades.map(() => ({})), latencyMs: 5, contextChars: 1 }, rel: { ok: true, answer, items: grades.map(grade => ({ grade })) } }; };
  lanes = ['a','b','c','d'].map(id => ({ id, label: id.toUpperCase(), ready: true, snippetsOnly: id === 'd' }));
`;
const row = (html, id) => html.split('<div class="b-row lane-').find((x) => x.startsWith(`${id}"`));

test('services at the same answer level tie, whatever their per-result scores', () => {
  const page = ui();
  const html = page.run(`${GRADED} give('a',3,[3,3,3]); give('b',3,[3,1,1]); give('c',2,[2,2,2]); give('d',0,[1,1,1]);
    ran.relInfo = { judge: null, latencyMs: 1, documents: 12, services: 4 }; board(lanes)`);
  for (const id of ['a', 'b']) assert.match(row(html, id), /class="v best">answer\.3 <span class="tag ranked"[^>]*>rel\.tie</);
  for (const id of ['c', 'd']) assert.doesNotMatch(row(html, id), /rel\.tie<|best">answer/);
  assert.ok(!html.includes('rel.few'));
  assert.ok(row(html, 'd').includes('lane.snippets') && !row(html, 'a').includes('lane.snippets'));
});

test('a single top service is best without a tie, and no answers at all highlight nobody', () => {
  const page = ui();
  const one = page.run(`${GRADED} give('a',3,[3,3,3]); give('b',2,[3,3,1]); board(lanes.slice(0,2))`);
  assert.match(row(one, 'a'), /best">answer\.3/);
  assert.ok(!one.includes('rel.tie<'));
  const none = page.run("give('a',0,[1,1,1]); give('b',0,[0,0,0]); board(lanes.slice(0,2))");
  assert.doesNotMatch(none, /best">answer/);
});

test('sorting by answer uses the per-result score only inside a level', () => {
  const page = ui();
  const html = page.run(`${GRADED} give('a',2,[3,3,3]); give('b',3,[3,1,1]); give('c',3,[3,3,1]); sort = { key: 'relevant', dir: 1 }; board(lanes.slice(0,3))`);
  assert.deepEqual([...html.matchAll(/b-row lane-(\w)/g)].map((m) => m[1]), ['c', 'b', 'a']);
});

test('grading only a few services warns that outdated answers can go unnoticed', () => {
  const page = ui();
  const html = page.run(`${GRADED} give('a',3,[3,3,3]); ran.relInfo = { judge: null, latencyMs: 1, documents: 3, services: 1 }; board(lanes.slice(0,1))`);
  assert.match(html, /rel\.few \{"n":1\}/);
});

test('both languages have every answer, tie, and warning text', () => {
  const text = fs.readFileSync(path.join(__dirname, 'public/i18n.js'), 'utf8');
  for (const key of ['answer.0', 'answer.1', 'answer.2', 'answer.3', 'rel.detail', 'rel.tie', 'rel.tieTitle', 'rel.few', 'lane.snippets', 'lane.snippetsTitle', 'card.together'])
    assert.equal(text.split(`'${key}':`).length - 1, 2, key);
});
