"use client";

import type { TableHTMLAttributes } from "react";
import styles from "./data-table.module.css";

/**
 * 通用数据表容器 + 对齐辅助类。页面直接引用本模块导出的样式对象：
 *   import { tableStyles as t } from "@/app/components/ui/data-table";
 *   <table className={t.table}> … <td className={t.num}>123</td>
 *
 * 这样既复用了统一的表头/行 hover/边框，又保留了各页自定义行列的灵活性
 * （fkb-entries 内联编辑、consensus 矩阵等结构差异较大，不适合强约束的
 * DataTable 组件）。cellStyle 的六处重复因此被消除。
 */
export const tableStyles = styles;

export function Table(props: TableHTMLAttributes<HTMLTableElement>) {
  return <table className={styles.table} {...props} />;
}
