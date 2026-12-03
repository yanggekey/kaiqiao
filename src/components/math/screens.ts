// 课堂（含课程演示与随堂练习组件）按需加载：首页、题库和练习不必先下载它。离线单文件版
// offline.html 构建时把本模块替换为 screens.static.ts（见 vite.config.ts 的 KAIQIAO_SINGLE_FILE），保持一个文件能用。
// 理解页 learning.tsx 很小且 UnitProgress 被学情页静态使用，拆出来几乎不省体积，不拆。
// 图谱题库和课堂同属一个包：两个 lazy 指向同一模块，只拆出一个 classroom-* 块，
// Service Worker 预缓存和离线单文件版都按这个块处理。
import { lazy } from "react";

export const Classroom = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.Classroom })));
export const TaxonomyBank = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.TaxonomyBank })));

export const MicroGameRoom = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.MicroGameRoom })));

// v0.25：自选组卷、口算题卡打印、错题再练卷，同样放进课堂块（离线预缓存按这个块算）。
export const ComposePanel = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.ComposePanel })));
export const PrintCards = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.PrintCards })));
export const RetryPanel = lazy(() => import("@/components/lesson/classroom").then((m) => ({ default: m.RetryPanel })));
