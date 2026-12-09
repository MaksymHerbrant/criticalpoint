// Командна презентація CriticalPoint для захисту (12–15 хв).
// Запуск: node docs/final/build_slides.js  → docs/final/CriticalPoint - презентація.pptx
const path = require("path");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "../..");
const P = (p) => path.join(ROOT, p);
const OUT = P("docs/final/CriticalPoint - презентація.pptx");

const THEME = {
  name: "CriticalPoint",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1C2733", lt1: "FFFFFF", dk2: "536170", lt2: "F2F4F6",
    accent1: "0057B8", accent2: "FFD500", accent3: "1F9D55",
    accent4: "E09B00", accent5: "D92D20", accent6: "9AA5B1",
    hlink: "0057B8", folHlink: "536170",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "CriticalPoint — Data Governance by Design";
pres.author = "Команда CriticalPoint, ОІ-35";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const W = 13.333, M = 0.6;
const FOOT = "CriticalPoint — команда ОІ-35, НУ «Львівська політехніка»";

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 7.4, h: 1.8, fontSize: 40, bold: true, color: C.background1, valign: "bottom", margin: 0, align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.2, w: 7.4, h: 1.0, fontSize: 18, color: C.background2, valign: "top", margin: 0, align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "SECTION_DARK",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.6, w: 8.5, h: 1.2, fontSize: 40, bold: true, color: C.background1, valign: "bottom", margin: 0, align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 3.95, w: 8.5, h: 0.8, fontSize: 18, color: C.background2, valign: "top", margin: 0, align: "left" }, text: "" } },
  ],
  slideNumber: { x: W - 1.1, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: W - 2 * M, h: 0.8, fontSize: 30, bold: true, color: C.text1, valign: "middle", margin: 0, align: "left" }, text: "" } },
    { text: { text: FOOT, options: { x: M, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: C.text2, margin: 0 } } },
  ],
  slideNumber: { x: W - 1.1, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.text2, align: "right" },
});

let n = 0;
async function fitImage(slide, file, x, y, w, h, alt, opts = {}) {
  const meta = await sharp(P(file)).metadata();
  const r = Math.min(w / meta.width, h / meta.height);
  const iw = meta.width * r, ih = meta.height * r;
  const ix = opts.align === "left" ? x : x + (w - iw) / 2;
  const iy = opts.valign === "top" ? y : y + (h - ih) / 2;
  if (opts.frame) {
    slide.addShape(pres.shapes.RECTANGLE, { x: ix - 0.05, y: iy - 0.05, w: iw + 0.1, h: ih + 0.1, fill: { color: C.background1 }, line: { color: C.accent6, width: 0.75 }, objectName: `frame-${++n}` });
  }
  slide.addImage({ path: P(file), x: ix, y: iy, w: iw, h: ih, altText: alt, objectName: `img-${++n}` });
  return { x: ix, y: iy, w: iw, h: ih };
}
function card(slide, x, y, w, h, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: `card-${++n}` });
}
function text(slide, t, o) {
  slide.addText(t, Object.assign({ isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top", objectName: `txt-${++n}` }, o));
}
function badge(slide, x, y, num, color = C.accent1) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color }, line: { color, width: 0 }, objectName: `badge-${++n}` });
  text(slide, String(num), { x, y, w: 0.5, h: 0.5, align: "center", valign: "middle", bold: true, color: C.background1, fontSize: 16 });
}
function owner(slide, who) {
  text(slide, who, { x: W - M - 4, y: 7.0, w: 3.3, h: 0.3, fontSize: 10, color: C.text2, align: "right" });
}
function contentSlide(section, title, who) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (who) owner(s, who);
  return s;
}

