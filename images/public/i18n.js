// UI strings. Static markup uses data-i18n / data-i18n-html / data-i18n-aria / data-i18n-title;
// app.js calls t(key, vars) for everything it builds at runtime. Server error messages stay in English.

const STRINGS = {
  en: {
    'doc.title': 'Image models',
    'brand.tagline': 'One prompt, GPT-Image and MAI-Image side by side: speed, quality, and instruction following',
    'home.title': 'Back to all demos',
    'lang.label': 'Interface language',
    'providers.label': 'Models',

    'editor.title': 'Prompt',
    'preset.label': 'Load a scenario',
    'group.text': 'Text in the image',
    'group.layout': 'Layouts and diagrams',
    'group.logic': 'Counting, position, and logic',
    'group.photo': 'People, products, and places',
    'group.zh': 'Chinese text',
    'prompt.label': 'Prompt',
    'checks.label': 'Checklist',
    'checks.hint': 'one requirement per line, scored per image',
    'aspect.label': 'Aspect ratio',
    'aspect.1:1': '1:1 square',
    'aspect.3:2': '3:2 landscape',
    'aspect.2:3': '2:3 portrait',
    'aspect.4:3': '4:3 landscape',
    'aspect.3:4': '3:4 portrait',
    'aspect.16:9': '16:9 wide',
    'aspect.9:16': '9:16 tall',
    'size.label': 'Resolution',
    'size.standard': 'Standard · ~1 MP',
    'size.large': 'Large · ~2.4 MP',
    'size.note': 'Every image is {w} × {h} px ({mp} MP).',
    'quality.label': 'Quality',
    'quality.hint': 'GPT-Image only',
    'quality.low': 'low',
    'quality.medium': 'medium',
    'quality.high': 'high',
    'quality.xhigh': 'xhigh',
    'quality.max': 'max',
    'quality.auto': 'auto',
    'grounding.label': 'Web grounding',
    'grounding.hint': 'MAI-Image-2.6 only',
    'grounding.title': 'MAI-Image-2.6 and 2.6-Flash can look up real-world entities on Bing before drawing them. The 2.7 models don\'t support it yet.',
    'models.label': 'Models',
    'btn.run': 'Generate on all models',
    'btn.running': 'Generating…',
    'btn.stop': 'Stop',
    'btn.stopTitle': 'Sends nothing more. A request already on its way may still be billed.',
    'runs.label': 'Runs',

    'results.title': 'Results',
    'results.legend': 'Time is measured on this server, from request to the full image. Tick each checklist item per image, or let the judge do it; click an image to compare full size.',
    'results.empty': 'Pick a scenario and press <b>Generate on all models</b>. Every model gets the same prompt at the same pixel size, in parallel, and the images line up here with their time, checklist score, and cost.',

    'judge.auto': 'Judge automatically',
    'judge.btn': 'Judge with {model}',
    'judge.running': 'Judging…',
    'judge.title': 'A vision model checks each image against the checklist, then compares all images side by side to score their quality. It is not told which model made which image.',

    'score.time': 'Time to image',
    'score.timeSub': 'request to full image',
    'score.timeRange': 'median of {n} · {min}–{max}',
    'score.slower': '{x}× the fastest',
    'score.fastest': 'fastest',
    'score.follow': 'Follows the prompt',
    'score.followSub': 'checklist items passed, of {n}',
    'score.noChecklist': 'no checklist',
    'score.notScored': 'tick the checklist',
    'score.unscored': '{n} not scored',
    'score.judging': 'judging…',
    'score.best': 'best',
    'score.quality': 'Quality',
    'score.qualitySub': 'judged side by side, 1–10; under 1 point is a toss-up',
    'score.comparing': 'comparing…',
    'score.place': '#{n} of {of}',
    'score.placeTied': '#{n} of {of}, tied',
    'score.notJudged': 'not judged yet',
    'score.stars': 'Your rating',
    'score.starsSub': '1–5 stars',
    'score.notRated': 'not rated',
    'score.cost': 'Cost per image',
    'score.costSub': 'from reported tokens × list price',
    'score.noUsage': 'usage not reported · list {out} / 1M out',
    'score.noUsageNoPrice': 'usage not reported',
    'score.tokens': '{n} output tokens',
    'score.cheapest': 'lowest',

    'card.tokens': '{n} out tokens',
    'card.download': 'Download',
    'card.sizeMismatch': 'The model returned a different size than requested.',
    'card.upscaled': 'Drawn at {w}×{h}, then upscaled by the service.',
    'card.noChecklist': 'Add a checklist to score instruction following.',
    'card.checklist': 'Checklist',
    'card.quality': 'Quality',
    'card.judge': 'Judge this checklist',
    'card.compare': 'Compare all images',
    'card.compareWaits': 'scored once every model has finished',
    'card.scores': 'scored {a} and {b}',
    'card.defects': 'Defects:',
    'card.noDefects': 'No defects found.',
    'severity.critical': 'critical',
    'severity.major': 'major',
    'severity.minor': 'minor',
    'card.yourRating': 'Your rating',
    'card.starN': '{n} stars',
    'card.revised': 'Prompt as revised by the model',

    'check.toggle': 'Score: {text}',
    'check.title': 'Click: pass → fail → not scored',
    'check.judgeSaid': '(judge: {mark})',

    'cell.off': 'Set {vars} in .env',
    'cell.generating': 'generating',
    'cell.waiting': 'waiting',
    'cell.failed': 'Request failed',
    'cell.stopped': 'Stopped',
    'head.notConfigured': 'not configured',
    'head.failed': 'failed',

    'timing.warm': 'open connection · {s}',
    'timing.cold': 'connect {connect} ms + {s}',

    'img.alt': 'Image generated by {model}',
    'img.open': 'Open the {model} image full size',
    'img.pick': 'Show run {n}',
    'lb.prev': 'Previous image',
    'lb.next': 'Next image',
    'lb.close': 'Close',
    'lb.checks': 'checklist {pass}/{total}',
    'lb.quality': 'quality {q}/10',

    'protocol.title': 'On the wire',
    'protocol.empty': 'The exact request and response for each model appear here after a run.',
    'wire.request': 'Request',
    'wire.response': 'Response (image data left out)',
    'wire.noResponse': 'no response',

    'provider.notConfigured': 'not configured',
    'provider.setHint': 'Set {vars} in images/.env',

    'notice.unreachable': 'The demo server is not reachable. Start it with uv run server.py in images/.',
    'notice.noProvider': 'No model is configured yet. Fill in GPT_IMAGE_BASE_URL / GPT_IMAGE_API_KEY and MAI_BASE_URL / MAI_API_KEY in images/.env, then restart the server.',
    'notice.noPrompt': 'Write a prompt first.',
    'notice.noModels': 'Pick at least one model.',
    'notice.serverError': 'Demo server error: {msg}',
  },

  zh: {
    'doc.title': '图像模型',
    'brand.tagline': '同一个提示词，GPT-Image 与 MAI-Image 并排对比：比速度、比质量、比指令遵循',
    'home.title': '返回所有演示',
    'lang.label': '界面语言',
    'providers.label': '模型',

    'editor.title': '提示词',
    'preset.label': '载入场景',
    'group.text': '图中文字',
    'group.layout': '版式与图表',
    'group.logic': '计数、位置与逻辑',
    'group.photo': '人物、产品与地点',
    'group.zh': '中文文字',
    'prompt.label': '提示词',
    'checks.label': '检查清单',
    'checks.hint': '每行一条要求，逐张图片打分',
    'aspect.label': '宽高比',
    'aspect.1:1': '1:1 方图',
    'aspect.3:2': '3:2 横图',
    'aspect.2:3': '2:3 竖图',
    'aspect.4:3': '4:3 横图',
    'aspect.3:4': '3:4 竖图',
    'aspect.16:9': '16:9 宽屏',
    'aspect.9:16': '9:16 竖屏',
    'size.label': '分辨率',
    'size.standard': '标准 · 约 100 万像素',
    'size.large': '大图 · 约 240 万像素',
    'size.note': '所有图片都是 {w} × {h} 像素（{mp} MP）。',
    'quality.label': '质量',
    'quality.hint': '仅 GPT-Image',
    'quality.low': '低 low',
    'quality.medium': '中 medium',
    'quality.high': '高 high',
    'quality.xhigh': '更高 xhigh',
    'quality.max': '最高 max',
    'quality.auto': '自动 auto',
    'grounding.label': '联网检索',
    'grounding.hint': '仅 MAI-Image-2.6',
    'grounding.title': 'MAI-Image-2.6 和 2.6-Flash 可以先用必应检索真实世界的人物、地点和事物，再进行绘制。2.7 系列目前不支持。',
    'models.label': '模型',
    'btn.run': '在所有模型上生成',
    'btn.running': '生成中…',
    'btn.stop': '停止',
    'btn.stopTitle': '不再发送新的请求；已经发出的请求仍可能计费。',
    'runs.label': '次数',

    'results.title': '结果',
    'results.legend': '耗时在本机服务器上测量，从发出请求到收完整张图片。逐张图片勾选检查清单，或交给评审模型；点击图片可全尺寸对比。',
    'results.empty': '选一个场景，点击<b>在所有模型上生成</b>。所有模型并行收到相同的提示词和相同的像素尺寸，图片会在这里对齐展示，附带耗时、清单得分和成本。',

    'judge.auto': '自动评审',
    'judge.btn': '用 {model} 评审',
    'judge.running': '评审中…',
    'judge.title': '由一个视觉模型对照检查清单逐项判断每张图片，再把所有图片放在一起比较并给出质量分。它不知道哪张图片出自哪个模型。',

    'score.time': '出图耗时',
    'score.timeSub': '从请求到收完整张图',
    'score.timeRange': '{n} 次中位数 · {min}–{max}',
    'score.slower': '是最快的 {x} 倍',
    'score.fastest': '最快',
    'score.follow': '指令遵循',
    'score.followSub': '通过的清单项，共 {n} 项',
    'score.noChecklist': '没有清单',
    'score.notScored': '请勾选清单',
    'score.unscored': '{n} 项未打分',
    'score.judging': '评审中…',
    'score.best': '最佳',
    'score.quality': '质量',
    'score.qualitySub': '所有图片并排评审，1–10；相差不到 1 分视为不分高下',
    'score.comparing': '比较中…',
    'score.place': '第 {n} 名，共 {of} 个',
    'score.placeTied': '并列第 {n} 名，共 {of} 个',
    'score.notJudged': '尚未评审',
    'score.stars': '你的评分',
    'score.starsSub': '1–5 星',
    'score.notRated': '未评分',
    'score.cost': '单张成本',
    'score.costSub': '返回的 token 数 × 标价',
    'score.noUsage': '未返回用量 · 标价输出 {out} / 百万',
    'score.noUsageNoPrice': '未返回用量',
    'score.tokens': '输出 {n} tokens',
    'score.cheapest': '最低',

    'card.tokens': '输出 {n} tokens',
    'card.download': '下载',
    'card.sizeMismatch': '模型返回的尺寸与请求的不同。',
    'card.upscaled': '模型以 {w}×{h} 绘制，再由服务放大。',
    'card.noChecklist': '添加检查清单即可为指令遵循打分。',
    'card.checklist': '检查清单',
    'card.quality': '质量',
    'card.judge': '评审这份清单',
    'card.compare': '比较所有图片',
    'card.compareWaits': '所有模型完成后再打分',
    'card.scores': '两次打分 {a} 和 {b}',
    'card.defects': '瑕疵：',
    'card.noDefects': '未发现瑕疵。',
    'severity.critical': '严重',
    'severity.major': '明显',
    'severity.minor': '轻微',
    'card.yourRating': '你的评分',
    'card.starN': '{n} 星',
    'card.revised': '模型改写后的提示词',

    'check.toggle': '打分：{text}',
    'check.title': '点击切换：通过 → 未通过 → 未打分',
    'check.judgeSaid': '（评审：{mark}）',

    'cell.off': '在 .env 中设置 {vars}',
    'cell.generating': '生成中',
    'cell.waiting': '等待中',
    'cell.failed': '请求失败',
    'cell.stopped': '已停止',
    'head.notConfigured': '未配置',
    'head.failed': '失败',

    'timing.warm': '复用连接 · {s}',
    'timing.cold': '建连 {connect} ms + {s}',

    'img.alt': '{model} 生成的图片',
    'img.open': '全尺寸查看 {model} 的图片',
    'img.pick': '查看第 {n} 次',
    'lb.prev': '上一张',
    'lb.next': '下一张',
    'lb.close': '关闭',
    'lb.checks': '清单 {pass}/{total}',
    'lb.quality': '质量 {q}/10',

    'protocol.title': '线上报文',
    'protocol.empty': '运行后，这里会显示每个模型的原始请求和响应。',
    'wire.request': '请求',
    'wire.response': '响应（已省略图片数据）',
    'wire.noResponse': '无响应',

    'provider.notConfigured': '未配置',
    'provider.setHint': '在 images/.env 中设置 {vars}',

    'notice.unreachable': '无法连接演示服务器。请在 images/ 中运行 uv run server.py。',
    'notice.noProvider': '还没有配置任何模型。请在 images/.env 中填写 GPT_IMAGE_BASE_URL / GPT_IMAGE_API_KEY 和 MAI_BASE_URL / MAI_API_KEY，然后重启服务器。',
    'notice.noPrompt': '请先填写提示词。',
    'notice.noModels': '请至少选择一个模型。',
    'notice.serverError': '演示服务器出错：{msg}',

    'scenario.storefront': '店铺招牌：精确文字',
    'scenario.counting': '计数与左右位置',
    'scenario.clock': '时钟、镜子与倒影',
    'scenario.product': '广告产品图',
    'scenario.infographic': '带标注的信息图',
    'scenario.portrait': '人像：手部与细节',
    'scenario.zh_poster': '中文海报：汉字渲染',
    'scenario.menu': '咖啡馆菜单：密集文字与价格',
    'scenario.languages': '一块指示牌，四种语言',
    'scenario.app_ui': '手机应用界面：标签与数字',
    'scenario.chart': '柱状图：按数据画图',
    'scenario.architecture': '云架构图：方框与箭头',
    'scenario.comic': '四格漫画：角色一致',
    'scenario.attributes': '三个人：谁穿什么、拿什么',
    'scenario.impossible': '反常识的要求',
    'scenario.landmark': '真实地标：悉尼黄昏',
    'scenario.zh_steps': '中文信息图：四个步骤',
    'scenario.zh_market': '夜市小摊：招牌与手写价目',
  },
};

