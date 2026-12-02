/**
 * 微闯关小游戏面板（凑十配对、数位拼一拼、切分数。
 *
 * 复用已有演示与交互，不从零重写：
 * - 凑十配对：复用 demos.ts 的 makeTen() 算式和 MakeTenStage 的十格框
 *   画法（5 列 × 2 行、每格 34）；拖拽复用 svg-drag.ts 的 useSvgDrag。
 * - 切分数：复用 demos.ts 的 fraction() 读法和 FractionStage 的圆饼
 *   切片画法（从正上方起按份数切扇形）；拖拽同样复用 useSvgDrag。
 * - 60 秒软计时：用 timer.ts 的 shouldPublishTimer 决定什么时候刷新
 *   剩余秒数，到点只说「做到这里就很好」，不判失败、不扣分。
 * - 做完一轮按 3 道题记进小灯笼：走 store 的 recordMicroGameRound，
 *   它调同一条 recordLanternSubmission 记分路径。
 *
 * 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Gamepad2, Grid3x3, Layers3, PieChart, X } from "lucide-react";
import { fraction, makeTen } from "@/lib/lesson/demos";
import {
  MICRO_GAMES,
  MICRO_GAME_IDS,
  MICRO_GAME_ROUND_MS,
  gameForTopic,
  loadMicroGameRounds,
  microGameRemainMs,
  newMicroGameTasks,
  recordRoundPlayed,
  roundsLeftToday,
  saveMicroGameRounds,
  type FractionCompareTask,
  type FractionCutTask,
  type FractionTask,
  type MakeTenTask,
  type MicroGameId,
  type MicroGameRounds,
  type PlaceValueTask,
} from "@/lib/lesson/micro-games";
import { lanternView } from "@/lib/math/lantern";
import { todayStamp } from "@/lib/math/progress";
import { randomRng } from "@/lib/math/rng";
import { shouldPublishTimer } from "@/lib/math/timer";
import { safeLocalStorage } from "@/lib/safe-storage";
import { TopicPractice, recordTopicPractice } from "./topic-practice";
import { hasTopicQuestions } from "@/lib/lesson/taxonomy-questions";
import { topicById, type TaxonomyTopic } from "@/lib/lesson/taxonomy";
import { useMath } from "@/store/math";
import { useSvgDrag } from "./svg-drag";

/** 课堂配色（与 stages-* 保持一致）。 */
const C = { ink: "#285847", leaf: "#456e40", soft: "#e5eed9", line: "#cad9bc", gold: "#dfbd76", goldDark: "#bf9d50", red: "#c8553d", blue: "#4b6fa8", paper: "#fffdf7" };

/** 某知识点下的微闯关入口：没有对应游戏的知识点不渲染。 */
export function MicroGameButton({ topic, onPlay }: { topic: TaxonomyTopic; onPlay: (t: TaxonomyTopic) => void }) {
  const gameId = gameForTopic(topic.id);
  if (!gameId) return null;
  return <button type="button" className="topic-practice-btn micro-game-entry" onClick={() => onPlay(topic)}>微闯关 · {MICRO_GAMES[gameId].title}</button>;
}

type Phase = "ready" | "playing" | "done" | "timeup";

