/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
import { useEffect, useMemo, useRef, useState } from "react";
import { editionsFor, resolveUnits, type Term } from "@/lib/lesson/curriculum";
import { TAXONOMY_TOPICS, topicsByUnit, type TaxonomyTopic } from "@/lib/lesson/taxonomy";
import { hasTopicQuestions } from "@/lib/lesson/taxonomy-questions";
import { recordActivity } from "@/lib/activity";
import { safeLocalStorage } from "@/lib/safe-storage";
import { useMath } from "@/store/math";
import type { Grade } from "@/lib/math/types";
import { TopicPractice } from "./topic-practice";

type Group = { key: string; title: string; term?: Term; topics: TaxonomyTopic[] };

/** 图谱题库：按教材单元列出本年级的自有知识点，每个点 4 道固定题
 *  （基础 2、标准 1、挑战 1）。通过 screens.ts 按需加载，和课堂同属
 *  一个包，离线也能用。自有题库目前有一至六年级。 */
export function TaxonomyBank({ grade }: { grade: Grade }) {
  const edition = editionsFor("math")[0];
  const [active, setActive] = useState<TaxonomyTopic | null>(null);
  const groups = useMemo<Group[]>(() => {
    const out: Group[] = [];
    for (const term of ["上", "下"] as Term[]) {
      for (const u of resolveUnits(edition, grade, term).units) {
        const topics = topicsByUnit(u.id);
        if (topics.length > 0) out.push({ key: u.id, title: u.title, term, topics });
      }
    }
    const mapped = new Set(out.flatMap((g) => g.topics.map((t) => t.id)));
    const rest = TAXONOMY_TOPICS.filter((t) => t.grade === grade && !mapped.has(t.id));
    if (rest.length > 0) out.push({ key: "__other__", title: "其他知识点", topics: rest });
    return out;
  }, [edition, grade]);
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const visible = groups.filter(g => !term || g.term === term).map(g => ({
    ...g, topics: g.topics.filter(t => (g.title + t.name).includes(query.trim())),
  })).filter(g => g.topics.length);
  const total = groups.reduce((n, g) => n + g.topics.length, 0);
  // 练一练面板挂在全部单元列表之后：点开后直接滚到面板跟前，否则在长列表里
  // 看起来像点了没反应。
  const practiceRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (active) practiceRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [active]);
  return <div>
    {total === 0 ? <p className="gentle-note">本年级的自有题库正在编写中，敬请期待。</p> : <p className="gentle-note">教材同步的固定题：每个知识点 4 道，答完给解析。{total} 个知识点，计入“这一周”和学情“最近 7 天”，不计入累计答题和闯关星星。</p>}
    <div className="bank-filters">
      <label className="learning-search"><input type="search" aria-label="搜索图谱单元或知识点" placeholder="搜单元或知识点…" value={query} onChange={e => { setQuery(e.target.value); setActive(null); }} /></label>
      <select aria-label="按学期筛选" value={term} onChange={e => { setTerm(e.target.value); setActive(null); }}>
        <option value="">全部学期</option><option value="上">上册</option><option value="下">下册</option>
      </select>
    </div>
    {!visible.length && total > 0 && <p role="status">没有匹配的知识点，请换个关键词或学期。</p>}
    {visible.map((g) => <section key={g.key} className="taxonomy-unit" aria-label={g.title}>
      <h2>{g.title}<small> · {g.term ? g.term + "册" : "未挂单元"} · {g.topics.length} 个知识点</small></h2>
      <div className="taxonomy-topics">{g.topics.map((t) => hasTopicQuestions(t.id)
        ? <button key={t.id} type="button" className="taxonomy-topic" onClick={() => setActive(t)}><span>{t.name}</span><small>练 4 题</small></button>
        : <button key={t.id} type="button" className="taxonomy-topic" disabled><span>{t.name}</span><small>暂无题目</small></button>)}</div>
    </section>)}
    {active ? <div ref={practiceRef}><TopicPractice topicId={active.id} topicName={active.name} onClose={() => setActive(null)} onRecord={(ok, ms) => { recordActivity(safeLocalStorage(), ok); useMath.getState().recordLanternSubmission({ ms }); }} /></div> : null}
  </div>;
}
