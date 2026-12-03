import { track } from "@/lib/telemetry";
import { ConfirmAction } from "@/components/ui/confirm-action";
import { useEffect, useMemo, useReducer, useRef, useState, type ComponentType } from "react";
import { ArrowLeft, BarChart3, BookOpen, Lightbulb, FlaskConical, Hand, MessageCircle, Presentation, ShieldAlert } from "lucide-react";
import { DEMOS, defaultParams, displayParam, lessonScript, normalizeParams, type DemoId, type Params, type Subject } from "@/lib/lesson/demos";
import { EDITIONS, SUBJECT_LABEL, editionsFor, resolveUnits, type Term } from "@/lib/lesson/curriculum";
import { modelSteps, modelTopic, topicsByUnit, topoSortTopics, traceBack, type TaxonomyTopic } from "@/lib/lesson/taxonomy";
import { hasTopicQuestions } from "@/lib/lesson/taxonomy-questions";
import { gradeStyle } from "@/lib/lesson/grade-style";
import { initialPlayer, reducePlayer, sceneAt, type PlayerAction, type PlayerState } from "@/lib/lesson/timeline";
import { TUTOR_ACTIONS, initialTutor, tutorRespond, type TutorIntent } from "@/lib/lesson/tutor";
import { GRADE_LABEL } from "@/lib/math/chapters";
import type { Grade } from "@/lib/math/types";
import { useMath } from "@/store/math";
import { hushSpeak, speakPrompt } from "@/lib/math/speak";
import { cn } from "@/lib/utils";
import { PageHeading } from "@/components/math/shell";
import { Board, PlayerControls } from "./board";
import { ImportPanel } from "./import-panel";
import { AiPanel, useAiConfig } from "./ai-panel";
import { createAiRequests } from "@/lib/lesson/ai";
import { clearClassLog, loadClassLog, masteryOf, recordAnswer, type ClassLog } from "@/lib/lesson/class-log";
import { boardAt } from "@/lib/lesson/timeline";
import { clearLesson, peekLesson } from "@/lib/lesson/today";
import { recordActivity } from "@/lib/activity";
import { Quiz, type QuizRecord } from "./quiz";
import { TopicPractice } from "./topic-practice";
import { ExplorationLabs } from "./exploration-labs";
import type { LabId } from "@/lib/lesson/exploration-labs";
import { MicroGameButton, MicroGamePanel } from "./micro-games";

/** 图谱题库和课堂同属一个按需加载的包（见 screens.ts），离线也能用。 */
export { MicroGameRoom } from "./micro-games";
export { TaxonomyBank } from "./taxonomy-bank";
export { ComposePanel, PrintCards, RetryPanel } from "./print-panels";
import { AddSubStage, AngleStage, BalanceStage, CircleStage, CylinderStage, DecimalMulStage, FractionStage, GroupShareStage, LawStage, PerimeterAreaStage, type StageProps } from "./stages-math";
import { CircuitStage, MagnetStage, PendulumStage, ShadowStage } from "./stages-science";
import { BarChartStage, MakeTenStage, PolyAreaStage } from "./stages-v10";
import { DecimalDivStage, FractionMulStage } from "./stages-v12";
import { EarthStage, FrictionStage, LeverStage, PlantStage, SlopeStage, SoundStage } from "./stages-lab";
import { ChanceStage, ClockStage, NumberLineStage, ParallelStage, PercentStage, PigeonholeStage, RmbStage, RulerStage, ScaleStage, ShapesStage, WaterStage } from "./stages-more";
import { SticksStage, AbacusStage, ColumnAddStage, ColumnMulStage, LongDivStage, MixedOpsStage, BarModelStage, UnitsStage, CalendarStage, ViewsStage, PositionStage, TransformStage, TriangleStage, DecimalStage, TallyStage, LineChartStage, FactorsStage, CuboidStage, FractionAddStage, FractionDivStage, CombosStage, ChickenRabbitStage, TreePlantStage, OddOneStage, VennStage, IdCodeStage, SquareNumbersStage, OptimizeStage, PatternStage, LogicStage } from "./stages-plus";
import { safeLocalStorage } from "@/lib/safe-storage";

