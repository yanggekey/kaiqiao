import { lanternView } from "@/lib/math/lantern";
import { todayStamp } from "@/lib/math/progress";
import { useMath } from "@/store/math";
import { Mascot } from "./mascot";
import { useNow } from "./pages";
import { ParentZone } from "./wish-zone";

/** 首页小灯笼卡片：本周点亮、累计点亮、灯笼串、护灯罩、灯笼盒、家长区入口。 */
export function LanternCard() {
  const lantern = useMath((s) => s.lantern);
  const now = useNow();
  const view = lanternView(lantern, todayStamp(now), now);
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
    <ParentZone />
  </section>;
}
