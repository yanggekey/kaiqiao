import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, Award, BrainCircuit, FlaskConical, RotateCcw } from "lucide-react";
import { classifyShape, countColors, readLabBadges, saveLabBadge, shapeExamples, shapeTests, type Color, type LabId, type Shape, type ShapeExample } from "@/lib/lesson/exploration-labs";
import { safeLocalStorage } from "@/lib/safe-storage";
import type { Grade } from "@/lib/math/types";
import "./exploration-labs.css";

const aiLabs = [
  { id: "shape", title: "图形小教练", ages: "一至三年级", caption: "教小机器人认识形状，再看看它会认错哪张。", badge: "图形小教练" },
  { id: "privacy", title: "秘密不能说", ages: "一至四年级", caption: "把计划卡分一分，个人资料要收好。", badge: "隐私小卫士" },
  { id: "check", title: "小纠察队", ages: "三至六年级", caption: "找出讲解里的错误，由你来判断。", badge: "最终裁判" },
  { id: "sample", title: "会偏心的统计员", ages: "三至五年级", caption: "补上漏掉的票，看看统计结果怎么变。", badge: "火眼金睛" },
  { id: "next", title: "下一个是什么", ages: "四至六年级", caption: "比一比，出现次数和排列规律谁更管用。", badge: "会看可能性" },
] as const;
const scienceLabs = [
  { id: "float", title: "谁会浮在水面", grades: [1, 2, 3], ages: "一至三年级", caption: "先猜，再观察软木、泡沫和玻璃珠。", badge: "浮沉观察员" },
  { id: "heat", title: "热沿哪条路走得快", grades: [4, 5, 6], ages: "四至六年级", caption: "给两根材料相同的加热条件，观察热传过去的快慢。", badge: "热传导观察员" },
  { id: "contour", title: "给小山画地图", grades: [5, 6], ages: "五至六年级拓展", caption: "调高水平面，观察同一高度的线怎样变。", badge: "地形观察员" },
] as const;

type Props = { active: LabId | null; onSelect: (id: LabId | null) => void; grade: Grade };

export function ExplorationLabs({ active, onSelect, grade, kind }: Props & { kind: "ai" | "science" }) {
  const [badges, setBadges] = useState(() => readLabBadges(safeLocalStorage()));
  const opener = useRef<HTMLButtonElement | null>(null);
  const back = useRef<HTMLButtonElement>(null);
  const catalog = kind === "ai" ? aiLabs : scienceLabs.filter(lab => lab.grades.some(n => n === grade));
  const game = catalog.find(lab => lab.id === active);
  const [attempt, setAttempt] = useState(0);
  const [complete, setComplete] = useState(false);

  useEffect(() => {
    setComplete(false);
    if (game) back.current?.focus();
    else { opener.current?.focus(); opener.current = null; }
  }, [game]);

  if (game) return <section className="explore-page" aria-label={game.title}>
    <button ref={back} className="explore-back" type="button" onClick={() => onSelect(null)}><ArrowLeft size={18} />返回实验目录</button>
    <header className="explore-head"><p>{kind === "ai" ? "AI 小实验" : "科学拓展"} · {game.ages}</p><h1>{game.title}</h1><span>{game.caption}</span></header>
    <div className="explore-work" key={`${game.id}-${attempt}`}>
      <LabActivity id={game.id} onComplete={() => {
        setComplete(true);
        const saved = saveLabBadge(safeLocalStorage(), game.id);
        setBadges(current => [...new Set([...current, ...saved])]);
      }} />
      {complete && <div className="explore-finish" role="status"><Award size={23} />获得「{game.badge}」徽章
        <button type="button" className="explore-plain" onClick={() => { setComplete(false); setAttempt(n => n + 1); back.current?.focus(); }}><RotateCcw size={17} />再试一次</button>
      </div>}
    </div>
  </section>;

  return <section className="explore-page explore-catalog" aria-label={kind === "ai" ? "AI 小实验目录" : "科学拓展目录"}>
    <header className="explore-head">
      <h2>{kind === "ai" ? "AI 小实验" : "科学拓展"}</h2>
      <span>{kind === "ai" ? "用道具卡和规则做模拟。进度只存在本机，建议家长陪同。" : "先猜，再验证。这里是拓展模拟，与教材册次分开。"} </span>
    </header>
    <ul>{catalog.map(lab => <li key={lab.id}><button type="button" onClick={event => {
      opener.current = event.currentTarget;
      onSelect(lab.id);
      window.scrollTo({ top: 0, behavior: "instant" });
    }}>
      <span className="explore-lab-icon" aria-hidden="true">{kind === "ai" ? <BrainCircuit size={23} /> : <FlaskConical size={23} />}</span>
      <span><strong>{lab.title}</strong><small>{lab.ages} · {lab.caption}</small></span>
      {badges.includes(lab.id) ? <Award size={19} aria-label="已完成" /> : <ArrowRight size={19} aria-hidden="true" />}
    </button></li>)}</ul>
  </section>;
}