const STAGES: Record<DemoId, ComponentType<StageProps>> = {
  "add-sub": AddSubStage, "group-share": GroupShareStage, fraction: FractionStage, "perimeter-area": PerimeterAreaStage, angle: AngleStage, law: LawStage,
  "decimal-mul": DecimalMulStage, balance: BalanceStage, circle: CircleStage, cylinder: CylinderStage,
  shapes: ShapesStage, rmb: RmbStage, ruler: RulerStage, clock: ClockStage, parallel: ParallelStage, chance: ChanceStage, "number-line": NumberLineStage, percent: PercentStage, pigeonhole: PigeonholeStage, scale: ScaleStage,
  magnet: MagnetStage, shadow: ShadowStage, circuit: CircuitStage, pendulum: PendulumStage, water: WaterStage,
  "make-ten": MakeTenStage, "bar-chart": BarChartStage, "poly-area": PolyAreaStage,
  "decimal-div": DecimalDivStage, "fraction-mul": FractionMulStage,
  lever: LeverStage, slope: SlopeStage, sound: SoundStage, earth: EarthStage, friction: FrictionStage, plant: PlantStage,
  sticks: SticksStage, abacus: AbacusStage, "column-add": ColumnAddStage, "column-mul": ColumnMulStage, "long-div": LongDivStage, "mixed-ops": MixedOpsStage, "bar-model": BarModelStage, units: UnitsStage, calendar: CalendarStage, views: ViewsStage, position: PositionStage, transform: TransformStage, triangle: TriangleStage, decimal: DecimalStage, tally: TallyStage, "line-chart": LineChartStage, factors: FactorsStage, cuboid: CuboidStage, "fraction-add": FractionAddStage, "fraction-div": FractionDivStage, combos: CombosStage, "chicken-rabbit": ChickenRabbitStage, "tree-plant": TreePlantStage, "odd-one": OddOneStage, venn: VennStage, "id-code": IdCodeStage, "square-numbers": SquareNumbersStage, optimize: OptimizeStage, pattern: PatternStage, logic: LogicStage,
};

const MOTION_KEY = "kaiqiao-reduce-motion";
const NARRATE_KEY = "kaiqiao-narrate";
const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

function useNarrate(): [boolean, (v: boolean) => void] {
  const [value, setValue] = useState(() => { try { return canSpeak() && localStorage.getItem(NARRATE_KEY) === "1"; } catch { return false; } });
  const set = (v: boolean) => { setValue(v); try { localStorage.setItem(NARRATE_KEY, v ? "1" : "0"); } catch { /* 忽略 */ } };
  return [value, set];
}

function useReduceMotion(): [boolean, (v: boolean) => void] {
  const [value, setValue] = useState(() => {
    if (typeof window === "undefined") return false;
    try { const saved = localStorage.getItem(MOTION_KEY); if (saved !== null) return saved === "1"; } catch { /* 隐私模式下忽略 */ }
    return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  });
  const set = (v: boolean) => { setValue(v); try { localStorage.setItem(MOTION_KEY, v ? "1" : "0"); } catch { /* 忽略 */ } };
  return [value, set];
}

