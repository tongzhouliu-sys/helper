"use client";

import { useState } from "react";

import type { CommApi, TaskView } from "@/lib/comm/api";

/** Understanding-confirmation tasks, touch form (V1.1 §6.3): option strength
 * renders large tap buttons; scenario strength renders a single-select list.
 * A task already answered on the other channel resolves to "已完成" — the
 * idempotent response the backend returns (E7-T09). */

interface Option {
  id: string;
  title: string;
}

function optionsOf(task: TaskView): Option[] {
  const payload = task.payload as { buttons?: Option[]; options?: Option[] };
  return payload.options ?? payload.buttons ?? [];
}

export function TasksList({ tasks, api }: { tasks: TaskView[]; api: CommApi }) {
  const [resolved, setResolved] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const answer = async (task: TaskView, optionId: string) => {
    setBusy(task.id);
    const result = await api.respondTask(task.id, optionId);
    setResolved((prev) => ({ ...prev, [task.id]: result.status }));
    setBusy(null);
  };

  if (tasks.length === 0) return <p>暂无待确认</p>;

  return (
    <ul data-testid="tasks" style={{ listStyle: "none", padding: 0 }}>
      {tasks.map((task) => {
        const status = resolved[task.id];
        return (
          <li key={task.id} className="task" style={{ margin: "12px 0" }}>
            {(task.payload as { question?: string }).question && (
              <p>{(task.payload as { question?: string }).question}</p>
            )}
            {status ? (
              <p data-testid="task-done" style={{ color: "#16a34a" }}>
                {status === "already_completed" ? "已完成（其他通道已答）" : "已完成"}
              </p>
            ) : (
              <div
                data-strength={task.strength}
                style={{ display: "flex", flexDirection: "column", gap: 8 }}
              >
                {optionsOf(task).map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    disabled={busy === task.id}
                    style={{ padding: "14px 16px", fontSize: 16 }}
                    onClick={() => answer(task, option.id)}
                  >
                    {option.title}
                  </button>
                ))}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
