"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import type { CommApi, TaskView } from "@/lib/comm/api";

import styles from "./tasks-list.module.css";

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
  const t = useTranslations("helper.tasksSection");
  const [resolved, setResolved] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const answer = async (task: TaskView, optionId: string) => {
    setBusy(task.id);
    const result = await api.respondTask(task.id, optionId);
    setResolved((prev) => ({ ...prev, [task.id]: result.status }));
    setBusy(null);
  };

  if (tasks.length === 0) return <p>{t("empty")}</p>;

  return (
    <ul data-testid="tasks" className={styles.list}>
      {tasks.map((task) => {
        const status = resolved[task.id];
        return (
          <li key={task.id} className="task" style={{ margin: "12px 0" }}>
            {(task.payload as { question?: string }).question && (
              <p>{(task.payload as { question?: string }).question}</p>
            )}
            {status ? (
              <p data-testid="task-done" className={styles.done}>
                {status === "already_completed" ? t("doneOtherChannel") : t("done")}
              </p>
            ) : (
              <div data-strength={task.strength} className={styles.options}>
                {optionsOf(task).map((option) => (
                  <Button
                    key={option.id}
                    variant="secondary"
                    type="button"
                    disabled={busy === task.id}
                    className={styles.option}
                    onClick={() => answer(task, option.id)}
                  >
                    {option.title}
                  </Button>
                ))}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