export function Classroom() {
  const storeGrade = useMath((s) => s.selectedGrade);
  const [grade, setGrade] = useState<Grade>(storeGrade);
  const [term, setTerm] = useState<Term>("上");
  const [tab, setTab] = useState<Subject | "ai">("math");
  const [lab, setLab] = useState<LabId | null>(null);
  const subject: Subject = tab === "ai" ? "math" : tab;
  const [editionId, setEditionId] = useState("pep-math");
  const [open, setOpen] = useState<{ demo: DemoId; unit: string; unitId?: string; grade?: Grade; preset?: Params } | null>(() => peekLesson());
  useEffect(() => { clearLesson(); }, []);
  const editions = editionsFor(subject);
  const edition = EDITIONS.find((e) => e.id === editionId && e.subject === subject) ?? editions[0];
  const { units, fallbackNote } = resolveUnits(edition, grade, term);
  const unitTopics = useMemo(() => {
    if (subject !== "math") return new Map<string, ReturnType<typeof topicsByUnit>>();
    return new Map(units.map((u) => [u.id, topicsByUnit(u.id)]));
  }, [subject, units]);
  const style = gradeStyle(grade);
  const go = useMath((s) => s.go);
  const navNonce = useMath((s) => s.navNonce);
  // 同一页内再点导航（例如在某节课里点左侧“课堂”）也要回到课堂目录：
  // go 会把 navNonce 加一，这里听到就收起正在上的课。
  const firstNav = useRef(true);
  useEffect(() => { if (firstNav.current) { firstNav.current = false; return; } setOpen(null); setLab(null); }, [navNonce]);
  const setStoreGrade = useMath((s) => s.setGrade);
  const setStoreGradeQuiet = useMath((s) => s.setGradeQuiet);

  const [log, setLog] = useState<ClassLog>({});
  useEffect(() => { setLog(loadClassLog(safeLocalStorage())); }, [open]);

  if (open) return <LessonView demo={open.demo} grade={open.grade ?? grade} unitTitle={open.unit} unitId={open.unitId} preset={open.preset} onBack={() => { setOpen(null); window.scrollTo({ top: 0, behavior: "instant" }); }} />;

  if (lab) return <ExplorationLabs kind={tab === "ai" ? "ai" : "science"} active={lab} onSelect={setLab} grade={grade} />;
  const chooseSubject = (s: Subject | "ai") => {
    setTab(s);
    if (s !== "ai") setEditionId(editionsFor(s)[0].id);
  };
  return <div className="page-enter classroom">
    <PageHeading eyebrow="看见知识 · 动手操作 · 讲给自己听" title="互动课堂" description="选择数学、科学或 AI 小实验，动手验证自己的猜想。" />
    <section className="class-picker" aria-label="选择课程">
      <div className="class-row" role="group" aria-label="年级">{([1, 2, 3, 4, 5, 6] as Grade[]).map((g) => <button key={g} type="button" aria-pressed={grade === g} onClick={() => { track("grade_select", g); setGrade(g); setStoreGradeQuiet(g); }}>{GRADE_LABEL[g]}</button>)}</div>
      <div className="class-row">
        <div role="group" aria-label="学科" className="class-seg">{(["math", "science", "ai"] as const).map(s =>
          <button key={s} type="button" aria-pressed={tab === s} onClick={() => chooseSubject(s)}>{s === "ai" ? "AI 小实验" : SUBJECT_LABEL[s]}</button>)}</div>
        {tab !== "ai" && <><div role="group" aria-label="学期" className="class-seg">{(["上", "下"] as Term[]).map(t =>
          <button key={t} type="button" aria-pressed={term === t} onClick={() => setTerm(t)}>{`${t}册`}</button>)}</div>
          <label className="class-edition">教材<select value={edition.id} onChange={(e) => setEditionId(e.target.value)}>{editions.map(e => <option key={e.id} value={e.id}>{e.name}{e.ready ? "" : "（暂未录入）"}</option>)}</select></label></>}
      </div>
      {tab !== "ai" && <p className="class-note">{style.label}：{style.tone}</p>}
    </section>
    {tab === "ai" ? <ExplorationLabs active={null} onSelect={setLab} kind="ai" grade={grade} /> : <>
    <p className="class-source">{edition.note}</p>
    {fallbackNote ? <p className="class-fallback" role="note">{fallbackNote}</p> : null}
    {!edition.ready ? <div className="class-empty"><BookOpen size={22} /><p>{edition.name}目录还没有录入。为避免把不同版本的内容混在一起，这里暂不显示课程。</p></div>
      : units.length === 0 ? <div className="class-empty"><FlaskConical size={22} /><p>{GRADE_LABEL[grade]}{term}册的{SUBJECT_LABEL[subject]}暂时没有配套互动实验。</p></div>
      : <ol className="class-units">{units.map((u, i) => {
        const topics = unitTopics.get(u.id) ?? [];
        return <li key={u.id} className={cn("class-unit", u.demos?.length && "has-demo")}>
          <span className="class-unit-no">{i + 1}</span>
          <div><strong>{u.title}</strong>{u.demos?.length ? <small>{/复习/.test(u.title) ? `回看本册 ${u.demos.length} 节互动课` : u.demos.map((d) => DEMOS[d].title).join("、")}</small> : <small>{subject === "math" ? "暂无互动课，可去题库练习" : ""}</small>}{topics.length > 0 ? <small className="class-unit-topics">知识点：{topics.map((t) => t.name).join("、")}</small> : null}</div>
          {u.demos?.length ? <div className="class-unit-actions">{u.demos.map((d) => <button key={d} type="button" className="class-open" onClick={() => { setOpen({ demo: d, unit: u.title, unitId: u.id, preset: u.preset }); window.scrollTo({ top: 0, behavior: "instant" }); }}><Presentation size={16} />{u.demos!.length > 1 ? DEMOS[d].title.split("：")[0] : "上课"}</button>)}</div>
            : subject === "math" ? <button type="button" className="class-practice" onClick={() => { setStoreGrade(grade); go("map"); }}>去题库</button> : null}
        </li>;
      })}</ol>}
    {subject === "science" && <ExplorationLabs active={null} onSelect={setLab} kind="science" grade={grade} />}
    {grade === 3 && subject === "math" ? <section className="class-lab-entry"><Lightbulb size={20} /><div><strong>三年级理解实验室</strong><small>18 个知识单元，配分步讲解、动手小实验和单元小测</small></div><button type="button" onClick={() => { setStoreGrade(3); go("learn"); }}>进入理解实验室</button></section> : null}
    <ClassLogCard log={log} onClear={() => { clearClassLog(safeLocalStorage()); setLog({}); }} />
    <ImportPanel grade={grade} onOpen={(demo) => { const g = DEMOS[demo].grades.includes(grade) ? grade : DEMOS[demo].grades[0]; setOpen({ demo, unit: "导入资料", grade: g }); window.scrollTo({ top: 0, behavior: "instant" }); }} />
    </>}
  </div>;
}

