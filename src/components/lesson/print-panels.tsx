import { Fragment, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Printer, RefreshCw } from "lucide-react";
import { CALC_KIND_LABEL, type CalcKind } from "@/lib/lesson/calc-drill";
import { GRADE_LABEL, chaptersOfGrade } from "@/lib/math/chapters";
import { COMPOSE_COUNTS, COMPOSE_FORMAT_LABEL, COMPOSE_LEVEL_LABEL, composeQuestions, defaultCompose, makeRetrySet, wrongOfGrade, type ComposeConfig, type ComposeFormat, type ComposeLevel } from "@/lib/math/compose";
import { randomRng } from "@/lib/math/rng";
import type { Grade, WrongItem } from "@/lib/math/types";
import { SHEET_COUNTS, answerText, buildCalcSheet, buildQuestionSheet, calcKindsFor, choiceLetter, fractionParts, splitBlank, type Sheet } from "@/lib/print/sheet";
import { useMath } from "@/store/math";
import "./print-sheet.css";

type PrintPart = "sheet" | "answers" | "both";

/** 带分数的文字：3/8 竖着排，其余原样。 */
function Rich({ text }: { text: string }) {
  return <>{fractionParts(text).map((p, i) => p.t === "text" ? <Fragment key={i}>{p.v}</Fragment> : <span key={i} className="sheet-frac"><i>{p.n}</i><i>{p.d}</i></span>)}</>;
}

function SheetHead({ sheet, part }: { sheet: Sheet; part: "题卡" | "答案" }) {
  return <header className="sheet-head">
    <div><strong>全览数学 · {part === "答案" ? `${sheet.title}答案` : sheet.title}</strong><span>{GRADE_LABEL[sheet.grade]} · {sheet.items.length} 题</span></div>
    <span className="sheet-id">卷号 {sheet.id}</span>
  </header>;
}

function QuestionPage({ sheet }: { sheet: Sheet }) {
  const calc = sheet.kind === "calc";
  return <section className="sheet-doc sheet-questions" aria-label={`${sheet.title}题卡`}>
    <SheetHead sheet={sheet} part="题卡" />
    <p className="sheet-fields"><span>姓名 <i /></span><span>日期 <i /></span><span>用时 <i className="short" /> 分 <i className="short" /> 秒</span><span>对了 <i className="short" /> / {sheet.items.length}</span></p>
    <ol className={`sheet-grid cols-${sheet.columns}${sheet.workSpace ? " roomy" : ""}${calc ? " calc" : ""}`}>
      {sheet.items.map((it, i) => {
        const showSection = it.section && it.section !== sheet.items[i - 1]?.section;
        const sp = splitBlank(it.prompt);
        return <Fragment key={it.no}>
          {showSection ? <li className="sheet-section" aria-hidden="true">{it.section}</li> : null}
          <li className="sheet-item"><span className="sheet-no">{it.no}.</span>
            {it.choices ? <span className="sheet-q"><span className="sheet-prompt"><Rich text={it.prompt} /></span>
              <span className="sheet-choices">{it.choices.map((c, k) => <span key={k}>{choiceLetter(k)}. <Rich text={c} /></span>)}</span>
              <span className="sheet-reply">答：<i className="short" /></span></span>
              : <span className="sheet-q"><span className="sheet-prompt"><Rich text={sp.lead} /></span> <i className="blank" />{sp.tail ? <span className="sheet-tail"><Rich text={sp.tail} /></span> : null}</span>}
          </li>
        </Fragment>;
      })}
    </ol>
    <footer className="sheet-foot">题目由全览数学自带的出题器现场生成 · 答案在答案页（卷号 {sheet.id}）</footer>
  </section>;
}

function AnswerPage({ sheet }: { sheet: Sheet }) {
  const calc = sheet.kind === "calc";
  return <section className="sheet-doc sheet-answers" aria-label={`${sheet.title}答案页`}>
    <SheetHead sheet={sheet} part="答案" />
    <ol className={`sheet-key${calc ? " calc" : ""}`}>
      {sheet.items.map((it) => <li key={it.no}><b>{it.no}.</b><span><span className="sheet-ans"><Rich text={answerText(it)} /></span>{!calc && it.label ? <small>{it.label}</small> : null}{!calc && it.explain ? <em><Rich text={it.explain} /></em> : null}</span></li>)}
    </ol>
    <footer className="sheet-foot">全览数学 · 卷号 {sheet.id} · 错了的题圈出来，再想一想为什么</footer>
  </section>;
}