export const LANGS = { zh: '中文', en: 'English' };
const KEY = 'images-demo.lang';

export let lang = detect();

function detect() {
  const fromHub = new URLSearchParams(location.search).get('lang'); // the hub passes its language
  if (fromHub && STRINGS[fromHub]) return fromHub;
  try {
    const saved = localStorage.getItem(KEY);
    if (saved && STRINGS[saved]) return saved;
  } catch { /* storage unavailable */ }
  return /^zh\b/i.test(navigator.language || '') ? 'zh' : 'en';
}

export function setLang(next) {
  if (!STRINGS[next]) return;
  lang = next;
  try { localStorage.setItem(KEY, next); } catch { /* storage unavailable */ }
  applyStatic();
}

// Missing keys fall back to English, then to the given fallback (used for scenario titles).
export function t(key, vars, fallback = key) {
  const s = STRINGS[lang][key] ?? STRINGS.en[key] ?? fallback;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)) : s;
}

export function applyStatic(root = document) {
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.title = t('doc.title');
  for (const el of root.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll('[data-i18n-html]')) el.innerHTML = t(el.dataset.i18nHtml);
  for (const el of root.querySelectorAll('[data-i18n-placeholder]')) el.placeholder = t(el.dataset.i18nPlaceholder);
  for (const el of root.querySelectorAll('[data-i18n-aria]')) el.setAttribute('aria-label', t(el.dataset.i18nAria));
  for (const el of root.querySelectorAll('[data-i18n-title]')) el.title = t(el.dataset.i18nTitle);
}
