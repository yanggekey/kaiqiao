/** 郑州全览文化传媒有限公司 保留所有权利（All Rights Reserved）。 */
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ChevronDown, ChevronRight, Search } from "lucide-react";
import { editionsFor, resolveUnits, type Term } from "@/lib/lesson/curriculum";
import { TAXONOMY_TOPICS, topicsByUnit, type TaxonomyTopic } from "@/lib/lesson/taxonomy";
import { hasTopicQuestions } from "@/lib/lesson/taxonomy-questions";
import type { Grade } from "@/lib/math/types";
import { TopicPractice, recordTopicPractice } from "./topic-practice";
import "./practice-bank.css";

type Group = { key: string; title: string; term: Term; topics: TaxonomyTopic[] };
const terms: Term[] = ["上", "下"];

export function TaxonomyBank({ grade }: { grade: Grade }) {
  const [active, setActive] = useState<TaxonomyTopic | null>(null);
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState<Term | "">("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const back = useRef<HTMLButtonElement>(null);
  const groups = useMemo<Group[]>(() => {
    const edition = editionsFor("math")[0];
    const result: Group[] = [];
    for (const semester of terms) {
      for (const unit of resolveUnits(edition, grade, semester).units) {
        const topics = topicsByUnit(unit.id).filter(topic => topic.grade === grade);
        if (topics.length) result.push({ key: semester + unit.id, title: unit.title, term: semester, topics });
      }
    }
    const mapped = new Set(result.flatMap(group => group.topics.map(topic => topic.id)));
    for (const semester of terms) {
      const topics = TAXONOMY_TOPICS.filter(topic => topic.grade === grade && topic.semester === semester && !mapped.has(topic.id));
      if (topics.length) result.push({ key: semester + "-other", title: "其他知识点", term: semester, topics });
    }
    return result;
  }, [grade]);
  const keyword = query.trim().toLocaleLowerCase();
  const visible = groups.filter(group => !term || group.term === term).map(group => ({
    ...group,
    topics: group.topics.filter(topic => [group.title, topic.name, topic.description].some(value => value.toLocaleLowerCase().includes(keyword))),
  })).filter(group => group.topics.length);
  const total = new Set(visible.flatMap(group => group.topics.map(topic => topic.id))).size;

  useEffect(() => {
    if (active) {
      back.current?.focus({ preventScroll: true });
      back.current?.scrollIntoView({ block: "nearest" });
    } else {
      opener.current?.focus();
      opener.current = null;
    }
  }, [active]);

  return <>
    <div hidden={active !== null}>
      <div className="bank-filter-strip">
        <label className="bank-search"><Search size={19} aria-hidden="true" /><input type="search" aria-label="搜索图谱单元或知识点" placeholder="搜知识点或单元" value={query} onChange={e => setQuery(e.target.value)} /></label>
        <select className="bank-select" aria-label="按学期筛选" value={term} onChange={e => { setTerm(e.target.value as Term | ""); setExpanded(null); }}>
          <option value="">全部学期</option><option value="上">上册</option><option value="下">下册</option>
        </select>
      </div>
      <div className="bank-list-caption"><h2>{keyword ? "搜索结果" : "教材单元"}</h2><span role="status">{total} 个知识点</span></div>
      {visible.length ? <div className="bank-unit-list">
        {visible.map(group => {
          const open = !!keyword || expanded === group.key;
          const panelId = `bank-unit-${group.key}`;
          return <section key={group.key} className="bank-unit">
            <h3>{keyword ? <span className="bank-unit-head">
              <span>{group.title}</span><small>{group.term}册 · {group.topics.length} 个</small>
            </span> : <button type="button" className="bank-unit-head" aria-expanded={open} aria-controls={panelId} onClick={() => setExpanded(open ? null : group.key)}>
              <span>{group.title}</span><small>{group.term}册 · {group.topics.length} 个</small><ChevronDown size={17} aria-hidden="true" />
            </button>}</h3>
            <ul id={panelId} className="bank-unit-topics" hidden={!open}>{open && group.topics.map(topic => {
              const available = hasTopicQuestions(topic.id);
              return <li key={topic.id}><button type="button" className="bank-topic" disabled={!available} onClick={e => { opener.current = e.currentTarget; setActive(topic); }}>
                <span>{topic.name}</span><small>{available ? "4 题" : "暂无题目"}</small>{available && <ChevronRight size={15} aria-hidden="true" />}
              </button></li>;
            })}</ul>
          </section>;
        })}
      </div> : <p className="bank-empty">{groups.length ? "没有匹配的知识点，试试其他关键词或学期。" : "本年级题库正在编写中。"}</p>}
      {visible.length > 0 && <p className="bank-muted bank-scope">每个知识点 4 道固定题。答题记录计入学情「最近 7 天」。</p>}
    </div>
    {active && <div className="bank-focus">
      <button ref={back} type="button" className="bank-back" onClick={() => setActive(null)}><ArrowLeft size={17} />返回题库</button>
      <TopicPractice topicId={active.id} topicName={active.name} onClose={() => setActive(null)} onRecord={recordTopicPractice} />
    </div>}
  </>;
}
