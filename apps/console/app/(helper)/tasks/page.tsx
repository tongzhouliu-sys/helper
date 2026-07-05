"use client";

import { useEffect, useState } from "react";

import { commApi, type TaskView } from "@/lib/comm/api";
import { TasksList } from "./tasks-list";

/** Employee to-confirm page (E8-T06). */
export default function HelperTasksPage() {
  const [tasks, setTasks] = useState<TaskView[]>([]);
  useEffect(() => {
    commApi.listTasks().then(setTasks).catch(() => undefined);
  }, []);
  return (
    <section>
      <h1>待确认</h1>
      <TasksList tasks={tasks} api={commApi} />
    </section>
  );
}