type Done = { onComplete: () => void };
const Choice = ({ pressed, onClick, children }: { pressed?: boolean; onClick: () => void; children: ReactNode }) =>
  <button className="explore-choice" type="button" aria-pressed={pressed} onClick={onClick}>{children}</button>;

function DragCard({ children, onSelect, onDrop, pressed }: { children: ReactNode; onSelect: () => void; onDrop: (x: number, y: number) => void; pressed?: boolean }) {
  const start = useRef<{ x: number; y: number } | null>(null);
  const drop = useRef(false);
  const [offset, setOffset] = useState<{ x: number; y: number } | null>(null);
  const finish = (e: PointerEvent<HTMLButtonElement>) => {
    if (start.current && Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > 8) {
      drop.current = true;
      onDrop(e.clientX, e.clientY);
    }
    start.current = null; setOffset(null);
  };
  return <button type="button" className="explore-card" aria-pressed={pressed} style={offset ? { transform: `translate(${offset.x}px, ${offset.y}px)`, zIndex: 2 } : undefined}
    onPointerDown={e => { if (!e.isPrimary || e.button !== 0) return; drop.current = false; start.current = { x: e.clientX, y: e.clientY }; e.currentTarget.setPointerCapture(e.pointerId); }}
    onPointerMove={e => { if (!start.current) return; const x = e.clientX - start.current.x, y = e.clientY - start.current.y; if (Math.hypot(x, y) > 8) setOffset({ x, y }); }}
    onPointerUp={finish}
    onPointerCancel={() => { start.current = null; setOffset(null); }}
    onClick={e => { if (!drop.current || e.detail === 0) onSelect(); drop.current = false; }}>{children}</button>;
}

function inside(target: HTMLElement | null, x: number, y: number) {
  const r = target?.getBoundingClientRect();
  return !!r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
}

function ShapeMark({ shape, color, rotated = false }: { shape: Shape; color: Color; rotated?: boolean }) {
  const fill = color === "红" ? "#bc523b" : "#32658e";
  return <svg viewBox="0 0 52 52" width="42" height="42" aria-hidden="true">
    {shape === "三角形" ? <path d="M26 6 47 44H5Z" fill={fill} transform={rotated ? "rotate(180 26 26)" : undefined} /> :
      shape === "圆形" ? <circle cx="26" cy="26" r="19" fill={fill} /> : <rect x="8" y="8" width="36" height="36" rx="2" fill={fill} />}
  </svg>;
}

