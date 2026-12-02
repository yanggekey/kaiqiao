import { useMemo, useRef, useState } from "react";
import { CheckCircle2, XCircle } from "lucide-react";
import { CALC_KINDS_BY_GRADE, CALC_KIND_LABEL, calcFlowAnswer, calcFlowAvgSeconds, calcFlowNext, calcFlowStart, checkCalcAnswer, generateCalcDrill } from "@/lib/lesson/calc-drill";
import { randomRng } from "@/lib/math/rng";
import { GRADE_LABEL } from "@/lib/math/chapters";
import type { Grade } from "@/lib/math/types";
import { recordActivity } from "@/lib/activity";
import { safeLocalStorage } from "@/lib/safe-storage";
import { useMath } from "@/store/math";

const ROUND_SIZE = 10;

/** 计算专练：每轮 10 道程序生成的口算/笔算/速算题，答完给反馈与用时。
 *  做题数按练一练的口径记：计入“这一周”和学情“最近 7 天”，
 *  不计入累计答题、错题本和闯关星星。 */
export function CalcDrill({ grade: initialGrade }: { grade: Grade }) {
  const [grade, setGrade] = useState<Grade>(initialGrade);
  const [round, setRound] = useState(0);
  const [started, setStarted] = useState(false);
  const questions = useMemo(() => generateCalcDrill(grade, ROUND_SIZE, randomRng(), `r${round}`), [grade, round]);
  const [flow, setFlow] = useState(calcFlowStart);
  const [draft, setDraft] = useState("");
  const [result, setResult] = useState<{ ok: boolean; given: string } | null>(null);
  // 同批事件重复提交只记一次（提交按钮禁用要等 React 提交后才生效）。
  const submitted = useRef<string | null>(null);
  const startRef = useRef(0);

  const start = () => {
    setFlow(calcFlowStart());
    setDraft("");
    setResult(null);
    submitted.current = null;
    startRef.current = Date.now();
    setStarted(true);
  };
  const restart = () => { setRound((r) => r + 1); start(); };
  const changeGrade = (g: Grade) => {
    setGrade(g);
    setRound((r) => r + 1);
    setFlow(calcFlowStart());
    setDraft("");
    setResult(null);
    submitted.current = null;
    setStarted(false);
  };

  if (!started) {
    return <div>
      <p className="gentle-note">每天 10 道，练口算、笔算和速算。题目是程序现出的，每次都不一样；答完给反馈和用时。计入“这一周”和学情“最近 7 天”，不计入累计答题和闯关星星。</p>
      <div className="theme-tabs" role="group" aria-label="选择年级">{([1, 2, 3, 4, 5, 6] as Grade[]).map((g) => <button key={g} type="button" aria-pressed={grade === g} onClick={() => changeGrade(g)}>{GRADE_LABEL[g]}</button>)}</div>
      <p className="gentle-note">本轮包含：{CALC_KINDS_BY_GRADE[grade].map((k) => CALC_KIND_LABEL[k]).join("、")}。</p>
      <div className="quiz-actions"><button type="button" onClick={start}>开始专练 · {ROUND_SIZE} 道</button></div>
    </div>;
  }

  const done = flow.done;
  if (done) {
    const avg = calcFlowAvgSeconds(flow);
    return <section className="quiz" aria-label="计算专练">
      <header><strong>计算专练 · {GRADE_LABEL[grade]}</strong><span>本次 {flow.correct}/{ROUND_SIZE}</span></header>
      <p className="quiz-prompt">{flow.correct === ROUND_SIZE ? "全对了，真棒！" : `答对 ${flow.correct} 道，错的再想想。`}{avg === null ? "" : `平均每题 ${avg} 秒。`}</p>
      <div className="quiz-actions">
        <button type="button" onClick={restart}>再练一次</button>
        <button type="button" onClick={() => setStarted(false)}>换年级</button>
      </div>
    </section>;
  }

  const q = questions[flow.index];
  const submit = (given: string) => {
    if (submitted.current === q.id || !given.trim()) return;
    submitted.current = q.id;
    const ok = checkCalcAnswer(q, given);
    setResult({ ok, given: given.trim() });
    setFlow((f) => calcFlowAnswer(f, ok, Date.now() - startRef.current));
    recordActivity(safeLocalStorage(), ok);
    useMath.getState().recordLanternSubmission({ ms: Date.now() - startRef.current });
  };
  const next = () => {
    setFlow((f) => calcFlowNext(f, questions.length));
    setDraft("");
    setResult(null);
    startRef.current = Date.now();
  };
  return <section className="quiz" aria-label="计算专练">
    <header><strong>计算专练 · {GRADE_LABEL[grade]}</strong><span>第 {flow.index + 1}/{questions.length} 题 · 本次 {flow.correct}/{flow.index + (result ? 1 : 0)}</span></header>
    <p className="quiz-prompt">{q.prompt}</p>
    <form className="quiz-fill" onSubmit={(e) => { e.preventDefault(); submit(draft); }}>
      <input value={draft} onChange={(e) => setDraft(e.target.value)} inputMode={q.answer.includes("/") ? "text" : "decimal"} aria-label="填写答案" placeholder="写下答案" disabled={!!result} />
      <button type="submit" disabled={!draft.trim() || !!result}>提交</button>
    </form>
    {result ? <div className={result.ok ? "quiz-feedback is-ok" : "quiz-feedback is-bad"} role="status">
      <p>{result.ok ? <><CheckCircle2 size={18} />答对了！</> : <><XCircle size={18} />还差一点。正确答案：{q.answer}</>}</p>
      <div className="quiz-actions"><button type="button" onClick={next}>{flow.index + 1 < questions.length ? "下一题" : "看结果"}</button></div>
    </div> : null}
  </section>;
}