export function MicroGamePanel({ topic, onClose, onPractice }: { topic: TaxonomyTopic; onClose: () => void; onPractice: (t: TaxonomyTopic) => void }) {
  const gameId: MicroGameId | null = gameForTopic(topic.id);
  const meta = gameId ? MICRO_GAMES[gameId] : null;
  const today = todayStamp();
  const [rounds, setRounds] = useState<MicroGameRounds>(() => loadMicroGameRounds(safeLocalStorage(), today));
  const [phase, setPhase] = useState<Phase>("ready");
  const [roundNonce, setRoundNonce] = useState(0);
  const [taskIndex, setTaskIndex] = useState(0);
  const [startedAt, setStartedAt] = useState(0);
  const [remainMs, setRemainMs] = useState(MICRO_GAME_ROUND_MS);
  const recordMicroGameRound = useMath((s) => s.recordMicroGameRound);
  const lantern = useMath((s) => s.lantern);
  const tasks = useMemo(() => (gameId ? newMicroGameTasks(gameId, randomRng()) : []), [gameId, roundNonce]);
  const left = gameId ? roundsLeftToday(rounds, gameId, today) : 0;
  const task = tasks[taskIndex];

  // 60 秒软计时：只在剩余秒数变化或到点时刷新显示（复用 shouldPublishTimer）。
  useEffect(() => {
    if (phase !== "playing" || !startedAt) return;
    const id = window.setInterval(() => {
      const remain = microGameRemainMs(startedAt, Date.now());
      if (remain <= 0) { setPhase("timeup"); return; }
      if (shouldPublishTimer(remain, 250)) setRemainMs(remain);
    }, 250);
    return () => window.clearInterval(id);
  }, [phase, startedAt]);

  if (!gameId || !meta) return null;

  const startRound = () => {
    const stamp = todayStamp();
    const storage = safeLocalStorage();
    const latest = storage ? loadMicroGameRounds(storage, stamp) : rounds;
    if (!roundsLeftToday(latest, gameId, stamp)) { setRounds(latest); return; }
    const next = recordRoundPlayed(latest, gameId, stamp);
    setRounds(next);
    saveMicroGameRounds(storage, next);
    setTaskIndex(0);
    setStartedAt(Date.now());
    setRemainMs(MICRO_GAME_ROUND_MS);
    setPhase("playing");
  };
  const nextTask = () => {
    if (microGameRemainMs(startedAt, Date.now()) <= 0) { setPhase("timeup"); return; }
    if (taskIndex + 1 >= tasks.length) {
      recordMicroGameRound({ ms: Math.max(0, Date.now() - startedAt) });
      setPhase("done");
    } else {
      setTaskIndex(taskIndex + 1);
    }
  };
  const again = () => { setRoundNonce((n) => n + 1); startRound(); };

  const lv = lanternView(lantern, today, new Date());
  return <section className="micro-game" aria-label={`微闯关：${meta.title}`}>
    <header className="micro-game-head">
      <strong>微闯关 · {meta.title}</strong>
      <button type="button" className="micro-game-close" onClick={onClose} aria-label="关掉微闯关"><X size={18} /></button>
    </header>

    {phase === "ready" ? <>
      <p className="micro-game-note">{meta.intro}</p>
      <p className="micro-game-note">一轮 3 道小题，60 秒，慢慢来，做不完也没关系。</p>
      {left > 0 ? <>
        <p className="micro-game-note">今天还能玩 {left} 轮。</p>
        <div className="micro-game-actions"><button type="button" className="topic-practice-btn" onClick={startRound}>开始玩</button></div>
      </> : <p className="micro-game-note" role="status">今天已经玩过 3 轮啦，明天再来玩吧。</p>}
    </> : null}

    {phase === "playing" && task ? <>
      <p className="micro-game-note">第 {taskIndex + 1} 题 / 共 3 题</p>
      <div className="micro-game-bar" aria-label={`还剩 ${Math.ceil(remainMs / 1000)} 秒`}><i style={{ width: `${Math.round((remainMs / MICRO_GAME_ROUND_MS) * 100)}%` }} /></div>
      <p className="micro-game-note">还剩 {Math.ceil(remainMs / 1000)} 秒，不着急，慢慢来。</p>
      {gameId === "make-ten-pair" && task.kind === "make-ten"
        ? <MakeTenBoard key={`${roundNonce}-${taskIndex}`} task={task} onDone={nextTask} />
        : null}
      {task.kind === "place" && <PlaceValueBoard key={`${roundNonce}-${taskIndex}`} task={task} onDone={nextTask} />}
      {gameId === "cut-fraction" && (task.kind === "cut" || task.kind === "compare")
        ? <FractionBoard key={`${roundNonce}-${taskIndex}`} task={task} onDone={nextTask} />
        : null}
    </> : null}

    {phase === "done" ? <>
      <p className="micro-game-done" role="status">都做完啦，真棒！</p>
      <p className="micro-game-note">这一轮算 3 道题。{lv.litToday ? "今天的小灯笼已经点亮啦！" : `小灯笼今天攒了 ${lv.countedToday} 道，还差 ${lv.remainingToday} 道点亮。`}</p>
      <div className="micro-game-actions">
        {hasTopicQuestions(topic.id) ? <button type="button" className="topic-practice-btn" onClick={() => onPractice(topic)}>练一练 · 4 题</button> : null}
        {left > 0 ? <button type="button" className="topic-practice-btn" onClick={again}>再玩一轮</button> : null}
        <button type="button" className="topic-practice-btn" onClick={onClose}>关掉</button>
      </div>
    </> : null}

    {phase === "timeup" ? <>
      <p className="micro-game-done" role="status">做到这里就很好！</p>
      <p className="micro-game-note">这一轮先到这里，休息一下再玩吧。</p>
      <div className="micro-game-actions">
        {left > 0 ? <button type="button" className="topic-practice-btn" onClick={again}>再玩一轮</button> : null}
        <button type="button" className="topic-practice-btn" onClick={onClose}>关掉</button>
      </div>
    </> : null}
  </section>;
}