function ShapeLab({ onComplete }: Done) {
  const [examples, setExamples] = useState<ShapeExample[]>([]);
  const [guess, setGuess] = useState<boolean | null>(null);
  const [examined, setExamined] = useState(false);
  const [results, setResults] = useState<ReturnType<typeof classifyShape>[] | null>(null);
  const [won, setWon] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const starter = shapeExamples.slice(0, 3);
  const available = examined ? shapeExamples : starter;
  const add = (example: ShapeExample) => setExamples(previous => previous.some(e => e.id === example.id) ? previous : [...previous, example]);
  const test = () => {
    const next = shapeTests.map(card => classifyShape(examples, card));
    setResults(next); setExamined(true);
    if (next.every((label, i) => label === shapeTests[i].shape)) { setWon(true); onComplete(); }
  };
  const score = results?.filter((label, i) => label === shapeTests[i].shape).length ?? 0;
  return <>
    {!won && <>
      <h2>{examined ? "补上例子，把标错的也改过来" : "先放入这三张训练卡"}</h2>
      <p>把卡片拖进盒子，或者点卡片加入。</p>
      <div className="explore-cards">
        {available.filter(card => !examples.some(e => e.id === card.id)).map(card =>
          <DragCard key={card.id} onSelect={() => add(card)} onDrop={(x, y) => {
            if (inside(box.current, x, y)) add(card);
          }}><ShapeMark {...card} rotated={card.id === "triangle-b"} />{card.color}色{card.shape} <small>标签：{card.label}</small></DragCard>
        )}
      </div>
      <div ref={box} className="explore-box"><strong>训练盒 · {examples.length} 张</strong>
        {examples.length > 0 && <ul>{examples.map(card => <li key={card.id}>{card.color}色{card.shape} · 标签「{card.label}」
          {examined && card.label !== card.shape && <Choice onClick={() => setExamples(items => items.map(x => x.id === card.id ? { ...x, label: x.shape } : x))}>改标为{card.shape}</Choice>}
        </li>)}</ul>}
      </div>
      {!examined && examples.length === starter.length && <div className="explore-section">
        <h3>猜猜看，蓝色三角形会被认对吗？</h3>
        <div className="explore-options"><Choice pressed={guess === true} onClick={() => setGuess(true)}>会认对</Choice><Choice pressed={guess === false} onClick={() => setGuess(false)}>可能认错</Choice></div>
      </div>}
      {(examined || guess !== null) && <button type="button" className="explore-primary" onClick={test}>{examined ? "再比一比" : "看看它怎么认"}</button>}
    </>}
    {results && <div className="explore-section" aria-live="polite">
      <div className="explore-score"><strong>认对 {score} / 3 张</strong><progress max={3} value={score} /></div>
      <ul className="explore-answers">{shapeTests.map((card, i) => <li key={card.id}><ShapeMark {...card} /><span>{card.color}色{card.shape}<small>它猜：{results[i] ?? "还不会猜"}{results[i] === card.shape ? " · 对了" : " · 猜错了"}</small></span></li>)}</ul>
      <p>{won ? "给它的例子不一样，它的判断也会变。例子要多样，标签要标对。" : "试试加上不同颜色的三角形，再检查红色圆形的标签。"}</p>
    </div>}
  </>;
}

const privacyCards = [
  ["我喜欢红色", true], ["我的家庭住址", false], ["我想画火箭", true],
  ["我的真实姓名", false], ["周末去公园", true], ["我的电话号码", false],
] as const;

function PrivacyLab({ onComplete }: Done) {
  const [index, setIndex] = useState(0);
  const [feedback, setFeedback] = useState("");
  const give = useRef<HTMLDivElement>(null);
  const keep = useRef<HTMLDivElement>(null);
  const current = privacyCards[index];
  const sort = (share: boolean) => {
    if (!current) return;
    if (share !== current[1]) {
      setFeedback(current[1] ? "这张只是活动或喜好，可以给它。" : "这张是个人资料。请收好，再试一次。");
      return;
    }
    setFeedback(share ? "分对了，这是计划用得上的信息。" : "分对了，个人资料自己收好。");
    setIndex(index + 1);
    if (index + 1 === privacyCards.length) onComplete();
  };
  return <>
    <h2>给小机器人选制作周末计划的卡片</h2>
    {current ? <>
      <p>都是道具卡。拖到一边，或直接点下面的分类按钮。</p>
      <p className="explore-count">已分好 {index} / {privacyCards.length} 张</p>
      <DragCard key={index} onSelect={() => setFeedback("点「给它」或「自己收好」完成分类。")} onDrop={(x, y) => {
        if (inside(give.current, x, y)) sort(true);
        else if (inside(keep.current, x, y)) sort(false);
      }}>{current[0]}</DragCard>
      <div className="explore-bins"><div ref={give}><Choice onClick={() => sort(true)}>给它</Choice></div><div ref={keep}><Choice onClick={() => sort(false)}>自己收好</Choice></div></div>
    </> : <p>姓名、住址、电话要自己收好。做计划，只提供任务需要的信息。</p>}
    <p className="explore-feedback" role="status">{current ? feedback : ""}</p>
  </>;
}

const polls = ["足球", "跳绳", "乒乓球"] as const;
const counts = [[5, 1, 0], [5, 8, 0], [6, 8, 7]];

function PollChart({ votes, label }: { votes: number[]; label: string }) {
  return <figure className="explore-chart"><figcaption>{label} · 共 {votes.reduce((a, b) => a + b, 0)} 票</figcaption>
    {polls.map((name, i) => <div key={name}><span>{name}</span><progress max={8} value={votes[i]} aria-label={name} /><b>{votes[i]} 票</b></div>)}
  </figure>;
}