function ClassLogCard({ log, onClear }: { log: ClassLog; onClear: () => void }) {
  const entries = (Object.entries(log) as [DemoId, NonNullable<ClassLog[DemoId]>][]).sort((a, b) => b[1].lastAt - a[1].lastAt);
  return <section className="class-log" aria-label="课堂练习记录">
    <header><BarChart3 size={18} /><strong>课堂练习记录</strong><small>只记录各课做了几题、对了几题，保存在本浏览器</small></header>
    {entries.length === 0 ? <p className="class-log-empty">还没有课堂练习记录。上完课做几道随堂练习，这里会显示掌握情况。</p>
      : <><ul>{entries.map(([id, e]) => { const m = masteryOf(e); return <li key={id}><span>{DEMOS[id].title}</span><div className="class-log-bar" aria-hidden="true"><i style={{ width: `${Math.round((m.rate ?? 0) * 100)}%` }} /></div><small>{e.correct}/{e.attempts} · {m.label}</small></li>; })}</ul>
        <ConfirmAction title="清除所有课堂练习记录？" description="原来的练习和学情不受影响。" confirmLabel="清除记录" onConfirm={onClear}><button type="button" className="class-log-clear">清除课堂记录</button></ConfirmAction></>}
  </section>;
}

type LessonProps = { demo: DemoId; grade: Grade; unitTitle: string; unitId?: string; onBack: () => void; preset?: Params };

/** 练一练入口：有题才可点；没题的知识点只显示置灰的“暂无题目”，
 *  不给可点但一按就进空面板的按钮。 */
function PracticeButton({ topic, onPractice }: { topic: TaxonomyTopic; onPractice: (t: TaxonomyTopic) => void }) {
  if (!hasTopicQuestions(topic.id)) return <button type="button" className="topic-practice-btn" disabled>暂无题目</button>;
  return <button type="button" className="topic-practice-btn" onClick={() => onPractice(topic)}>练一练 · 4 题</button>;
}

/** 诊断题交互自测：展开答案后自己判断对错（不做文本自动比对）；答错沿先修边回溯，列出要先补的知识点。 */
function DiagnosticSelfCheck({ topic, onPractice, onPlay }: { topic: TaxonomyTopic; onPractice: (t: TaxonomyTopic) => void; onPlay: (t: TaxonomyTopic) => void }) {
  const [showAnswer, setShowAnswer] = useState(false);
  const [result, setResult] = useState<"ok" | "no" | null>(null);
  const chain = useMemo(() => (result === "no" ? traceBack(topic.id) : []), [result, topic.id]);
  const answer = (ok: boolean) => {
    if (result !== null) return;
    recordActivity(safeLocalStorage(), ok);
    setResult(ok ? "ok" : "no");
  };
  return <>
    <p className="lesson-topic-diag">诊断题：{topic.diagnostic_question.question}</p>
    <details open={showAnswer} onToggle={(e) => setShowAnswer(e.currentTarget.open)}><summary>看答案</summary><p>{topic.diagnostic_question.answer}</p></details>
    {showAnswer ? <div className="diag-check" role="group" aria-label="你答对了吗">
      <span>你答对了吗？</span>
      <button type="button" className="topic-practice-btn" disabled={result !== null} onClick={() => answer(true)}>答对了</button>
      <button type="button" className="topic-practice-btn" disabled={result !== null} onClick={() => answer(false)}>没答对</button>
    </div> : null}
    <PracticeButton topic={topic} onPractice={onPractice} />
    <MicroGameButton topic={topic} onPlay={onPlay} />
    {result === "ok" ? <p className="diag-check-ok" role="status">答对了，真棒！继续练一练巩固一下吧。</p> : null}
    {result === "no" ? <div className="diag-traceback" role="status">
      <strong>先补前面的知识点</strong>
      {chain.length === 0 ? <>
        <p>这个知识点没有前置知识点，直接练一练巩固。</p>
        <PracticeButton topic={topic} onPractice={onPractice} />
      </> : <ol>{chain.map((t, i) => <li key={t.id}>
        <strong>{t.name}</strong>{i === chain.length - 1 ? <span className="diag-traceback-first">最先补</span> : null}
        <p className="lesson-topic-diag">诊断题：{t.diagnostic_question.question}</p>
        <details><summary>看答案</summary><p>{t.diagnostic_question.answer}</p></details>
        <PracticeButton topic={t} onPractice={onPractice} />
        {i === chain.length - 1 ? <MicroGameButton topic={t} onPlay={onPlay} /> : null}
      </li>)}</ol>}
    </div> : null}
  </>;
}