/** 预览 + 打印按钮。打印用浏览器自带的打印窗口（可选“另存为 PDF”），题目不离开本机。 */
export function SheetPrint({ sheet, onRegenerate, regenerateLabel = "换一份" }: { sheet: Sheet; onRegenerate?: () => void; regenerateLabel?: string }) {
  const [portalReady, setPortalReady] = useState(false);
  useEffect(() => {
    setPortalReady(true);
    return () => { delete document.body.dataset.print; };
  }, []);
  const print = (part: PrintPart) => {
    document.body.dataset.print = part;
    const clear = () => { delete document.body.dataset.print; window.removeEventListener("afterprint", clear); };
    window.addEventListener("afterprint", clear);
    try { window.print(); } catch { clear(); }
  };
  return <section className="sheet-panel" aria-label="题卡预览与打印">
    <div className="sheet-actions" role="group" aria-label="打印">
      <button type="button" className="sheet-primary" onClick={() => print("sheet")}><Printer size={16} aria-hidden="true" />打印题卡</button>
      <button type="button" onClick={() => print("answers")}>打印答案页</button>
      <button type="button" onClick={() => print("both")}>题卡 + 答案页</button>
      {onRegenerate ? <button type="button" onClick={onRegenerate}><RefreshCw size={15} aria-hidden="true" />{regenerateLabel}</button> : null}
    </div>
    <p className="sheet-hint">打印窗口里选“另存为 PDF”就能存成文件。手机上建议用电脑打印；题卡和答案页是分开的，答案不会印在题卡上。</p>
    <div className="sheet-preview" data-cols={sheet.columns}><QuestionPage sheet={sheet} /><AnswerPage sheet={sheet} /></div>
    {portalReady ? createPortal(<div className="print-root"><QuestionPage sheet={sheet} /><AnswerPage sheet={sheet} /></div>, document.body) : null}
  </section>;
}

function Chips<T extends string | number>({ label, value, options, onChange, fmt }: { label: string; value: T; options: readonly T[]; onChange: (v: T) => void; fmt?: (v: T) => string }) {
  return <div className="compose-row"><span className="compose-label" id={`lbl-${label}`}>{label}</span>
    <div className="theme-tabs" role="group" aria-labelledby={`lbl-${label}`}>{options.map((o) => <button key={String(o)} type="button" aria-pressed={value === o} onClick={() => onChange(o)}>{fmt ? fmt(o) : String(o)}</button>)}</div></div>;
}

/** 口算 / 计算题卡：选年级内的题型和题量，生成可打印的题卡 + 答案页。 */
export function PrintCards({ grade }: { grade: Grade }) {
  const kindsAll = calcKindsFor(grade);
  const [kinds, setKinds] = useState<CalcKind[]>(kindsAll);
  const [count, setCount] = useState<number>(20);
  const [columns, setColumns] = useState<2 | 3>(2);
  const [roomy, setRoomy] = useState(grade >= 4);
  const [nonce, setNonce] = useState(0);
  // 排版参数在渲染时应用，避免只改版式也重新出题。
  const generatedSheet = useMemo(() => buildCalcSheet({ grade, kinds: kinds.length ? kinds : kindsAll, count }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [grade, kinds, kindsAll, count, nonce]);
  const toggle = (k: CalcKind) => setKinds((cur) => cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k]);
  return <div className="compose-panel">
    <p className="gentle-note">打印口算题卡：题目由全览自带的出题器现场生成，每次都不一样，不联网、不收费，也不上传任何东西。</p>
    <div className="compose-row"><span className="compose-label">年级</span><strong className="compose-grade">{GRADE_LABEL[grade]}<small>（在页面上方“练习年级”里切换）</small></strong></div>
    <div className="compose-row"><span className="compose-label" id="lbl-kinds">题型</span>
      <div className="theme-tabs" role="group" aria-labelledby="lbl-kinds">{kindsAll.map((k) => <button key={k} type="button" aria-pressed={kinds.includes(k)} onClick={() => toggle(k)}>{CALC_KIND_LABEL[k]}</button>)}</div></div>
    {!kinds.length ? <p className="sheet-hint" role="status">一种都没选时，会把本年级的题型都用上。</p> : null}
    <Chips label="题量" value={count} options={SHEET_COUNTS} onChange={setCount} fmt={(n) => `${n} 道`} />
    <Chips label="每行" value={columns} options={[2, 3] as const} onChange={setColumns} fmt={(n) => `${n} 题`} />
    <div className="compose-row"><span className="compose-label">笔算空间</span><div className="theme-tabs"><button type="button" aria-pressed={roomy} onClick={() => setRoomy((v) => !v)}>每题多留一些空白</button></div></div>
    <SheetPrint sheet={{ ...generatedSheet, columns, workSpace: roomy }} onRegenerate={() => setNonce((n) => n + 1)} />
  </div>;
}