const gameIcons = { "make-ten-pair": Grid3x3, "place-value": Layers3, "cut-fraction": PieChart };

export function MicroGameRoom() {
  const [active, setActive] = useState<TaxonomyTopic | null>(null);
  const [practice, setPractice] = useState(false);
  const back = useRef<HTMLButtonElement>(null);
  const lastGame = useRef<MicroGameId | null>(null);
  const room = useRef<HTMLElement>(null);
  const stamp = todayStamp();
  useEffect(() => {
    if (active) back.current?.focus();
    else if (lastGame.current) room.current?.querySelector<HTMLButtonElement>(`[data-game="${lastGame.current}"]`)?.focus();
  }, [active, practice]);
  if (active) return <div className="bank-focus">
    <button ref={back} type="button" className="bank-back" onClick={() => { setActive(null); setPractice(false); }}><ArrowLeft size={17} />返回小游戏</button>
    {practice
      ? <TopicPractice topicId={active.id} topicName={active.name} onClose={() => setActive(null)} onRecord={recordTopicPractice} />
      : <MicroGamePanel key={active.id} topic={active} onClose={() => setActive(null)} onPractice={() => setPractice(true)} />}
  </div>;
  return <section ref={room} aria-label="数学小游戏" className="game-room">
    <p className="bank-muted"><Gamepad2 size={17} aria-hidden="true" />每轮 3 题，完成后计入小灯笼。</p>
    <ul className="game-room-grid">
      {MICRO_GAME_IDS.map(id => {
        const meta = MICRO_GAMES[id];
        const topic = topicById(meta.topicIds[0]);
        if (!topic) return null;
        const Icon = gameIcons[id];
        const left = roundsLeftToday(loadMicroGameRounds(safeLocalStorage(), stamp), id, stamp);
        return <li key={id}><button type="button" className="game-room-card" data-game={id} onClick={() => { lastGame.current = id; setPractice(false); setActive(topic); }}>
          <span className="game-room-art" aria-hidden="true"><Icon size={36} strokeWidth={1.6} /></span>
          <span className="game-room-copy"><strong>{meta.title}</strong><span>{meta.intro}</span><small>{["","一","二","三","四","五","六"][topic.grade]}年级 · 今日剩 {left} 轮</small></span>
          <ArrowRight size={18} aria-hidden="true" />
        </button></li>;
      })}
    </ul>
  </section>;
}

function PlaceValueBoard({ task, onDone }: { task: PlaceValueTask; onDone: () => void }) {
  const [selection, setSelection] = useState<number | null>(null);
  const solved = selection === task.answer;
  return <div className="place-game">
    <p className="quiz-prompt">这三个数位合起来是多少？</p>
    <div className="place-columns" aria-label="数位表">
      {task.digits.map((digit, index) => <div key={index}>
        <strong>{["百位", "十位", "个位"][index]}</strong>
        <span className="place-count">{digit}</span>
        <span className={`place-blocks place-blocks--${index}`} aria-hidden="true">
          {Array.from({ length: digit }, (_, i) => <i key={i} />)}
          {!digit && <span>—</span>}
        </span>
      </div>)}
    </div>
    <div className="place-options" aria-label="选一个答案">
      {task.options.map(value => <button key={value} type="button" aria-pressed={selection === value} disabled={solved} onClick={() => setSelection(value)}>{value}</button>)}
    </div>
    <p className="place-feedback" role="status">{solved ? `${task.digits[0] * 100} + ${task.digits[1] * 10} + ${task.digits[2]} = ${task.answer}` : selection !== null ? "再对一对百位、十位、个位。没有方块的那一位写 0。" : ""}</p>
    {solved && <button type="button" className="topic-practice-btn" onClick={onDone}>下一题</button>}
  </div>;
}