/** 母题精讲：取本单元代表题（拓扑排序后第一个有诊断题的知识点），
 *  步骤优先用自写的 solution_steps（无时退回答案自然分句）；无题时不渲染。 */
function ModelProblem({ topics }: { topics: TaxonomyTopic[] }) {
  const topic = useMemo(() => modelTopic(topics), [topics]);
  // 初始 -1：步骤未揭示，先点“看解答”再逐条出现；单步答案也一样，
  // 否则多数单元（答案只有一句话）会静态显示“第 1 步”，看起来像坏了。
  const [step, setStep] = useState(-1);
  const steps = useMemo(() => (topic ? modelSteps(topic) : []), [topic]);
  useEffect(() => { setStep(-1); }, [topic?.id]);
  if (!topic) return null;
  const last = step >= steps.length - 1;
  const answerOnly = steps.length === 1 && steps[0] === topic.diagnostic_question.answer.trim().replace(/[；。]+$/, "");
  return <section className="diag-traceback" aria-label="母题精讲">
    <h3>母题精讲 · {topic.name}</h3>
    <p className="lesson-topic-diag">题目：{topic.diagnostic_question.question}</p>
    {answerOnly ? (step >= 0 && <p>答案：{steps[0]}</p>) : <ol>{steps.slice(0, step + 1).map((s, i) => <li key={i}>第 {i + 1} 步：{s}</li>)}</ol>}
    {last && steps.length > 1 ? <p>答案：{topic.diagnostic_question.answer}</p> : null}
    <div className="quiz-actions">
      {last ? null : <button type="button" onClick={() => setStep((s) => s + 1)}>{step < 0 ? (answerOnly ? "看答案" : "看解答") : "下一步"}</button>}
      {step >= 0 ? <button type="button" onClick={() => setStep(-1)}>重新看</button> : null}
    </div>
  </section>;
}

/** 单元讲义：本单元知识点按先修边拓扑排序，每点一节；
 *  串联文字只写先修边事实（“先学 XX，再学 YY”），顺序本身就是“串”。 */
export function UnitHandout({ topics, onPractice, onPlay }: { topics: TaxonomyTopic[]; onPractice: (t: TaxonomyTopic) => void; onPlay: (t: TaxonomyTopic) => void }) {
  const sorted = useMemo(() => topoSortTopics(topics), [topics]);
  return <div className="lesson-handout" aria-label="单元讲义">
    <ModelProblem topics={sorted} />
    <ol>{sorted.map((t, i) => {
      const prev = i > 0 ? sorted[i - 1] : undefined;
      const linked = prev && t.prerequisites.some((p) => p.id === prev.id);
      return <li key={t.id}>
        {linked && prev ? <p className="lesson-handout-link">{`先学《${prev.name}》，再学《${t.name}》。`}</p> : null}
        <strong>{t.name}</strong>
        {t.description ? <p>{t.description}</p> : null}
        <ul>{t.mastery_criteria.map((c) => <li key={c}>{c}</li>)}</ul>
        <p className="lesson-topic-diag">诊断题：{t.diagnostic_question.question}</p>
        <details><summary>看答案</summary><p>{t.diagnostic_question.answer}</p></details>
        <PracticeButton topic={t} onPractice={onPractice} />
        <MicroGameButton topic={t} onPlay={onPlay} />
      </li>;
    })}</ol>
  </div>;
}

export function LessonView(props: LessonProps) {
  // 切课/年级有独立的课堂状态及请求域，旧课堂的 cleanup 会取消其请求。
  return <LessonSession key={`${props.demo}:${props.grade}`} {...props} />;
}