function SampleLab({ onComplete }: Done) {
  const [guess, setGuess] = useState<string | null>(null);
  const [batch, setBatch] = useState(0);
  const [review, setReview] = useState(false);
  const votes = counts[batch];
  const top = polls[votes.indexOf(Math.max(...votes))];
  return <>
    <h2>调查全班最喜欢的运动</h2><p>这是一个虚构班级，每人只投一票。先看看机器人拿到的第一份票。</p>
    <div className="explore-charts"><PollChart votes={counts[0]} label="最初拿到的票" />
      {batch > 0 && <PollChart votes={votes} label={batch === 2 ? "全班的票" : "补上第一批之后"} />}
    </div>
    <div className="explore-section">
      {!guess ? <><h3>你猜最后得票最多的是哪项？</h3><div className="explore-options">{polls.map(name => <Choice key={name} onClick={() => setGuess(name)}>{name}</Choice>)}</div></> :
        <p aria-live="polite">你刚才猜「{guess}」。机器人现在说「{top}得票最多」。{batch === 0 ? "它只看过第一组。" : ""}</p>}
      {guess && batch < 2 && <button className="explore-primary" type="button" onClick={() => setBatch(batch + 1)}>{batch === 0 ? "补上跳绳组的票" : "补上最后一组票"}</button>}
      {batch === 2 && !review && <div className="explore-section"><h3>为什么前后结论不同？</h3>
        <div className="explore-options"><Choice onClick={() => { setReview(true); onComplete(); }}>第一次只看了一组</Choice><Choice onClick={() => setGuess("再想想")}>同学换了喜好</Choice></div>
        {guess === "再想想" && <p role="status">同学没有改票。对比一下两张图的总票数。</p>}
      </div>}
      {review && <p>先问数据代表谁。用一组人的票，不能替全班下结论。</p>}
    </div>
  </>;
}

const pattern: Color[] = ["红","红","蓝","红","红","蓝","红","红"];
function NextLab({ onComplete }: Done) {
  const [examples, setExamples] = useState<Color[]>(pattern);
  const [guess, setGuess] = useState<Color | null>(null);
  const [show, setShow] = useState(false);
  const [hint, setHint] = useState("");
  const [done, setDone] = useState(false);
  const { red, blue } = countColors(examples);
  const round = Math.round(100 * red / examples.length);
  return <>
    <h2>找一找每一组的排列规律</h2>
    <div className="explore-pattern" aria-label="红红蓝，红红蓝，红红，未知">
      {pattern.map((color, i) => <span className={color === "红" ? "red" : "blue"} key={i}>{color}</span>)}<span>{done ? "蓝" : "？"}</span>
    </div>
    {!done && <>
      <div className="explore-options"><Choice pressed={guess === "红"} onClick={() => setGuess("红")}>我猜红</Choice><Choice pressed={guess === "蓝"} onClick={() => setGuess("蓝")}>我猜蓝</Choice></div>
      {guess && <button className="explore-primary" type="button" onClick={() => setShow(true)}>看看按次数会怎么猜</button>}
      {show && <div className="explore-section">
        <p>它只数例子里的颜色。红 {red} 个（{round}%），蓝 {blue} 个（{100 - round}%）。{red === blue ? "两种一样多。" : `按次数会猜「${red > blue ? "红" : "蓝"}」。`}</p>
        <progress max={100} value={round} aria-label="例子中红色所占百分数" />
        <div className="explore-options"><Choice onClick={() => setExamples(a => a.length < 18 ? [...a, "红"] : a)}>加一个红色例子</Choice><Choice onClick={() => setExamples(a => a.length < 18 ? [...a, "蓝"] : a)}>加一个蓝色例子</Choice><Choice onClick={() => setExamples(pattern)}>恢复例子</Choice></div>
        <h3>按「红红蓝」一组一组看，空格应该接什么？</h3>
        <div className="explore-options"><Choice onClick={() => setHint("圈出「红红蓝」的每一组。最后一组还差哪个？")}>红</Choice><Choice onClick={() => { setDone(true); onComplete(); }}>蓝</Choice></div>
        <p role="status">{hint}</p>
      </div>}
    </>}
    {done && <p>按出现次数猜是一种办法。排成一组一组时，先观察顺序，再判断下一项。</p>}
  </>;
}

