import { lanternView } from "@/lib/math/lantern";
import { todayStamp } from "@/lib/math/progress";
import { useMath } from "@/store/math";
import { Mascot } from "./mascot";
import { useNow } from "./pages";

const WEEKDAY_LABELS = ["日", "一", "二", "三", "四", "五", "六"];

/** 首页小灯笼卡片：本周点亮、累计点亮、灯笼串、护灯罩、休息日、灯笼盒。 */
export function LanternCard() {
  const lantern = useMath((s) => s.lantern);
  const setRestDays = useMath((s) => s.setRestDays);
  const now = useNow();
  const view = lanternView(lantern, todayStamp(now), now);
  const toggleRest = (day: number) => {
    const next = lantern.restDays.includes(day)
      ? lantern.restDays.filter((d) => d !== day)
      : [...lantern.restDays, day];
    setRestDays(next);
  };
  return <section className="surface-card lantern-card" aria-labelledby="lantern-title">
    <div className="lantern-head">
      <Mascot mood={view.litToday && !view.litAfter21 ? "happy" : "idle"} />
      <div>
        <h2 id="lantern-title">小灯笼打卡</h2>
        <p className="lantern-lead">
          {view.restToday && !view.litToday ? "今天是家长定的休息日，好好玩吧。" : null}
          {view.litToday
            ? view.litAfter21 ? "今天辛苦了，早点休息。" : "今天的小灯笼亮啦！你是认真想过才答的。"
            : view.restToday ? "休息日也可以练一练，练了也算数。" : null}
          {!view.litToday && !view.restToday
            ? view.hour >= 21
              ? "已经 21 点了，今天辛苦了，早点休息。"
              : `再做 ${view.remainingToday} 道，小灯笼就亮了。不着急，慢慢来。`
            : null}
        </p>
      </div>
    </div>
    <ol className="lantern-dots" aria-label={`本周已点亮 ${view.weekLit}/7 盏`}>
      {view.weekDays.map((d) => <li key={d.stamp} className={d.lit ? "is-lit" : d.isToday ? "is-today" : d.isRest ? "is-rest" : ""} title={`${d.label} · ${d.lit ? "已点亮" : d.isRest ? "休息日" : "还没点亮"}`}>
        <span>{d.lit ? "●" : d.isRest ? "休" : "○"}</span><small>周{d.label}</small>
      </li>)}
    </ol>
    <p className="lantern-nums"><strong>本周已点亮 {view.weekLit}/7 盏</strong><span>累计点亮 {view.total} 盏</span><span>灯笼串 {view.streak} 天</span></p>
    {!view.litToday ? <p className="muted-copy">每天做完 10 道题，或者把错题本里 3 道原题改对，就能点亮一盏小灯笼。按努力算，不按正确率算。</p> : null}
    {view.shieldUsedYesterday ? <p className="lantern-note">昨天没来也没关系，护灯罩帮你守住了灯笼串。</p> : null}
    <p className="lantern-note">护灯罩 ×{view.shield} · 每周一发 1 张，最多存 1 张，缺一天自动用掉。</p>
    {view.boxLatest ? <p className="lantern-note">灯笼盒：这串 {view.boxLatest} 盏灯笼收进灯笼盒啦。今天点亮一盏，重新串起来。</p> : null}
    <div className="lantern-rest">
      <span>家长设置 · 每周休息日（最多 2 天）</span>
      <div className="lantern-rest-days" role="group" aria-label="选择每周固定休息日">
        {WEEKDAY_LABELS.map((label, day) => {
          const on = lantern.restDays.includes(day);
          const disabled = !on && lantern.restDays.length >= 2;
          return <button key={day} type="button" aria-pressed={on} disabled={disabled} onClick={() => toggleRest(day)}>周{label}</button>;
        })}
      </div>
      <p className="muted-copy">休息日不算断签，也不消耗护灯罩。休息日的设置请家长来定。</p>
    </div>
  </section>;
}
