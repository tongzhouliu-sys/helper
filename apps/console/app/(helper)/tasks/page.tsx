"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type TaskView } from "@/lib/comm/api";
import { TasksList } from "./tasks-list";

/** Employee to-confirm page (E8-T06). */
export default function HelperTasksPage() {
  const t = useTranslations("helper.tasksSection");
  const [tasks, setTasks] = useState<TaskView[]>([]);
  useEffect(() => {
    commApi.listTasks().then(setTasks).catch(() => undefined);
  }, []);
  return (
    <section>
      <h1>{t("title")}</h1>
      <TasksList tasks={tasks} api={commApi} />
    </section>
  );
}