const inspections = [
  {
    title: "这块纸是它的一半吗？",
    parts: [35, 65],
    claims: ["把一张纸分成左右两块。", "两块不一样大，左边也一定是一半。", "这道题在问涂色部分占整张纸多少。"],
    error: 1,
    reason: "一半指把同一个整体平均分成 2 份后取其中 1 份。",
  },
  {
    title: "两张纸的一半一样大吗？",
    parts: [50, 50],
    claims: ["两张大小不同的纸都平均分成两份。", "每张各取一份，都占自己那张纸的一半。", "因为都叫一半，取下的两块肯定同样大。"],
    error: 2,
    reason: "两块各占原来那张的一半。整张纸大小不同，拿下来的一半也可能不同。",
  },
];
function InspectionLab({ onComplete }: Done) {
  const [round, setRound] = useState(0);
  const [verified, setVerified] = useState(false);
  const [note, setNote] = useState("");
  const [done, setDone] = useState(false);
  const question = inspections[round];
  return <>
    {question ? <>
      <h2>{question.title}</h2>
      <div className="paper-pair" aria-hidden="true">
        <div style={{ gridTemplateColumns: `${question.parts[0]}fr ${question.parts[1]}fr` }}><i /><i /></div>
        {round === 1 && <div className="short-paper"><i /><i /></div>}
      </div>
      <p>机器人做了下面的判断。点出错的那一步。</p>
      <ol className="explore-claims">{question.claims.map((claim, i) => <li key={claim}><Choice pressed={verified && i === question.error} onClick={() => {
        if (verified) return;
        const right = i === question.error; setVerified(right); setNote(right ? question.reason : "再看看。哪句话把「平均分」或「整张纸的大小」忽略了？");
      }}>{i + 1}. {claim}</Choice></li>)}</ol>
      <p role="status">{note}</p>
      {verified && <button className="explore-primary" type="button" onClick={() => { setRound(round + 1); setVerified(false); setNote(""); }}>继续</button>}
    </> : <>
      <h2>最后由谁检查结论？</h2>
      {!done && <div className="explore-options"><Choice onClick={() => setNote("它刚刚就猜错了。试试用图形和题目条件再检查。")}>直接采用机器人答案</Choice>
        <Choice onClick={() => { setDone(true); setNote("我先看条件，再用图和计算检查结论。"); onComplete(); }}>我来判断</Choice></div>}
      <p role="status">{note}</p>
    </>}
  </>;
}

const objects = [
  { name: "软木塞", floats: true, color: "#a8734a" },
  { name: "玻璃珠", floats: false, color: "#396f92" },
  { name: "泡沫块", floats: true, color: "#dcdab5" },
] as const;
function FloatLab({ onComplete }: Done) {
  const [index, setIndex] = useState(0);
  const [guess, setGuess] = useState<boolean | null>(null);
  const [show, setShow] = useState(false);
  const [log, setLog] = useState<boolean[]>([]);
  const current = objects[index];
  return current ? <>
    <h2>把{current.name}放到水面上</h2>
    <p>猜一猜，它会浮着还是沉底？</p>
    <div className="explore-options"><Choice pressed={guess === true} onClick={() => !show && setGuess(true)}>浮起来</Choice><Choice pressed={guess === false} onClick={() => !show && setGuess(false)}>沉下去</Choice></div>
    {!show && <button className="explore-primary" type="button" disabled={guess === null} onClick={() => setShow(true)}>放进水里看看</button>}
    <div className="water-view" aria-hidden="true"><i style={{ background: current.color, borderRadius: index === 1 ? "50%" : "5px", top: show ? (current.floats ? "31%" : "81%") : "10%" }} /></div>
    {show && <><p role="status">{current.name}{current.floats ? "浮在水面" : "沉到水底"}。{guess === current.floats ? "和你猜的一样。" : "和你猜的不一样，观察让我们发现了它的表现。"}</p>
      <button className="explore-primary" type="button" onClick={() => {
        setLog([...log, current.floats]); setIndex(index + 1); setGuess(null); setShow(false); if (index + 1 === objects.length) onComplete();
      }}>{index + 1 === objects.length ? "看观察记录" : "换一个物体"}</button></>}
  </> : <>
    <h2>观察记录</h2>
    <ul className="explore-simple-list">{objects.map((obj, i) => <li key={obj.name}>{obj.name} · {log[i] ? "浮" : "沉"}</li>)}</ul>
    <p>只看大小、颜色，很难判断浮沉。实物的材料和结构都会影响结果。</p>
  </>;
}

