// 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）

import { useState } from "react";
import { LockKeyhole } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmAction } from "@/components/ui/confirm-action";
import { todayStamp } from "@/lib/math/progress";
import {
  checkPin, makeAdultQuestion, weeklyRedeemed,
  PARENT_NOTE_MAX, WISH_MAX, WISH_PRICES, WISH_TEXT_MAX,
} from "@/lib/math/wishes";
import { useMath } from "@/store/math";

const WEEKDAY_LABELS = ["日", "一", "二", "三", "四", "五", "六"];

/**
 * 孩子看的愿望卡：可兑换灯、愿望列表、申请按钮、等确认的券、爸爸妈妈留的话。
 * 申请不成功时把原因直接告诉孩子，不藏着。
 */
export function WishCard() {
  const wishes = useMath((s) => s.wishes);
  const requestWish = useMath((s) => s.requestWish);
  const [notice, setNotice] = useState<string | null>(null);
  const redeemed = weeklyRedeemed(wishes, todayStamp());
  const limitReached = redeemed >= wishes.weeklyLimit;
  const apply = (wishId: string) => {
    const error = requestWish(wishId);
    setNotice(error ?? "已经告诉爸爸妈妈啦，等他们确认。");
  };
  return <section className="surface-card wish-card" aria-labelledby="wish-title">
    <h2 id="wish-title">愿望</h2>
    <p className="wish-balance">可兑换灯：<strong>{wishes.balance} 盏</strong><span>点亮一次小灯笼，就多 1 盏。</span></p>
    {wishes.parentNote ? <p className="wish-note">爸爸妈妈说：{wishes.parentNote}</p> : null}
    {wishes.paused ? <p className="wish-paused">爸爸妈妈按了暂停，这段时间先不换愿望。</p> : null}
    {wishes.pending.length ? <ul className="wish-list" aria-label="等爸爸妈妈确认的愿望">{wishes.pending.map((p) => <li key={p.id} className="wish-row is-pending">
      <span><strong>{p.text}</strong><small>{p.price} 盏灯 · 已经告诉爸爸妈妈啦，等他们确认</small></span>
    </li>)}</ul> : null}
    {wishes.wishes.length ? <ul className="wish-list">{wishes.wishes.map((w) => {
      const short = wishes.balance < w.price;
      return <li key={w.id} className="wish-row">
        <span><strong>{w.text}</strong><small>{w.price} 盏灯{short ? ` · 还差 ${w.price - wishes.balance} 盏` : ""}</small></span>
        <Button size="sm" disabled={wishes.paused || limitReached} onClick={() => apply(w.id)}>换这个</Button>
      </li>;
    })}</ul> : <p className="muted-copy">爸爸妈妈还没写愿望。点亮小灯笼攒够灯，就可以换愿望啦。</p>}
    {limitReached && wishes.wishes.length ? <p className="muted-copy">这周已经换过 {redeemed} 次啦，下周再来。</p> : null}
    {notice ? <p className="wish-notice" role="status">{notice}</p> : null}
    <p className="muted-copy">愿望只存在这台设备上，不会发出去。能不能换，爸爸妈妈说了算。</p>
  </section>;
}

/** 家长区入口：挂在小灯笼卡片下面。进门要先算一道大人题，或输 4 位口令。 */
export function ParentZone() {
  const [stage, setStage] = useState<"closed" | "gate" | "open">("closed");
  if (stage === "closed") {
    return <div className="parent-entry">
      <Button variant="outline" size="sm" onClick={() => setStage("gate")}><LockKeyhole size={15} />家长区</Button>
      <span className="muted-copy">爸爸妈妈点这里：写愿望、确认兑换、定休息日。</span>
    </div>;
  }
  if (stage === "gate") return <ParentGate onPass={() => setStage("open")} onClose={() => setStage("closed")} />;
  return <ParentPanel onClose={() => setStage("closed")} />;
}