/** 练习前的组卷设置：选知识点、题型、难度、题量，可选错题优先；可以在屏幕上练，也可以打印成卷。 */
export function ComposePanel({ grade }: { grade: Grade }) {
  const [cfg, setCfg] = useState<ComposeConfig>(() => defaultCompose(grade));
  const [printing, setPrinting] = useState(0);
  const wrong = useMath((s) => s.wrong);
  const startCustom = useMath((s) => s.startCustom);
  const chapters = chaptersOfGrade(grade);
  const wrongHere = wrongOfGrade(wrong, grade);
  const set = (patch: Partial<ComposeConfig>) => { setCfg((c) => ({ ...c, ...patch })); setPrinting(0); };
  const toggle = (id: string) => set({ chapterIds: cfg.chapterIds.includes(id) ? cfg.chapterIds.filter((x) => x !== id) : [...cfg.chapterIds, id] });
  const sheet = useMemo(() => {
    if (!printing) return null;
    const r = composeQuestions(cfg, wrongHere, randomRng());
    return { sheet: buildQuestionSheet({ kind: "mixed", title: "练习卷", grade, questions: r.questions, sections: r.fromWrong ? [{ upTo: r.fromWrong, name: "再做一遍" }, { upTo: 999, name: "同考点新题" }] : undefined }), notes: r.notes };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printing]);
  return <div className="compose-panel">
    <p className="gentle-note">自己配一份练习：选知识点、题型和题量。不配也行，每日 10 题和按知识点练照常可用。</p>
    <div className="compose-row"><span className="compose-label" id="lbl-ch">知识点</span>
      <div className="compose-chapters theme-tabs" role="group" aria-labelledby="lbl-ch">{chapters.map((c) => <button key={c.id} type="button" aria-pressed={cfg.chapterIds.includes(c.id)} onClick={() => toggle(c.id)}>{c.name}</button>)}</div></div>
    <p className="sheet-hint">{cfg.chapterIds.length ? `已选 ${cfg.chapterIds.length} 个知识点。` : "一个都不选，就是本年级全部知识点。"}</p>
    <Chips label="题型" value={cfg.format} options={["any", "choice", "keypad"] as ComposeFormat[]} onChange={(v) => set({ format: v })} fmt={(v) => COMPOSE_FORMAT_LABEL[v as ComposeFormat]} />
    <Chips label="难度" value={cfg.level} options={["mixed", "basic", "advanced"] as ComposeLevel[]} onChange={(v) => set({ level: v })} fmt={(v) => COMPOSE_LEVEL_LABEL[v as ComposeLevel]} />
    <Chips label="题量" value={cfg.count} options={COMPOSE_COUNTS} onChange={(v) => set({ count: v })} fmt={(n) => `${n} 道`} />
    <div className="compose-row"><span className="compose-label">错题优先</span><div className="theme-tabs"><button type="button" aria-pressed={cfg.wrongFirst} onClick={() => set({ wrongFirst: !cfg.wrongFirst })}>先从错题本里抽{wrongHere.length ? `（本年级 ${wrongHere.length} 道）` : "（暂时没有错题）"}</button></div></div>
    {cfg.wrongFirst ? <p className="sheet-hint">错得多的先出；错题不够时，用同考点的新题补满，不会少出。</p> : null}
    <div className="quiz-actions"><button type="button" onClick={() => startCustom(cfg)}>开始练习 · {cfg.count} 道</button><button type="button" onClick={() => setPrinting((n) => n + 1)}><Printer size={16} aria-hidden="true" />打印成卷</button></div>
    {sheet ? <>{sheet.notes.map((n) => <p key={n} className="sheet-hint" role="status">{n}</p>)}<SheetPrint sheet={sheet.sheet} onRegenerate={() => setPrinting((n) => n + 1)} /></> : null}
  </div>;
}

/** 错题再练卷：先把错过的原题再做一遍，再做几道同考点新题。可在屏幕上练，也可打印。 */
export function RetryPanel({ grade, wrong }: { grade: Grade; wrong: WrongItem[] }) {
  const [count, setCount] = useState(10);
  const [printing, setPrinting] = useState(0);
  const startRetry = useMath((s) => s.startRetry);
  const sheet = useMemo(() => {
    if (!printing) return null;
    const r = makeRetrySet(wrong, count, randomRng());
    return buildQuestionSheet({ kind: "retry", title: "错题再练卷", grade, questions: r.questions, sections: [{ upTo: r.originals, name: "再做一遍" }, { upTo: 999, name: "同考点新题" }] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printing]);
  if (!wrong.length) return null;
  return <section className="surface-card retry-panel" aria-label="错题再练卷">
    <h2>错题再练卷</h2>
    <p>先把错过的题再做一遍，再做几道同考点的新题。错得多的排在前面。</p>
    <Chips label="题量" value={count} options={[6, 10, 16, 20] as const} onChange={(n) => { setCount(n); setPrinting(0); }} fmt={(n) => `${n} 道`} />
    <div className="quiz-actions"><button type="button" onClick={() => startRetry(count)}>在屏幕上练</button><button type="button" onClick={() => setPrinting((n) => n + 1)}><Printer size={16} aria-hidden="true" />打印再练卷</button></div>
    {sheet ? <SheetPrint sheet={sheet} onRegenerate={() => setPrinting((n) => n + 1)} regenerateLabel="重新出一份" /> : null}
  </section>;
}