function HeatLab({ onComplete }: Done) {
  const [guess, setGuess] = useState("");
  const [clock, setClock] = useState(0);
  const [verified, setVerified] = useState(false);
  return <>
    <h2>比较一样粗、一样长的金属棒和木棒</h2>
    <p>让两根棒的左端同时靠近同一个热源。在这个示意模型里，哪根棒的右端会先感到温度变化？</p>
    <div className="explore-options">{["金属棒", "木棒", "一样快"].map(x => <Choice pressed={guess === x} key={x} onClick={() => !clock && setGuess(x)}>{x}</Choice>)}</div>
    {guess && <><label className="explore-slider">加热时间（示意）<input type="range" min="0" max="10" step="1" value={clock} onChange={e => setClock(Number(e.target.value))} /></label>
      <div className="explore-chart">{[["金属棒", 2], ["木棒", 1]].map(([label, coefficient]) => <div key={label}><span>{label}</span>
        <progress className="heat-bar" value={Math.min(10, clock * Number(coefficient))} max={10} aria-label={`${label}受热区域`} /><b>{clock >= (coefficient === 2 ? 5 : 10) ? "右端有变化" : "右端未变"}</b>
      </div>)}</div>
      <p>颜色只表示温度变化范围，用来比较趋势。</p>
    </>}
    {clock >= 5 && !verified && <button className="explore-primary" type="button" onClick={() => { setVerified(true); onComplete(); }}>记录观察</button>}
    {verified && <p role="status">在其他条件相同时，金属棒比木棒更容易传热。比较材料时，要保持长度、粗细和加热条件相同。</p>}
  </>;
}

function ContourLab({ onComplete }: Done) {
  const [guess, setGuess] = useState("");
  const [level, setLevel] = useState(1);
  const [touched, setTouched] = useState(false);
  const [done, setDone] = useState(false);
  const height = 142 - level * 25;
  const half = 58 * (height - 42) / 100;
  return <>
    <h2>从侧面看一座小山，再从上面看</h2>
    <p>这是一个规则的圆锥形小山。猜一猜，水平面升高时，切出来的圆会怎样变？</p>
    <div className="explore-options">{["变大", "变小", "不变"].map(x => <Choice key={x} pressed={guess === x} onClick={() => setGuess(x)}>{x}</Choice>)}</div>
    {guess && <>
      <label className="explore-slider">调节水平面高度<input type="range" min="1" max="3" value={level} onChange={e => { setLevel(Number(e.target.value)); setTouched(true); }} /></label>
      <div className="contour-views">
        <figure><svg viewBox="0 0 160 160" role="img" aria-label={`侧面图，第 ${level} 层水平切线`}>
          <path d="M22 142 80 42 138 142Z" fill="#e0e9d7" stroke="#375a46" strokeWidth="2" />
          <path d={`M${80 - half} ${height} H${80 + half}`} stroke="#b76634" strokeWidth="4" />
        </svg><figcaption>侧面 · 第 {level} 层</figcaption></figure>
        <figure><svg viewBox="0 0 160 160" role="img" aria-label={`俯视图，第 ${level} 层的等高线`}>
          {[1, 2, 3].map(i => <circle key={i} cx="80" cy="80" r={58 * (100 - 25 * i) / 100} fill="none" stroke="#6b8a72" />)}
          <circle cx="80" cy="80" r={half} fill="none" stroke="#b76634" strokeWidth="4" />
        </svg><figcaption>俯视 · 同一圈高度相同</figcaption></figure>
      </div>
    </>}
    {touched && !done && <button className="explore-primary" type="button" onClick={() => { setDone(true); onComplete(); }}>记录观察</button>}
    {done && <p role="status">这座小山越往上越窄，圆就越小。把同一高度的点连起来，从上面看就是一条等高线。</p>}
  </>;
}

function LabActivity({ id, onComplete }: Done & { id: LabId }) {
  const components = { shape: ShapeLab, privacy: PrivacyLab, check: InspectionLab, sample: SampleLab, next: NextLab, float: FloatLab, heat: HeatLab, contour: ContourLab };
  const Content = components[id];
  return <Content onComplete={onComplete} />;
}