/** 点按几乎没移动就松开，算一次点按（点圆片也能放进框里）。 */
const TAP_PX = 8;

// ———————————— 凑十配对 ————————————

/**
 * 十格框画法复用 MakeTenStage：5 列 × 2 行，每格 34，左上角 (40, 50)。
 * 框里先放 a 个红圆片，托盘里放 need + 2 个蓝圆片（多 2 个，要数一数
 * 空格子，满了就停）；拖进框里或点一下，就放一个进去。
 */
function MakeTenBoard({ task, onDone }: { task: MakeTenTask; onDone: () => void }) {
  const cell = 34, fx = 40, fy = 50;
  const frame = (i: number) => ({ x: fx + (i % 5) * cell + cell / 2, y: fy + Math.floor(i / 5) * cell + cell / 2 });
  const [placed, setPlaced] = useState(0);
  const [drag, setDrag] = useState<{ j: number; x: number; y: number } | null>(null);
  const active = useRef<number | null>(null);
  const downAt = useRef<{ x: number; y: number } | null>(null);
  const done = placed >= task.need;
  const r = makeTen({ a: task.a, b: task.need });
  const trayCount = task.need + 2 - placed;
  const inFrame = (p: { x: number; y: number }) => p.x >= fx && p.x <= fx + 5 * cell && p.y >= fy && p.y <= fy + 2 * cell;
  const handlers = useSvgDrag(
    (p) => {
      if (!downAt.current) downAt.current = p;
      if (done || active.current === null) return;
      setDrag({ j: active.current, x: p.x, y: p.y });
    },
    (p) => {
      const j = active.current;
      const down = downAt.current;
      active.current = null;
      downAt.current = null;
      setDrag(null);
      if (done || j === null || !down) return;
      if (Math.hypot(p.x - down.x, p.y - down.y) < TAP_PX) {
        // 点一下圆片：也放一个进去
        setPlaced((n) => Math.min(task.need, n + 1));
        return;
      }
      if (inFrame(p)) setPlaced((n) => Math.min(task.need, n + 1));
    },
  );
  return <figure className="stage"><svg viewBox="0 0 440 230" role="img" aria-label={`十格框里有 ${task.a} 个红圆片，拖蓝圆片进来凑满 10`} {...handlers}>
    <text x="220" y="26" textAnchor="middle" className="stage-hint">十格框里有 {task.a} 个，还差几个满 10？拖圆片进来，也可以点一下圆片。</text>
    <text x="40" y="44" className="stage-label">十格框</text>
    {Array.from({ length: 10 }, (_, i) => <rect key={i} x={fx + (i % 5) * cell} y={fy + Math.floor(i / 5) * cell} width={cell} height={cell} fill={done ? "#f3f8ea" : C.paper} stroke={C.ink} strokeWidth="1.5" />)}
    {Array.from({ length: task.a }, (_, i) => { const p = frame(i); return <circle key={`a${i}`} cx={p.x} cy={p.y} r="12" fill={C.red} />; })}
    {Array.from({ length: placed }, (_, k) => { const p = frame(task.a + k); return <circle key={`b${k}`} cx={p.x} cy={p.y} r="12" fill={C.blue} />; })}
    {!done && Array.from({ length: trayCount }, (_, j) => {
      if (drag && drag.j === j) return null;
      return <circle key={`t${j}`} cx={78 + j * 46} cy={196} r="12" fill={C.blue}
        style={{ cursor: "pointer" }}
        onPointerDown={() => { active.current = j; }} />;
    })}
    {drag ? <circle cx={drag.x} cy={drag.y} r="12" fill={C.blue} /> : null}
    {!done ? <text x="220" y="228" textAnchor="middle" className="stage-label">已经放了 {placed} 个</text> : null}
    {done ? <text x="220" y="186" textAnchor="middle" className="stage-result">{task.a} 加 {task.need}，正好凑成 10！{r.expr}</text> : null}
  </svg>
  <div className="micro-game-actions">{done
    ? <button type="button" className="topic-practice-btn" onClick={onDone}>下一题</button>
    : <button type="button" className="topic-practice-btn" onClick={() => setPlaced(n => Math.min(task.need, n + 1))}>放入 1 枚圆片</button>}
  </div>
  </figure>;
}