function LessonSession({ demo, grade, unitTitle, unitId, onBack, preset }: LessonProps) {
  const trackedStart = useRef(false);
  useEffect(() => { if (!trackedStart.current) { trackedStart.current = true; track("lesson_start", grade); } }, [grade]);
  const def = DEMOS[demo];
  const [aiRequests] = useState(createAiRequests);
  useEffect(() => () => aiRequests.cancel(), [aiRequests]);
  const [params, setParams] = useState<Params>(() => normalizeParams(demo, { ...defaultParams(demo), ...(preset ?? {}) }));
  const [tutor, setTutor] = useState(initialTutor);
  const [interactive, setInteractive] = useState(false);
  const [reduceMotion, setReduceMotion] = useReduceMotion();
  const [message, setMessage] = useState<string>(gradeStyle(grade).band === "low" ? "我们一起来看看吧！" : "先看老师讲一遍，再自己动手试试。");
  const [quizNonce, setQuizNonce] = useState(0);
  const [showQuiz, setShowQuiz] = useState(false);
  const [lastWrong, setLastWrong] = useState<QuizRecord | undefined>();
  const [practiceTopic, setPracticeTopic] = useState<TaxonomyTopic | null>(null);
  const [gameTopic, setGameTopic] = useState<TaxonomyTopic | null>(null);
  const [handout, setHandout] = useState(false);
  const steps = useMemo(() => lessonScript(demo, params, grade, tutor.variant), [demo, params, grade, tutor.variant]);
  const unitTopics = useMemo(() => (unitId ? topicsByUnit(unitId) : []), [unitId]);
  const [player, rawDispatch] = useReducer((s: ReturnType<typeof initialPlayer>, a: PlayerAction) => reducePlayer(steps, s, a), undefined, initialPlayer);
  const quizRef = useRef<HTMLDivElement>(null);
  // 练一练面板挂在知识点列表之后：点开后直接滚到面板跟前，否则看起来像点了没反应。
  const practiceRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (practiceTopic) practiceRef.current?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" }); }, [practiceTopic, reduceMotion]);
  // 微闯关面板同样挂在知识点列表之后，点开也滚到跟前。
  const gameRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (gameTopic) gameRef.current?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" }); }, [gameTopic, reduceMotion]);
  const stepsRef = useRef(steps);
  stepsRef.current = steps;
  const live = useRef(player);
  const epoch = useRef(0);
  const barRef = useRef<HTMLElement>(null);
  const paint = (p: PlayerState) => {
    const el = barRef.current;
    if (!el) return;
    el.style.width = `${((p.index + p.progress) / Math.max(1, stepsRef.current.length)) * 100}%`;
  };
  const publish = (next: PlayerState) => {
    live.current = next;
    paint(next);
    rawDispatch({ type: "commit", index: next.index, progress: next.progress, playing: next.playing, ended: next.ended, speed: next.speed });
  };
  // 播放时进度条直接改 DOM。只有换步、暂停或结束才提交 React，避免每帧重绘整节课。
  const dispatch = (a: PlayerAction) => {
    epoch.current += 1;
    if (a.type === "play" || a.type === "toggle" || a.type === "restart") setInteractive(false);
    publish(reducePlayer(stepsRef.current, live.current, a));
  };
  const dispatchRef = useRef(dispatch);
  dispatchRef.current = dispatch;
  const [aiCfg, setAiCfg] = useAiConfig();

  // 步骤数变化（换讲法、改参数）时，保证当前步骤仍然有效
  useEffect(() => { if (player.index > steps.length - 1) dispatchRef.current({ type: "seek", index: steps.length - 1 }); }, [steps.length, player.index]);
  useEffect(() => { if (!player.playing) live.current = player; }, [player]);

  // 播放循环：只在播放时运行。切到后台会暂停，回来不会把离开的时间一次扣完。
  useEffect(() => {
    if (!player.playing) return;
    let raf = 0;
    let last = performance.now();
    const loop = (t: number) => {
      if (!live.current.playing || document.visibilityState === "hidden") return;
      const seen = epoch.current;
      const dt = Math.min(250, t - last);
      last = t;
      const prev = live.current;
      const next = reducePlayer(stepsRef.current, prev, { type: "tick", dtMs: dt });
      if (seen !== epoch.current) {
        if (live.current.playing) raf = requestAnimationFrame(loop);
        return;
      }
      live.current = next;
      paint(next);
      if (next.index !== prev.index || next.playing !== prev.playing || next.ended !== prev.ended) {
        rawDispatch({ type: "commit", index: next.index, progress: next.progress, playing: next.playing, ended: next.ended, speed: next.speed });
      }
      if (next.playing) raf = requestAnimationFrame(loop);
    };
    const onHide = () => {
      if (document.visibilityState !== "hidden" || !live.current.playing) return;
      epoch.current += 1;
      cancelAnimationFrame(raf);
      publish(reducePlayer(stepsRef.current, live.current, { type: "pause" }));
    };
    document.addEventListener("visibilitychange", onHide);
    if (document.visibilityState !== "hidden") raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); document.removeEventListener("visibilitychange", onHide); };
  }, [player.playing]);

  const setParam = (key: string, value: number) => { aiRequests.cancel(); setParams((p) => normalizeParams(demo, { ...p, [key]: value })); };
  // 语音朗读：换到新的一步时读出老师的话；暂停时停止朗读；离开课堂时停止
  const [narrate, setNarrate] = useNarrate();
  const said = useRef<{ index: number; playing: boolean; first: boolean }>({ index: -1, playing: false, first: true });
  useEffect(() => {
    const prev = said.current;
    said.current = { index: player.index, playing: player.playing, first: false };
    if (!narrate) { hushSpeak(); return; }
    if (prev.first) return;
    if (prev.index === player.index && prev.playing && !player.playing) { hushSpeak(); return; }
    if (prev.index === player.index && prev.playing === player.playing && prev.index !== -1) return;
    const say = steps[player.index]?.say;
    if (say) speakPrompt(say);
  }, [player.index, player.playing, narrate, steps]);
  useEffect(() => () => hushSpeak(), []);

  const scene = sceneAt(steps, player.index);
  const Stage = STAGES[demo];

  const ask = (intent: TutorIntent) => {
    aiRequests.cancel();
    const reply = tutorRespond(intent, demo, grade, tutor, lastWrong);
    setTutor(reply.state);
    setMessage(reply.text);
    for (const e of reply.effects) {
      if (e.type === "restart") { setInteractive(false); rawDispatch({ type: "restart" }); }
      if (e.type === "speed") rawDispatch({ type: "speed", speed: e.speed as 0.5 | 0.75 | 1 });
      if (e.type === "interactive") { rawDispatch({ type: "pause" }); setInteractive(true); }
      if (e.type === "quiz") { setShowQuiz(true); setQuizNonce((n) => n + 1); setTimeout(() => quizRef.current?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" }), 50); }
    }
  };

  return <div className={cn("page-enter lesson-view", reduceMotion && "reduce-motion")}>
    <button type="button" className="back-button" onClick={() => { aiRequests.cancel(); onBack(); }}><ArrowLeft size={17} />返回课程目录</button>
    <header className="lesson-head">
      <p className="eyebrow">{GRADE_LABEL[grade]} · {def.subject === "math" ? "数学" : "科学"} · {unitTitle}</p>
      <h1>{def.title}</h1>
      <p>{def.summary}</p>
    </header>
    <div className="lesson-layout">
      <div className="lesson-main">
        <div className={cn("stage-wrap", interactive && "is-interactive")}>
          <div className="stage-mode">{interactive ? <><Hand size={15} />动手模式：拖一拖、点一点、调参数</> : <><Presentation size={15} />老师演示</>}
            <button type="button" onClick={() => { if (interactive) setInteractive(false); else { rawDispatch({ type: "pause" }); setInteractive(true); } }}>{interactive ? "回到演示" : "让我自己试试"}</button></div>
          <Stage params={params} scene={scene} interactive={interactive} setParam={setParam} reduceMotion={reduceMotion} />
        </div>
        <PlayerControls steps={steps} player={player} dispatch={dispatch} progressRef={barRef} />
        <Board steps={steps} player={player} grade={grade} />
      </div>
      <aside className="lesson-side">
        <section className="param-panel" aria-label="调节参数">
          <header><strong>调节参数</strong><small>结果由真实计算得出</small></header>
          {def.params.filter((p) => !p.when || p.when[1].includes(params[p.when[0]])).filter((p) => !(demo === "group-share" && ((params.mode === 0 && p.key === "total") || (params.mode === 1 && p.key === "each"))) && !(demo === "fraction-mul" && ((params.mode === 0 && (p.key === "n2" || p.key === "d2")) || (params.mode === 1 && p.key === "k"))) && !(demo === "poly-area" && params.shape !== 2 && p.key === "b")).map((spec) => spec.options
            ? <div key={spec.key} className="param-options" role="group" aria-label={spec.label}><span>{spec.label}</span><div>{spec.options.map((o, i) => <button key={o} type="button" aria-pressed={params[spec.key] === i} onClick={() => setParam(spec.key, i)} disabled={demo === "circuit" && spec.key === "broken" && i > params.bulbs}>{o}</button>)}</div></div>
            : <label key={spec.key} className="param-range"><span>{spec.label}<b>{displayParam(spec, params[spec.key])}</b></span>
              <input type="range" min={spec.min} max={demo === "fraction" && spec.key === "shaded" ? params.parts : spec.max} step={demo === "circle" && spec.key === "n" ? 2 : 1} value={params[spec.key]} onChange={(e) => setParam(spec.key, Number(e.target.value))} aria-label={spec.label} /></label>)}
        </section>
        <section className="tutor" aria-label="老师">
          <div className="tutor-bubble"><MessageCircle size={17} /><p aria-live="polite">{message}</p></div>
          <div className="tutor-actions">{TUTOR_ACTIONS.map((a) => <button key={a.intent} type="button" onClick={() => ask(a.intent)}>{a.label}</button>)}</div>
          <AiPanel requests={aiRequests} cfg={aiCfg} setCfg={(cfg) => { aiRequests.cancel(); setAiCfg(cfg); }} onReply={setMessage} context={() => ({ grade, demo, params, facts: boardAt(steps, steps.length - 1).map((v) => (v.item.kind === "column" ? v.item.lines.join(" ") : v.item.text)), lastWrong: lastWrong ? { prompt: lastWrong.q.prompt, given: lastWrong.given, answer: lastWrong.q.answer } : undefined })} />
          <p className="tutor-note"><ShieldAlert size={13} />{aiCfg.enabled && aiCfg.apiKey ? "快捷按钮由离线规则老师处理；输入框的问题交给你设置的 AI。" : "离线规则老师：按年级和你的反馈调整讲法，不联网。"}</p>
        </section>
        <label className="motion-toggle"><input type="checkbox" checked={reduceMotion} onChange={(e) => setReduceMotion(e.target.checked)} />减少动态效果</label>
        {canSpeak() ? <label className="motion-toggle"><input type="checkbox" checked={narrate} onChange={(e) => { setNarrate(e.target.checked); if (e.target.checked) speakPrompt(steps[player.index]?.say ?? ""); }} />语音朗读老师的话</label> : null}
      </aside>
    </div>
    {def.experiment ? <section className="experiment" aria-label="实验说明">
      <h2>实验记录卡</h2>
      <dl>
        <div><dt>实验目的</dt><dd>{def.experiment.goal}</dd></div>
        <div><dt>所需器材</dt><dd>{def.experiment.tools.join("、")}</dd></div>
        <div><dt>实验步骤</dt><dd><ol>{def.experiment.steps.map((s) => <li key={s}>{s}</li>)}</ol></dd></div>
        <div><dt>可调参数</dt><dd>{def.params.map((p) => p.label).join("、")}</dd></div>
        <div><dt>观察结果</dt><dd>{def.experiment.observe}</dd></div>
        <div><dt>结果解释</dt><dd>{def.experiment.explain}</dd></div>
        {def.experiment.safety ? <div className="is-safety"><dt>安全提醒</dt><dd>{def.experiment.safety}</dd></div> : null}
        <div><dt>想一想</dt><dd>{def.experiment.think}</dd></div>
      </dl>
      <p className="experiment-note">{def.experiment.virtualNote}</p>
    </section> : null}
    {unitTopics.length > 0 ? <section className="lesson-topics" aria-label="本单元知识点">
      <h2>本单元知识点</h2>
      <p className="lesson-topics-note">教材同步：人教版 2024 新版（四、五、六年级下册沿用 2012 旧版目录），本单元共 {unitTopics.length} 个知识点。</p>
      <div className="theme-tabs" role="group" aria-label="本单元知识点视图">
        <button type="button" aria-pressed={!handout} onClick={() => setHandout(false)}>逐点自测</button>
        <button type="button" aria-pressed={handout} onClick={() => setHandout(true)}>单元讲义</button>
      </div>
      {handout ? <UnitHandout topics={unitTopics} onPractice={setPracticeTopic} onPlay={setGameTopic} />
        : <ol>{unitTopics.map((t) => <li key={t.id}>
          <strong>{t.name}</strong>
          <ul>{t.mastery_criteria.map((c) => <li key={c}>{c}</li>)}</ul>
          <DiagnosticSelfCheck topic={t} onPractice={setPracticeTopic} onPlay={setGameTopic} />
        </li>)}</ol>}
    </section> : null}
    {gameTopic ? <div ref={gameRef}><MicroGamePanel topic={gameTopic} onClose={() => setGameTopic(null)} onPractice={(t) => { setGameTopic(null); setPracticeTopic(t); }} /></div> : null}
    {practiceTopic ? <div ref={practiceRef}><TopicPractice topicId={practiceTopic.id} topicName={practiceTopic.name} onClose={() => setPracticeTopic(null)} onRecord={(ok) => { recordActivity(safeLocalStorage(), ok); }} /></div> : null}
    <div ref={quizRef}>{showQuiz ? <Quiz demo={demo} grade={grade} nextLevel={tutor.level} setNextLevel={(level) => setTutor((t) => ({ ...t, level }))} nonce={quizNonce} onRecord={(r) => { aiRequests.cancel(); if (!r.ok) setLastWrong(r); const store = safeLocalStorage(); recordAnswer(store, demo, r.ok); recordActivity(store, r.ok); }} />
      : <button type="button" className="quiz-start" onClick={() => ask("quiz")}>开始随堂练习</button>}</div>
  </div>;
}