function ParentGate({ onPass, onClose }: { onPass: () => void; onClose: () => void }) {
  const hasPin = useMath((s) => s.wishes.pin !== "");
  const wishes = useMath((s) => s.wishes);
  const [method, setMethod] = useState<"question" | "pin">("question");
  const [question, setQuestion] = useState(() => makeAdultQuestion());
  const [answer, setAnswer] = useState("");
  const [pinInput, setPinInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submitQuestion = () => {
    if (answer.trim() !== "" && Number(answer) === question.answer) { onPass(); return; }
    setError("不对，再算一道。");
    setQuestion(makeAdultQuestion());
    setAnswer("");
  };
  const submitPin = () => {
    if (checkPin(wishes, pinInput)) { onPass(); return; }
    setError("口令不对，再想想。");
    setPinInput("");
  };
  return <section className="surface-card parent-gate" aria-labelledby="parent-gate-title">
    <h2 id="parent-gate-title">家长区</h2>
    <p className="muted-copy">先确认是爸爸妈妈：算一道题，或者输 4 位口令。</p>
    <div className="theme-tabs" aria-label="进门方式">
      <button type="button" aria-pressed={method === "question"} onClick={() => { setMethod("question"); setError(null); }}>算一道题</button>
      {hasPin ? <button type="button" aria-pressed={method === "pin"} onClick={() => { setMethod("pin"); setError(null); }}>输 4 位口令</button> : null}
    </div>
    {method === "question" ? <>
      <p className="parent-question" aria-label={`大人题：${question.text}`}>{question.text}</p>
      <div className="parent-gate-row">
        <input aria-label="答案" inputMode="numeric" autoComplete="off" value={answer} placeholder="写答案"
          onChange={(e) => setAnswer(e.target.value.replace(/[^\d-]/g, ""))}
          onKeyDown={(e) => { if (e.key === "Enter") submitQuestion(); }} />
        <Button onClick={submitQuestion}>进去</Button>
      </div>
      {!hasPin ? <p className="muted-copy">第一次进来先算一道题，进去后可以设置 4 位口令。</p> : null}
    </> : <>
      <div className="parent-gate-row">
        <input aria-label="4 位口令" inputMode="numeric" autoComplete="off" maxLength={4} value={pinInput} placeholder="4 位口令"
          onChange={(e) => setPinInput(e.target.value.replace(/\D/g, "").slice(0, 4))}
          onKeyDown={(e) => { if (e.key === "Enter") submitPin(); }} />
        <Button onClick={submitPin}>进去</Button>
      </div>
      <p className="muted-copy">忘了口令就点「算一道题」进去，再重新设置。</p>
    </>}
    {error ? <p className="wish-notice" role="status">{error}</p> : null}
    <p className="muted-copy">这是防小朋友随手点进来的小门，不是保险箱，别在这里放重要的东西。</p>
    <Button variant="ghost" size="sm" onClick={onClose}>先不进了</Button>
  </section>;
}

function ParentPanel({ onClose }: { onClose: () => void }) {
  const wishes = useMath((s) => s.wishes);
  const lantern = useMath((s) => s.lantern);
  const addWish = useMath((s) => s.addWish);
  const setWishPrice = useMath((s) => s.setWishPrice);
  const confirmWish = useMath((s) => s.confirmWish);
  const declineWish = useMath((s) => s.declineWish);
  const setWeeklyLimit = useMath((s) => s.setWeeklyLimit);
  const setPausedWishes = useMath((s) => s.setPausedWishes);
  const clearWishes = useMath((s) => s.clearWishes);
  const setWishPin = useMath((s) => s.setWishPin);
  const setRestDays = useMath((s) => s.setRestDays);
  const [text, setText] = useState("");
  const [price, setPrice] = useState<number>(3);
  const [formError, setFormError] = useState<string | null>(null);
  const [pinInput, setPinInput] = useState("");
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [panelNotice, setPanelNotice] = useState<string | null>(null);
  const redeemed = weeklyRedeemed(wishes, todayStamp());
  const toggleRest = (day: number) => {
    const next = lantern.restDays.includes(day)
      ? lantern.restDays.filter((d) => d !== day)
      : [...lantern.restDays, day];
    setRestDays(next);
  };
  const submitWish = () => {
    const trimmed = text.trim();
    if (trimmed.length < 1 || trimmed.length > WISH_TEXT_MAX) { setFormError(`愿望最多 ${WISH_TEXT_MAX} 个字。`); return; }
    if (wishes.wishes.length >= WISH_MAX) { setFormError(`愿望最多 ${WISH_MAX} 张，先兑现或清空再写新的。`); return; }
    addWish(trimmed, price);
    setText("");
    setFormError(null);
  };
  const savePin = () => {
    if (!/^\d{4}$/.test(pinInput)) { setPinNotice("口令是 4 位数字。"); return; }
    setWishPin(pinInput);
    setPinInput("");
    setPinNotice("口令已保存。");
  };
  return <section className="surface-card parent-panel" aria-labelledby="parent-panel-title">
    <div className="parent-panel-head">
      <h2 id="parent-panel-title">家长区</h2>
      <Button variant="ghost" size="sm" onClick={onClose}>收起来</Button>
    </div>

    <h3>等确认的愿望</h3>
    {wishes.pending.length ? <ul className="wish-list">{wishes.pending.map((p) => <PendingRow key={p.id} pending={p}
      onConfirm={() => { const error = confirmWish(p.id); setPanelNotice(error ?? "已确认兑现。"); }}
      onDecline={(note) => { declineWish(p.id, note); setPanelNotice("已退回，灯还给孩子了。"); }} />)}</ul>
      : <p className="muted-copy">现在没有等确认的愿望。</p>}
    {panelNotice ? <p className="wish-notice" role="status">{panelNotice}</p> : null}

    <h3>写愿望（最多 {WISH_MAX} 张）</h3>
    <div className="parent-wish-form">
      <input aria-label="愿望" maxLength={WISH_TEXT_MAX} value={text} placeholder={`写一句愿望，最多 ${WISH_TEXT_MAX} 个字`}
        onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") submitWish(); }} />
      <div className="parent-price" role="group" aria-label="定价：几盏灯">
        {WISH_PRICES.map((p) => <button key={p} type="button" aria-pressed={price === p} onClick={() => setPrice(p)}>{p} 盏</button>)}
      </div>
      <Button onClick={submitWish} disabled={wishes.wishes.length >= WISH_MAX}>加上这张</Button>
    </div>
    {formError ? <p className="wish-notice" role="status">{formError}</p> : null}
    {wishes.wishes.length ? <ul className="wish-list">{wishes.wishes.map((w) => <li key={w.id} className="wish-row">
      <span><strong>{w.text}</strong><small>孩子攒够灯就能申请</small></span>
      <label className="parent-reprice">改价
        <select aria-label={`把「${w.text}」改成几盏灯`} value={w.price} onChange={(e) => setWishPrice(w.id, Number(e.target.value))}>
          {WISH_PRICES.map((p) => <option key={p} value={p}>{p} 盏</option>)}
        </select>
      </label>
    </li>)}</ul> : <p className="muted-copy">还没写愿望。写好后，孩子点亮小灯笼攒够灯就能申请。</p>}
    <p className="muted-copy">改价只对新申请生效，已经在等确认的券按申请时的价格算。</p>

    <h3>每周兑换</h3>
    <div className="parent-stepper">
      <span>每周最多兑换</span>
      <button type="button" aria-label="每周次数减 1" disabled={wishes.weeklyLimit <= 0} onClick={() => setWeeklyLimit(wishes.weeklyLimit - 1)}>−</button>
      <strong>{wishes.weeklyLimit} 次</strong>
      <button type="button" aria-label="每周次数加 1" disabled={wishes.weeklyLimit >= 7} onClick={() => setWeeklyLimit(wishes.weeklyLimit + 1)}>＋</button>
      <span className="muted-copy">本周已兑现 {redeemed} 次（周一到周日算一周）</span>
    </div>

    <h3>暂停与清空</h3>
    <div className="parent-controls">
      <button type="button" className="parent-pause" aria-pressed={wishes.paused} onClick={() => setPausedWishes(!wishes.paused)}>
        {wishes.paused ? "已暂停：孩子现在不能申请（点一下恢复）" : "暂停全部（点一下，孩子就不能申请了）"}
      </button>
      <ConfirmAction title="清空全部愿望？" description="会清掉全部愿望和等确认的券，等确认的券冻结的灯会退回给孩子。这个操作不能撤销。"
        confirmLabel="清空" onConfirm={() => { clearWishes(); setPanelNotice("已经清空了。"); }}>
        <Button variant="outline">清空全部愿望</Button>
      </ConfirmAction>
    </div>

    <h3>每周休息日（最多 2 天）</h3>
    <div className="lantern-rest-days" role="group" aria-label="选择每周固定休息日">
      {WEEKDAY_LABELS.map((label, day) => {
        const on = lantern.restDays.includes(day);
        const disabled = !on && lantern.restDays.length >= 2;
        return <button key={day} type="button" aria-pressed={on} disabled={disabled} onClick={() => toggleRest(day)}>周{label}</button>;
      })}
    </div>
    <p className="muted-copy">休息日不算断签，也不消耗护灯罩。</p>

    <h3>4 位口令</h3>
    <p className="muted-copy">{wishes.pin ? "已经设置了口令，孩子进不来。下面可以换一个。" : "还没设置口令。设置后，下次可以用口令进来。忘了口令就用「算一道题」进来，再重新设置。"}</p>
    <div className="parent-gate-row">
      <input aria-label="新的 4 位口令" inputMode="numeric" autoComplete="off" maxLength={4} value={pinInput} placeholder="4 位数字"
        onChange={(e) => setPinInput(e.target.value.replace(/\D/g, "").slice(0, 4))} />
      <Button onClick={savePin}>保存口令</Button>
      {wishes.pin ? <Button variant="ghost" onClick={() => { setWishPin(""); setPinNotice("口令已清除。"); }}>清除口令</Button> : null}
    </div>
    {pinNotice ? <p className="wish-notice" role="status">{pinNotice}</p> : null}

    <p className="muted-copy">愿望只存在这台设备上，不上传、不分享、不收集孩子姓名。平台不承诺兑现，能不能换由家长决定。这里不做商城、不发实物、不收地址。</p>
  </section>;
}

function PendingRow({ pending, onConfirm, onDecline }: {
  pending: { id: string; text: string; price: number; requestedAt: number };
  onConfirm: () => void;
  onDecline: (note: string) => void;
}) {
  const [note, setNote] = useState("");
  const [declining, setDeclining] = useState(false);
  return <li className="wish-row wish-pending-row">
    <span><strong>{pending.text}</strong><small>{pending.price} 盏灯 · {new Date(pending.requestedAt).toLocaleDateString("zh-CN")}申请</small></span>
    <span className="wish-actions">
      <Button size="sm" onClick={onConfirm}>已兑现</Button>
      <Button size="sm" variant="outline" onClick={() => setDeclining((v) => !v)}>这次先不</Button>
    </span>
    {declining ? <span className="wish-decline">
      <input aria-label="留给孩子的一句话" maxLength={PARENT_NOTE_MAX} value={note} placeholder="留一句话给孩子（可以不写）"
        onChange={(e) => setNote(e.target.value)} />
      <Button size="sm" variant="outline" onClick={() => { onDecline(note); setDeclining(false); setNote(""); }}>退回</Button>
    </span> : null}
  </li>;
}