// ———————————— 切分数 ————————————

/** 圆饼切片画法复用 FractionStage：从正上方起，按份数切扇形。 */
function slicePath(cx: number, cy: number, radius: number, parts: number, i: number): string {
  const a0 = (i / parts) * 2 * Math.PI - Math.PI / 2;
  const a1 = ((i + 1) / parts) * 2 * Math.PI - Math.PI / 2;
  return `M${cx} ${cy} L${cx + radius * Math.cos(a0)} ${cy + radius * Math.sin(a0)} A${radius} ${radius} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${cx + radius * Math.cos(a1)} ${cy + radius * Math.sin(a1)} Z`;
}

function sliceCentroid(cx: number, cy: number, radius: number, parts: number, i: number): { x: number; y: number } {
  const mid = ((i + 0.5) / parts) * 2 * Math.PI - Math.PI / 2;
  return { x: cx + radius * 0.55 * Math.cos(mid), y: cy + radius * 0.55 * Math.sin(mid) };
}

/** 切分数：前两题把 1 块拖到盘子里（点一下选中，再点盘子也可以），第三题比一比哪块大。 */
function FractionBoard({ task, onDone }: { task: FractionTask; onDone: () => void }) {
  if (task.kind === "compare") return <CompareBoard task={task} onDone={onDone} />;
  return <CutBoard task={task} onDone={onDone} />;
}

function CutBoard({ task, onDone }: { task: FractionCutTask; onDone: () => void }) {
  const cx = 140, cy = 112, R = 82;
  const plate = { x: 348, y: 112, r: 62 };
  const [placed, setPlaced] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [drag, setDrag] = useState<{ i: number; x: number; y: number } | null>(null);
  const active = useRef<number | null>(null);
  const downAt = useRef<{ x: number; y: number } | null>(null);
  const done = placed !== null;
  const r = fraction({ parts: task.parts, shaded: 1 });
  const onPlate = (p: { x: number; y: number }) => Math.hypot(p.x - plate.x, p.y - plate.y) < plate.r + 14;
  const handlers = useSvgDrag(
    (p) => {
      if (!downAt.current) downAt.current = p;
      if (done || active.current === null) return;
      setDrag({ i: active.current, x: p.x, y: p.y });
    },
    (p) => {
      const i = active.current;
      const down = downAt.current;
      active.current = null;
      downAt.current = null;
      setDrag(null);
      if (done || !down) return;
      if (Math.hypot(p.x - down.x, p.y - down.y) < TAP_PX) {
        // 点一下：点盘子就把选中的那块放上去；点一块就选中它
        if (onPlate(p)) { if (selected !== null) setPlaced(selected); return; }
        if (i !== null) setSelected((s) => (s === i ? null : i));
        return;
      }
      if (i === null) return;
      if (onPlate(p)) setPlaced(i);
      else setSelected(null);
    },
  );
  return <figure className="stage"><svg viewBox="0 0 440 230" role="img" aria-label={`把蛋糕平均切成 ${task.parts} 块，拿 1 块放到盘子里`} {...handlers}>
    <text x="220" y="26" textAnchor="middle" className="stage-hint">把蛋糕平均切成 {task.parts} 块，拿 1 块放到盘子里。</text>
    <circle cx={plate.x} cy={plate.y} r={plate.r} fill={C.paper} stroke={C.ink} strokeWidth="2" strokeDasharray="6 4" />
    {Array.from({ length: task.parts }, (_, i) => {
      const c = sliceCentroid(cx, cy, R, task.parts, i);
      if (done && placed === i) {
        const dx = plate.x - c.x, dy = plate.y - c.y;
        return <path key={i} d={slicePath(cx, cy, R, task.parts, i)} fill={C.gold} stroke={C.ink} strokeWidth="1.5" transform={`translate(${dx} ${dy})`} />;
      }
      if (drag && drag.i === i) return null;
      return <path key={i} d={slicePath(cx, cy, R, task.parts, i)} fill={selected === i ? C.gold : C.paper} stroke={selected === i ? C.goldDark : C.ink} strokeWidth={selected === i ? 3 : 1.5}
        style={{ cursor: done ? "default" : "pointer" }}
        onPointerDown={() => { active.current = i; }} />;
    })}
    {drag ? (() => { const c = sliceCentroid(cx, cy, R, task.parts, drag.i); return <path d={slicePath(cx, cy, R, task.parts, drag.i)} fill={C.gold} stroke={C.ink} strokeWidth="1.5" transform={`translate(${drag.x - c.x} ${drag.y - c.y})`} />; })() : null}
    <text x={plate.x} y={plate.y + plate.r + 18} textAnchor="middle" className="stage-label">盘子</text>
    {selected !== null && !done ? <text x="220" y="212" textAnchor="middle" className="stage-hint">点一下盘子，把这块放上去。</text> : null}
    {done ? <text x="220" y="212" textAnchor="middle" className="stage-result">这就是 {r.text}！一块蛋糕的 {r.text}。</text> : null}
  </svg>
  <div className="micro-game-actions">{done
    ? <button type="button" className="topic-practice-btn" onClick={onDone}>下一题</button>
    : <button type="button" className="topic-practice-btn" onClick={() => setPlaced(selected ?? 0)}>把 1 块放到盘子</button>}
  </div>
  </figure>;
}