(async () => {
  // ───────── 1. Титул ─────────
  pres.addSection({ title: "Вступ" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Вступ" });
  s.addText("CriticalPoint: результати діагностики авто під контролем власника", { placeholder: "title" });
  s.addText("Командний проєкт «Data Governance by Design» · група ОІ-35 · викладач Дорошенко А. В.", { placeholder: "body" });
  const team = [
    ["Гербрант Максим", "PM / бізнес-аналітик"],
    ["Якимовець Станіслав", "Data Governance Engineer"],
    ["Вагурак Микола", "архітектор / backend"],
    ["Боднар Остап", "Frontend / UX і QA"],
  ];
  team.forEach(([name, role], i) => {
    const x = M + i * 1.9;
    text(s, [{ text: name, options: { bold: true, breakLine: true } }, { text: role }], { x, y: 5.6, w: 1.8, h: 0.8, fontSize: 12, color: C.background2 });
  });
  await fitImage(s, "docs/ostap/screenshots/10_mobile_report.png", 9.0, 0.6, 3.7, 6.3, "Звіт тесту з критичними точками на смартфоні", { frame: true });
  s.addNotes("Максим. Добрий день. Ми — команда CriticalPoint. Платформа приймає результати діагностики авто від тестових станцій, перевіряє їхню якість, знаходить критичні точки і передає результати СТО, страховій і контролюючому органу лише за згодою власника або законною підставою, з фіксацією кожного кроку в журналі аудиту. Далі кожен розповість про свою частину.");

  // ───────── 2. Проблема і бачення ─────────
  pres.addSection({ title: "Аналіз і організація" });
  s = contentSlide("Аналіз і організація", "Результати діагностики є, але ділитися ними небезпечно", "Гербрант М. — PM/BA");
  card(s, M, 1.5, 3.7, 2.4);
  text(s, "~16 років", { x: M + 0.3, y: 1.7, w: 3.2, h: 0.9, fontSize: 48, bold: true, color: C.accent5 });
  text(s, "середній вік легкового авто на вторинному ринку України — зношених вузлів багато (Мінфін, 2025)", { x: M + 0.3, y: 2.65, w: 3.2, h: 1.1, fontSize: 14, color: C.text2 });
  card(s, M, 4.15, 3.7, 2.45);
  text(s, "до 2027", { x: M + 0.3, y: 4.35, w: 3.2, h: 0.9, fontSize: 48, bold: true, color: C.accent1 });
  text(s, "можуть повернути обов'язковий техконтроль для всіх авто — даних діагностики стане більше (SUD.UA, 2026)", { x: M + 0.3, y: 5.3, w: 3.2, h: 1.1, fontSize: 14, color: C.text2 });
  // Потік даних
  const fx = 4.8;
  text(s, "Як має працювати обмін", { x: fx, y: 1.5, w: 7.9, h: 0.4, fontSize: 18, bold: true });
  const flow = [["Тестова станція", "OBD-II, стенди, шини"], ["CriticalPoint", "якість Q1–Q6, критичні точки, згода, аудит"]];
  card(s, fx, 2.1, 2.4, 1.3); text(s, [{ text: flow[0][0], options: { bold: true, breakLine: true } }, { text: flow[0][1], options: { fontSize: 12, color: C.text2 } }], { x: fx + 0.2, y: 2.25, w: 2.0, h: 1.0, fontSize: 15 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: fx + 2.5, y: 2.55, w: 0.5, h: 0.4, fill: { color: C.accent6 }, line: { color: C.accent6, width: 0 }, objectName: "arrow-1" });
  card(s, fx + 3.1, 2.1, 2.6, 1.3, C.text1);
  text(s, [{ text: flow[1][0], options: { bold: true, breakLine: true } }, { text: flow[1][1], options: { fontSize: 12, color: C.background2 } }], { x: fx + 3.3, y: 2.25, w: 2.2, h: 1.0, fontSize: 15, color: C.background1 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: fx + 5.8, y: 2.55, w: 0.5, h: 0.4, fill: { color: C.accent6 }, line: { color: C.accent6, width: 0 }, objectName: "arrow-2" });
  const cons = [["Власник", "усе про своє авто"], ["СТО", "за згодою"], ["Страхова", "лише підсумок"], ["Інспектор", "критичні точки, VIN приховано"]];
  cons.forEach(([a, b], i) => {
    text(s, [{ text: a, options: { bold: true, breakLine: true } }, { text: b, options: { fontSize: 11, color: C.text2 } }], { x: fx + 6.4, y: 1.75 + i * 0.55, w: 1.6, h: 0.55, fontSize: 13 });
  });
  text(s, [
    { text: "Сьогодні: ", options: { bold: true } },
    { text: "результати лишаються в програмі станції або в паперовому акті; порогові значення механік звіряє вручну; страхова й контролюючий орган отримують дані неформально, і ніхто не знає, хто що бачив.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "Мета: ", options: { bold: true } },
    { text: "автоматично знаходити критичні точки і ділитися результатами лише в потрібному обсязі, з доказом законності кожної передачі." },
  ], { x: fx, y: 4.15, w: 7.9, h: 2.4, fontSize: 15 });
  s.addNotes("Максим. Проблема: результати діагностики розрізнені, пороги звіряють вручну, а обмін зі страховою і контролюючим органом неформальний. Авто старі, а техконтроль можуть повернути до 2027 року, тож даних стане більше. Наше бачення: станція передає дані в CriticalPoint, система перевіряє якість і знаходить критичні точки, а споживачі отримують лише той обсяг, на який є згода або законна підстава.");

  // ───────── 3. Команда і Kanban ─────────
  s = contentSlide("Аналіз і організація", "Kanban у Jira: четверо учасників, один потік задач", "Гербрант М. — PM/BA");
  const cols = [["До виконання", "беклог за пріоритетом", "—"], ["В роботі", "активна задача", "≤ 2 на учасника"], ["Перевірка", "рецензує інший учасник", "≤ 4 на дошку"], ["Готово", "прийнято у звіт / репозиторій", "—"]];
  cols.forEach(([h, d, wip], i) => {
    const x = M + i * 3.07;
    card(s, x, 1.5, 2.87, 1.9, i === 2 ? C.text1 : C.background2);
    const fg = i === 2 ? C.background1 : C.text1;
    text(s, h, { x: x + 0.25, y: 1.7, w: 2.4, h: 0.45, fontSize: 18, bold: true, color: fg });
    text(s, d, { x: x + 0.25, y: 2.2, w: 2.4, h: 0.5, fontSize: 13, color: i === 2 ? C.background2 : C.text2 });
    text(s, "WIP: " + wip, { x: x + 0.25, y: 2.8, w: 2.4, h: 0.4, fontSize: 13, bold: true, color: i === 2 ? C.accent2 : C.accent1 });
  });
  const why = [
    ["Етапи перетинаються", "вимоги, архітектура і прототип ішли паралельно — спринти різали б задачі штучно"],
    ["Нерівне навантаження", "учасник бере наступну задачу, щойно звільнився, без зобов'язань на спринт"],
    ["Рецензія іншим", "задачу в «Готово» переводить не виконавець, а колега після перевірки"],
  ];
  why.forEach(([h, d], i) => {
    const y = 3.8 + i * 1.0;
    badge(s, M, y + 0.05, i + 1);
    text(s, [{ text: h, options: { bold: true, breakLine: true } }, { text: d, options: { color: C.text2 } }], { x: M + 0.75, y, w: 6.6, h: 0.9, fontSize: 15 });
  });
  card(s, 8.1, 3.8, 4.63, 2.8);
  text(s, "Ритм роботи", { x: 8.35, y: 3.95, w: 4.2, h: 0.4, fontSize: 18, bold: true });
  text(s, [
    { text: "огляд дошки щопонеділка, 15 хв", options: { bullet: true, breakLine: true } },
    { text: "ретроспективи 04.12 і 09.12", options: { bullet: true, breakLine: true } },
    { text: "6 епіків за етапами методички", options: { bullet: true, breakLine: true } },
    { text: "спільний «паспорт проєкту» — працюємо незалежно", options: { bullet: true } },
  ], { x: 8.35, y: 4.45, w: 4.2, h: 2.0, fontSize: 14, paraSpaceAfter: 4 });
  s.addNotes("Максим. Ми обрали Kanban, бо етапи перетинаються, а навантаження у студентів нерівне. Ліміти WIP: не більше двох задач у роботі на людину і чотирьох у перевірці — так видно, де застрягає робота. Задачу закриває не виконавець, а інший учасник. Щоб працювати незалежно, на старті склали паспорт проєкту: ролі, моделі, API, матрицю доступу.");

  // ───────── 4. Вимоги ─────────
  s = contentSlide("Аналіз і організація", "18 функціональних вимог, половина — Must для демо-сценарію", "Гербрант М. — PM/BA");
  s.addChart(pres.charts.BAR, [{ name: "Вимоги", labels: ["Must", "Should", "Could", "Won't"], values: [9, 6, 1, 2] }], {
    x: M, y: 1.5, w: 5.6, h: 3.6, barDir: "bar", chartColors: [HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 14, catAxisLabelColor: HEX.dk1, catAxisLabelFontFace: "+mn-lt", catAxisOrientation: "maxMin",
    valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "Пріоритизація MoSCoW, кількість FR", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt", barGapWidthPct: 60,
  });
  text(s, [
    { text: "Must: ", options: { bold: true } }, { text: "вхід, прийом пакета, якість Q1–Q6, критичні точки, згода і відкликання, запит даних, перевірка доступу, аудит.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 6 } },
    { text: "Won't for now: ", options: { bold: true } }, { text: "e-mail сповіщення і дані з телематики виробників (EU Data Act)." },
  ], { x: M, y: 5.3, w: 5.6, h: 1.4, fontSize: 14 });
  await fitImage(s, "docs/maksym/diagrams/uc_diagram.png", 6.7, 1.45, 6.0, 5.35, "Діаграма прецедентів UC-01…UC-07", { frame: true });
  s.addNotes("Максим. Вимоги сформовано за шаблоном лабораторної № 1: бізнес-цілі, стейкхолдери, потреби, 18 функціональних вимог з трасуванням. Половина — Must: без них не працює жоден крок обов'язкового демо. Справа — 7 прецедентів і 6 ролей. Кожну вимогу перевірено за ISO/IEC/IEEE 29148.");

  // ───────── 5. SWOT ─────────
  s = contentSlide("Аналіз і організація", "SWOT: сильні в governance, слабкі в обладнанні", "Гербрант М. — PM/BA");
  const sw = [
    ["Сильні сторони", C.accent3, "governance в архітектурі з першого дня; симулятор OBD-II; єдиний паспорт проєкту; простий стек Django + Supabase"],
    ["Слабкі сторони", C.accent4, "немає реальних станцій і обладнання; четверо людей і один семестр; пороги не нормативні; немає юриста"],
    ["Можливості", C.accent1, "повернення техконтролю до 2027; законопроєкт № 8153 (гармонізація з GDPR); EU Data Act; старіння автопарку"],
    ["Загрози", C.accent5, "відтермінування реформи; витоки персональних даних; конкуренти з базами історії авто; недовіра власників"],
  ];
  sw.forEach(([h, col, d], i) => {
    const x = M + (i % 2) * 3.55, y = 1.5 + Math.floor(i / 2) * 2.65;
    card(s, x, y, 3.4, 2.5);
    s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: y + 0.28, w: 0.28, h: 0.28, fill: { color: col }, line: { color: col, width: 0 }, objectName: `dot-${i}` });
    text(s, h, { x: x + 0.65, y: y + 0.2, w: 2.6, h: 0.45, fontSize: 17, bold: true });
    text(s, d, { x: x + 0.25, y: y + 0.75, w: 2.95, h: 1.65, fontSize: 13, color: C.text2 });
  });
  text(s, "Стратегічні дії", { x: 7.9, y: 1.5, w: 4.8, h: 0.45, fontSize: 18, bold: true });
  const acts = [
    ["SO", "показати згоду, аудит і зберігання як готовність до регулювання"],
    ["WO", "брак обладнання закрити симулятором з відкритим контрактом API"],
    ["ST", "мінімізація даних, TLS до Supabase, паролі лише в .env"],
    ["WT", "звузити обсяг до Must і демо; записати резервне відео"],
  ];
  acts.forEach(([k, d], i) => {
    const y = 2.1 + i * 1.12;
    card(s, 7.9, y, 0.75, 0.75, C.text1);
    text(s, k, { x: 7.9, y, w: 0.75, h: 0.75, align: "center", valign: "middle", bold: true, color: C.background1, fontSize: 16 });
    text(s, d, { x: 8.85, y, w: 3.85, h: 0.75, valign: "middle", fontSize: 14 });
  });
  s.addNotes("Максим. Сильна сторона — governance закладено в архітектуру з першого дня. Слабка — немає реальних станцій, тому ми зробили симулятор з відкритим контрактом API. Можливості — повернення техконтролю і гармонізація з GDPR. На повторному SWOT перед захистом ризик затримки інтеграції справдився, ми його закрили днем інтеграції 09.12. Передаю слово Станіславу.");

  // ───────── 6. DG: класифікація ─────────
  pres.addSection({ title: "Data Governance" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "Data Governance" });
  s.addText("Data Governance by Design", { placeholder: "title" });
  s.addText("Якимовець Станіслав — класифікація, доступ, якість, аудит і зберігання", { placeholder: "body" });
  s.addNotes("Станіслав. Моя частина — правила управління даними і модуль прийому телеметрії.");

  s = contentSlide("Data Governance", "Чотири класи даних визначають, хто що бачить", "Якимовець С. — DG Engineer");
  const classes = [
    ["Персональні", C.accent5, "VIN і дані власника", "власник; інші — за згодою; інспектор бачить VIN як WVW***********001"],
    ["Конфіденційні", C.accent4, "звіт тесту, критичні точки, коди DTC", "власник; СТО і страхова за згодою; інспектор — лише критичні точки"],
    ["Внутрішні", C.accent1, "сира телеметрія датчиків", "станція-постачальник, власник, механік СТО зі згодою на повну історію"],
    ["Публічні", C.accent3, "зведена статистика без VIN", "усі ролі"],
  ];
  classes.forEach(([h, col, what, who], i) => {
    const x = M + i * 3.07;
    card(s, x, 1.5, 2.87, 4.4);
    s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: 1.75, w: 0.6, h: 0.6, fill: { color: col }, line: { color: col, width: 0 }, objectName: `cls-${i}` });
    text(s, h, { x: x + 0.25, y: 2.5, w: 2.4, h: 0.5, fontSize: 20, bold: true });
    text(s, what, { x: x + 0.25, y: 3.05, w: 2.4, h: 0.9, fontSize: 14, bold: true, color: C.text2 });
    text(s, [{ text: "Доступ: ", options: { bold: true } }, { text: who }], { x: x + 0.25, y: 4.0, w: 2.4, h: 1.8, fontSize: 13 });
  });
  text(s, "Підстава: ЗУ «Про захист персональних даних», GDPR як орієнтир (законопроєкт № 8153), DAMA-DMBOK.", { x: M, y: 6.15, w: 12, h: 0.5, fontSize: 14, italic: true, color: C.text2 });
  s.addNotes("Станіслав. Усі дані поділено на чотири класи. VIN разом із власником — персональні дані, тому без згоди їх не бачить ніхто, крім власника, а інспектор бачить замаскований VIN. Звіт і критичні точки — конфіденційні. Сира телеметрія — внутрішня. Від класу залежать доступ, відображення і строк зберігання.");

  // ───────── 7. Матриця доступу ─────────
  s = contentSlide("Data Governance", "Доступ = роль + згода власника або законна підстава", "Якимовець С. — DG Engineer");
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk1 } } });
  const rows = [
    [hdr("Роль"), hdr("Що отримує"), hdr("Умова")],
    ["Власник", "усе про свої авто, керування згодами", "авто належить користувачу"],
    ["Оператор станції", "тести своєї станції, симуляція", "станція = організація оператора"],
    ["Механік СТО", "історія тестів і сира телеметрія", "активна згода «повна історія»"],
    ["Страхова", "підсумок останнього звіту", "згода «підсумок» або ширша"],
    ["Інспектор", "лише критичні точки, VIN приховано", "законна підстава — техконтроль"],
    ["DG-адміністратор", "журнал аудиту, політика зберігання", "адміністративна роль"],
  ];
  s.addTable(rows, { x: M, y: 1.5, w: 8.1, colW: [2.0, 3.3, 2.8], fontSize: 14, color: HEX.dk1, fontFace: "Calibri", border: { type: "solid", pt: 0.75, color: "CCD4DC" }, rowH: 0.55, valign: "middle", margin: [0.05, 0.1, 0.05, 0.1] });
  card(s, 9.0, 1.5, 3.73, 4.95, C.text1);
  text(s, "Перевірка при кожному відкритті", { x: 9.25, y: 1.7, w: 3.3, h: 0.8, fontSize: 18, bold: true, color: C.background1 });
  text(s, [
    { text: "Згоду перевіряємо не лише під час запиту, а й щоразу, коли споживач відкриває дані.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 6 } },
    { text: "Власник відкликав згоду — наступне відкриття дає «Доступ припинено».", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 6 } },
    { text: "Кожне рішення, і дозвіл, і відмова, пишеться в журнал аудиту." },
  ], { x: 9.25, y: 2.55, w: 3.3, h: 3.8, fontSize: 14, color: C.background2 });
  s.addNotes("Станіслав. Матриця доступу: роль визначає максимальний обсяг даних, а згода власника — чи можна його отримати саме для цього авто. Страхова навіть зі згодою на повну історію отримує лише підсумок. Інспектору згода не потрібна, але він бачить тільки критичні точки. Згода перевіряється при кожному відкритті даних.");

  // ───────── 8. Якість Q1–Q6 ─────────
  s = contentSlide("Data Governance", "Ворота якості: некоректний пакет не потрапить у звіт", "Якимовець С. — DG Engineer");
  const q = [
    ["Q1", "VIN — 17 символів без I, O, Q"],
    ["Q2", "усі обов'язкові поля, є показники"],
    ["Q3", "параметр і одиниця з каталогу"],
    ["Q4", "значення в допустимому діапазоні"],
    ["Q5", "час не в майбутньому і не до початку тесту"],
    ["Q6", "для шин і гальм указано колесо FL/FR/RL/RR"],
  ];
  q.forEach(([k, d], i) => {
    const x = M + (i % 2) * 3.7, y = 1.5 + Math.floor(i / 2) * 1.05;
    card(s, x, y, 3.55, 0.9);
    text(s, k, { x: x + 0.2, y, w: 0.6, h: 0.9, valign: "middle", fontSize: 20, bold: true, color: C.accent1 });
    text(s, d, { x: x + 0.85, y, w: 2.55, h: 0.9, valign: "middle", fontSize: 14 });
  });
  text(s, [
    { text: "Порушено хоч одне правило → ", options: { bold: true } },
    { text: "HTTP 422 зі списком помилок українською. Пакет не губиться: зберігається зі статусом «Відхилено», подія quality_reject — у журналі." },
  ], { x: M, y: 4.8, w: 7.25, h: 1.2, fontSize: 15 });
  text(s, "Критичні точки: 8 параметрів з порогами «попередження» і «критично» + коди несправностей OBD-II.", { x: M, y: 5.9, w: 7.25, h: 0.8, fontSize: 14, color: C.text2 });
  await fitImage(s, "docs/ostap/screenshots/09_station.png", 8.2, 1.5, 4.5, 5.2, "Сторінка станції після відхиленого пакета", { frame: true });
  s.addNotes("Станіслав. Крок 5 демо — перевірка якості. Станція надсилає пакет через API з ключем станції. Шість правил Q1–Q6: VIN, повнота, каталог одиниць, діапазон, час і позиція колеса. Якщо щось порушено — 422 і список помилок; пакет зберігається як відхилений, щоб DG-адміністратор бачив, що станція шле браковані дані. Справа — сторінка станції після профілю invalid.");

  // ───────── 9. Аудит і зберігання ─────────
  s = contentSlide("Data Governance", "Журнал фіксує кожну дію, а дані не живуть вічно", "Якимовець С. — DG Engineer");
  text(s, "Хто · що · над чим · результат · коли", { x: M, y: 1.5, w: 6, h: 0.45, fontSize: 18, bold: true });
  const evs = ["login", "telemetry_upload", "quality_reject", "data_request", "report_view", "access_denied", "consent_grant", "consent_revoke", "retention_run"];
  evs.forEach((e, i) => {
    const x = M + (i % 3) * 2.0, y = 2.1 + Math.floor(i / 3) * 0.6;
    card(s, x, y, 1.85, 0.45);
    text(s, e, { x, y, w: 1.85, h: 0.45, align: "center", valign: "middle", fontSize: 12, fontFace: "Courier New" });
  });
  text(s, "VIN у деталях подій маскується; журнал лише доповнюється, редагувати його не можна. DG-адміністратор фільтрує події й вивантажує CSV.", { x: M, y: 4.05, w: 5.8, h: 1.2, fontSize: 14, color: C.text2 });
  text(s, "Політика зберігання", { x: 7.0, y: 1.5, w: 5.7, h: 0.45, fontSize: 18, bold: true });
  const ret = [
    ["365 днів", "сира телеметрія", "видаляється"],
    ["3 роки", "звіти і критичні точки", "VIN → SHA-256, власника відв'язано"],
    ["3 роки", "згоди і журнал аудиту", "видаляються"],
  ];
  ret.forEach(([t, what, act], i) => {
    const y = 2.05 + i * 1.12;
    card(s, 7.0, y, 5.73, 1.0);
    text(s, t, { x: 7.2, y, w: 1.6, h: 1.0, valign: "middle", fontSize: 22, bold: true, color: C.accent1 });
    text(s, [{ text: what, options: { bold: true, breakLine: true } }, { text: act, options: { color: C.text2 } }], { x: 8.9, y, w: 3.7, h: 1.0, valign: "middle", fontSize: 14 });
  });
  card(s, M, 5.55, 12.13, 1.05, C.text1);
  text(s, [{ text: "python manage.py apply_retention --dry-run", options: { fontFace: "Courier New", bold: true, color: HEX.accent2 } }, { text: "   спершу показує, що буде змінено; справжній запуск записує retention_run у журнал", options: { color: C.background2 } }], { x: M + 0.3, y: 5.55, w: 11.6, h: 1.05, valign: "middle", fontSize: 14 });
  s.addNotes("Станіслав. Єдина точка запису аудиту — функція log_event; журнал фіксує хто, що, над чим і з яким результатом. Повного VIN у журналі немає. Політика зберігання: сира телеметрія — рік, звіти через 3 роки анонімізуються: VIN замінюється хешем. Команда apply_retention має режим dry-run. Передаю слово Миколі.");

  // ───────── 10. Архітектура ─────────
  pres.addSection({ title: "Архітектура" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "Архітектура" });
  s.addText("Архітектура і обмін даними", { placeholder: "title" });
  s.addText("Вагурак Микола — компоненти, розгортання, модуль обміну і демо-сценарій", { placeholder: "body" });
  s.addNotes("Микола. Моя частина — архітектура і модуль обміну даними між організаціями.");

  s = contentSlide("Архітектура", "Шість модулів Django навколо спільного ядра", "Вагурак М. — Architect/Backend");
  await fitImage(s, "docs/mykola/diagrams/component.png", M, 1.45, 6.6, 5.3, "Діаграма компонентів", { frame: true });
  const mods = [
    ["core", "моделі, аудит, права доступу, маскування VIN"],
    ["accounts", "вхід, ролі, демо-користувачі"],
    ["telemetry", "API станції, якість, критичні точки"],
    ["garage", "авто, звіти, згоди власника"],
    ["exchange", "запити даних, політика доступу"],
    ["governance", "журнал аудиту, політика зберігання"],
  ];
  mods.forEach(([k, d], i) => {
    const y = 1.5 + i * 0.72;
    text(s, k, { x: 7.6, y, w: 1.6, h: 0.6, valign: "middle", fontSize: 15, bold: true, fontFace: "Courier New", color: C.accent1 });
    text(s, d, { x: 9.25, y, w: 3.5, h: 0.6, valign: "middle", fontSize: 14 });
  });
  card(s, 7.6, 5.95, 5.13, 0.8);
  text(s, "Django 5.1 · HTML/CSS · Supabase PostgreSQL (TLS)", { x: 7.8, y: 5.95, w: 4.8, h: 0.8, valign: "middle", fontSize: 14, bold: true });
  s.addNotes("Микола. Застосунок — Django 5.1, база — Supabase PostgreSQL через пул з'єднань, з'єднання шифрується TLS. Шість модулів: спільне ядро з аудитом і правами, і по модулю на кожну частину процесу. Модулі обміну і governance я дописав на день інтеграції. Розгортання описано на Deployment-діаграмі у звіті.");

  // ───────── 11. Sequence UC-04 ─────────
  s = contentSlide("Архітектура", "Запит СТО: роль → згода → дані → аудит", "Вагурак М. — Architect/Backend");
  await fitImage(s, "docs/mykola/diagrams/seq_uc04.png", M, 1.45, 8.1, 5.3, "Діаграма послідовності UC-04", { frame: true });
  const steps = [
    "Механік вводить VIN, обсяг і мету",
    "check_access перевіряє роль і активну згоду",
    "Відмова — причина на екрані і access_denied",
    "Дозвіл — дані в обсязі згоди і report_view",
  ];
  steps.forEach((t, i) => {
    const y = 1.6 + i * 1.25;
    badge(s, 9.05, y, i + 1, i === 2 ? C.accent5 : C.accent1);
    text(s, t, { x: 9.7, y: y - 0.1, w: 3.05, h: 0.75, valign: "middle", fontSize: 14 });
  });
  s.addNotes("Микола. Сценарій UC-04. Механік СТО вводить VIN. Політика доступу перевіряє роль, обсяг і наявність активної згоди. Відмова показує зрозумілу причину і пишеться в журнал. Дозвіл відкриває дані рівно в обсязі згоди. При кожному повторному відкритті перевірка виконується знову.");

  // ───────── 12. Демо-сценарій ─────────
  s = contentSlide("Архітектура", "Демо-сценарій: сім кроків від входу до журналу", "Вагурак М. — Architect/Backend");
  const demo = [
    ["Автентифікація", "оператор станції входить у систему"],
    ["Ініціювання обміну", "станція надсилає тест Golf, механік запитує історію"],
    ["Перевірка прав", "страхова просить повну історію — відмова за роллю"],
    ["Перевірка згоди", "власник відкликає згоду — доступ припинено"],
    ["Перевірка якості", "пакет із помилками — HTTP 422, Q1–Q6"],
    ["Передача даних", "механік — повна історія, інспектор — критичні точки"],
    ["Журнал аудиту", "DG-адміністратор бачить усі кроки, CSV"],
  ];
  demo.forEach(([h, d], i) => {
    const col = i < 4 ? 0 : 1, row = i < 4 ? i : i - 4;
    const x = M + col * 6.2, y = 1.55 + row * 1.3;
    badge(s, x, y + 0.1, i + 1, col ? C.accent3 : C.accent1);
    text(s, [{ text: h, options: { bold: true, breakLine: true } }, { text: d, options: { color: C.text2 } }], { x: x + 0.7, y, w: 5.2, h: 1.0, fontSize: 15 });
  });
  card(s, M + 6.2, 5.45, 5.93, 1.2, C.text1);
  text(s, [{ text: "E2E-01 ", options: { bold: true, color: HEX.accent2 } }, { text: "автотест проходить усі 7 кроків поспіль на чистій базі", options: { color: C.background1 } }], { x: M + 6.45, y: 5.45, w: 5.5, h: 1.2, valign: "middle", fontSize: 15 });
  s.addNotes("Микола. Ось обов'язковий демо-сценарій з п. 5.1 методичних вказівок. Ми покажемо його наживо, а якщо щось піде не так — є резервне відео. Увесь сценарій також перевіряє автотест E2E-01.");

  // ───────── 13. Три споживачі ─────────
  s = contentSlide("Архітектура", "Один авто — три різні відповіді залежно від ролі", "Вагурак М. — Architect/Backend");
  const shots = [
    ["docs/integration/screenshots/12_mechanic_full_history.png", "Механік СТО", "повна історія за згодою власника", C.accent3],
    ["docs/integration/screenshots/13_insurer_denied.png", "Страхова", "повна історія — відмова за роллю", C.accent5],
    ["docs/integration/screenshots/14_inspector_view.png", "Інспектор", "лише критичні точки, VIN приховано", C.accent4],
  ];
  for (let i = 0; i < 3; i++) {
    const [f, h, d, col] = shots[i];
    const x = M + i * 4.1;
    await fitImage(s, f, x, 1.5, 3.85, 3.9, `${h}: ${d}`, { frame: true, valign: "top" });
    s.addShape(pres.shapes.OVAL, { x, y: 5.75, w: 0.3, h: 0.3, fill: { color: col }, line: { color: col, width: 0 }, objectName: `res-${i}` });
    text(s, [{ text: h, options: { bold: true, breakLine: true } }, { text: d, options: { color: C.text2 } }], { x: x + 0.45, y: 5.65, w: 3.4, h: 0.9, fontSize: 15 });
  }
  s.addNotes("Микола. Кроки 3 і 6 демо на одному Golf. Механік зі згодою бачить усі тести і показники. Страхова просить повну історію — система відмовляє і пояснює причину. Інспектор бачить тільки критичні точки, а VIN замаскований. Передаю слово Остапу.");

  // ───────── 14. Інтерфейс ─────────
  pres.addSection({ title: "Прототип і тестування" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "Прототип і тестування" });
  s.addText("Інтерфейс і тестування", { placeholder: "title" });
  s.addText("Боднар Остап — сторінки власника, доступність і перевірка всієї системи", { placeholder: "body" });
  s.addNotes("Остап. Моя частина — те, що бачить власник авто, і перевірка всієї системи.");

  s = contentSlide("Прототип і тестування", "Звіт тесту читається як протокол техогляду", "Боднар О. — Frontend/UX, QA");
  await fitImage(s, "docs/ostap/screenshots/04_report.png", M, 1.45, 6.4, 5.3, "Звіт тесту: висновок і таблиця критичних точок", { frame: true });
  const ux = [
    [C.accent3, "Статус — формою і текстом", "коло, трикутник, ромб: читається без кольору і в чорно-білому друці"],
    [C.accent4, "Мовою власника", "українські назви показників, «Код несправності B0010» замість DTC"],
    [C.accent5, "WCAG 2.1 AA", "0 порушень axe-core на ноутбуці й смартфоні; усе працює з клавіатури"],
  ];
  ux.forEach(([col, h, d], i) => {
    const y = 1.6 + i * 1.7;
    s.addShape(pres.shapes.OVAL, { x: 7.4, y: y + 0.05, w: 0.35, h: 0.35, fill: { color: col }, line: { color: col, width: 0 }, objectName: `ux-${i}` });
    text(s, [{ text: h, options: { bold: true, breakLine: true, fontSize: 17 } }, { text: d, options: { color: C.text2 } }], { x: 7.95, y, w: 4.8, h: 1.4, fontSize: 14 });
  });
  s.addNotes("Остап. Інтерфейс побудовано як протокол техогляду: реквізити, висновок простими словами, далі критичні точки — спершу найнебезпечніші. Статус завжди має форму і текст. Усі сторінки зібрано з одного UI-кіта, тому частини різних учасників виглядають як одна система.");

  // ───────── 15. Згоди ─────────
  s = contentSlide("Прототип і тестування", "Власник сам вирішує, хто бачить дані", "Боднар О. — Frontend/UX, QA");
  await fitImage(s, "docs/ostap/screenshots/07_consent_revoked.png", M, 1.45, 6.4, 5.3, "Згоду СТО відкликано", { frame: true });
  const cs = [
    ["Надати згоду", "лише СТО або страховій, з обсягом, метою і строком"],
    ["Відкликати", "одним натисканням; запис згоди лишається як доказ"],
    ["Побачити наслідок", "механік одразу отримує «Доступ припинено»"],
  ];
  cs.forEach(([h, d], i) => {
    const y = 1.6 + i * 1.5;
    card(s, 7.4, y, 5.33, 1.3);
    badge(s, 7.6, y + 0.4, i + 1);
    text(s, [{ text: h, options: { bold: true, breakLine: true, fontSize: 17 } }, { text: d, options: { color: C.text2 } }], { x: 8.3, y: y + 0.15, w: 4.3, h: 1.05, fontSize: 14 });
  });
  text(s, "Контролюючому органу згода не потрібна: законна підстава — техконтроль.", { x: 7.4, y: 6.15, w: 5.33, h: 0.6, fontSize: 13, italic: true, color: C.text2 });
  s.addNotes("Остап. Крок 4 демо з боку власника. Згоду можна дати лише тим споживачам, яким вона потрібна за матрицею. Відкликання не видаляє запис — історія згод є доказом законності обміну. Після відкликання механік одразу отримує відмову; це перевіряє тест-кейс TC-04-09.");

  // ───────── 16. Результати тестування ─────────
  s = contentSlide("Прототип і тестування", "Усі 59 тест-кейсів пройдено, критичних дефектів немає", "Боднар О. — Frontend/UX, QA");
  const stats = [["84", "автотести Django, усі пройдено"], ["96 %", "покриття коду тестами"], ["59 / 59", "тест-кейсів пройдено"], ["0", "порушень WCAG 2.1 AA"]];
  stats.forEach(([v, l], i) => {
    const x = M + i * 3.07;
    card(s, x, 1.5, 2.87, 1.6);
    text(s, v, { x: x + 0.25, y: 1.6, w: 2.5, h: 0.85, fontSize: 40, bold: true, color: C.accent1 });
    text(s, l, { x: x + 0.25, y: 2.45, w: 2.5, h: 0.55, fontSize: 13, color: C.text2 });
  });
  s.addChart(pres.charts.BAR, [{ name: "Пройдено", labels: ["UC-01", "UC-02", "UC-03", "UC-04", "UC-05", "UC-06", "UC-07", "E2E"], values: [6, 12, 9, 12, 8, 5, 6, 1] }], {
    x: M, y: 3.35, w: 6.6, h: 3.4, barDir: "col", chartColors: [HEX.accent3], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFontSize: 12, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, catAxisLabelColor: HEX.dk2, catAxisLabelFontFace: "+mn-lt",
    valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false,
    showTitle: true, title: "Тест-кейси за прецедентами — усі пройдено", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt", barGapWidthPct: 50,
  });
  const dh = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk1 } } });
  const drows = [[dh("ID"), dh("Що знайдено"), dh("Стан")],
    ["DEF-01", "повний VIN у журналі при відмові", "Verified"],
    ["DEF-02", "відхилений пакет створював авто", "Verified"],
    ["DEF-03", "технічні назви в описі точки", "Verified"],
    ["DEF-04", "запуск падав із SQLite в URL", "Verified"],
    ["DEF-05", "таблиця без прокрутки з клавіатури", "Verified"],
    ["DEF-06", "сторінка ширша за екран телефона", "Verified"]];
  s.addTable(drows, { x: 7.45, y: 3.35, w: 5.28, colW: [0.95, 3.23, 1.1], fontSize: 12, color: HEX.dk1, fontFace: "Calibri", border: { type: "solid", pt: 0.75, color: "CCD4DC" }, rowH: 0.46, valign: "middle", margin: [0.03, 0.08, 0.03, 0.08] });
  s.addNotes("Остап. Після дня інтеграції 84 автотести, покриття 96 відсотків, усі 59 тест-кейсів пройдено, включно з наскрізним E2E-01. Знайдено шість дефектів, усі виправлено і перевірено повторно; найважливіший — повний VIN у журналі при відмові за роллю.");

  // ───────── 17. Висновки ─────────
  pres.addSection({ title: "Висновки" });
  s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Висновки" });
  s.addText("Governance — не надбудова, а частина кожного кроку", { placeholder: "title" });
  s.addText("Прототип проходить усі 7 кроків демо-сценарію і всі тести", { placeholder: "body" });
  const concl = [
    ["Що вдалося", "класифікація, матриця доступу, згода, якість Q1–Q6, аудит і зберігання працюють у коді, а не лише в документах"],
    ["Що вивчили", "Kanban з WIP-лімітами і спільний паспорт проєкту дали змогу працювати паралельно і зійтися за один день інтеграції"],
    ["Що далі", "реальні станції, реєстр МВС для перевірки власника, сповіщення про критичні точки, мобільний застосунок"],
  ];
  concl.forEach(([h, d], i) => {
    const y = 1.0 + i * 1.95;
    card(s, 8.6, y, 4.13, 1.75, "2A3846");
    text(s, [{ text: h, options: { bold: true, breakLine: true, color: HEX.lt1, fontSize: 17 } }, { text: d, options: { color: HEX.lt2 } }], { x: 8.85, y: y + 0.15, w: 3.7, h: 1.5, fontSize: 14 });
  });
  text(s, "Дякуємо! Готові до запитань.", { x: M, y: 6.2, w: 7.4, h: 0.5, fontSize: 18, bold: true, color: C.accent2 });
  s.addNotes("Максим. Підсумок: принципи Data Governance вбудовано в кожен крок — від прийому пакета до перегляду журналу. Прототип проходить увесь демо-сценарій і всі тести. Далі — підключення реальних станцій і реєстру МВС. Дякуємо, готові відповісти на запитання.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log(OUT);
})();