/** 分数比大小（进阶）：两块蛋糕各涂了 1 块，点一点大的那一块。答错只提示再看一看，不扣分。 */
function CompareBoard({ task, onDone }: { task: FractionCompareTask; onDone: () => void }) {
  const [picked, setPicked] = useState<"left" | "right" | null>(null);
  const [wrong, setWrong] = useState(false);
  const done = picked !== null;
  const left = fraction({ parts: task.left.parts, shaded: 1 });
  const right = fraction({ parts: task.right.parts, shaded: 1 });
  const pick = (side: "left" | "right") => {
    if (done) return;
    if (side === task.bigger) { setPicked(side); setWrong(false); }
    else setWrong(true);
  };
  const cake = (side: "left" | "right", cx: number, parts: number) => (
    <g role="button" tabIndex={0} aria-label={`${side === "left" ? "左边" : "右边"}的蛋糕`}
      style={{ cursor: done ? "default" : "pointer" }}
      onClick={() => pick(side)}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(side); } }}>
      {Array.from({ length: parts }, (_, i) => <path key={i} d={slicePath(cx, 112, 70, parts, i)} fill={i === 0 ? C.gold : C.paper} stroke={picked === side && i === 0 ? C.goldDark : C.ink} strokeWidth={picked === side && i === 0 ? 3 : 1.5} />)}
      {done ? <text x={cx} y={206} textAnchor="middle" className="stage-label">{side === "left" ? left.text : right.text}</text> : null}
    </g>
  );
  const biggerText = task.bigger === "left" ? left.text : right.text;
  const smallerText = task.bigger === "left" ? right.text : left.text;
  return <figure className="stage"><svg viewBox="0 0 440 230" role="img" aria-label="两块蛋糕各涂了 1 块，哪一块大">
    <text x="220" y="26" textAnchor="middle" className="stage-hint">两块蛋糕都涂了 1 块，哪一块大？点一点大的那一块。</text>
    {cake("left", 110, task.left.parts)}
    {cake("right", 330, task.right.parts)}
    {wrong && !done ? <text x="220" y="228" textAnchor="middle" className="stage-hint">再看一看，哪一块占的地方更大？</text> : null}
    {done ? <text x="220" y="228" textAnchor="middle" className="stage-result">对啦！{biggerText} 比 {smallerText} 大。</text> : null}
  </svg>
  {done ? <div className="micro-game-actions"><button type="button" className="topic-practice-btn" onClick={onDone}>下一题</button></div> : null}
  </figure>;
}
