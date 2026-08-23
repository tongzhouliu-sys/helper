import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi, TaskView } from "@/lib/comm/api";
import { TasksList } from "./tasks-list";

const SCENARIO_TASK: TaskView = {
  id: "task-1",
  strength: "scenario",
  payload: {
    question: "灶台起火时应先做什么？",
    options: [
      { id: "opt-correct", title: "关闭燃气总阀" },
      { id: "opt-wrong", title: "泼水" },
    ],
    correct_option_id: "opt-correct",
  },
  entry_id: "entry-1",
  event_id: "event-1",
};

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

describe("TasksList", () => {
  it("answering a scenario responds with the selected option (advances consensus)", async () => {
    const api = {
      respondTask: vi.fn().mockResolvedValue({ status: "completed" }),
    } as unknown as CommApi;
    const { getByText, getByTestId } = renderPage(<TasksList tasks={[SCENARIO_TASK]} api={api} />);
    // scenario renders as a single-select touch list.
    expect(getByTestId("tasks").querySelector('[data-strength="scenario"]')).not.toBeNull();
    fireEvent.click(getByText("关闭燃气总阀"));
    await waitFor(() => expect(api.respondTask).toHaveBeenCalledWith("task-1", "opt-correct"));
    await waitFor(() => getByTestId("task-done"));
  });

  it("a task already answered on another channel shows 已完成 (idempotent)", async () => {
    const api = {
      respondTask: vi.fn().mockResolvedValue({ status: "already_completed" }),
    } as unknown as CommApi;
    const optionTask: TaskView = {
      id: "task-2",
      strength: "option",
      payload: { buttons: [{ id: "confirm_understood", title: "明白" }] },
      entry_id: null,
      event_id: "e2",
    };
    const { getByText, getByTestId } = renderPage(<TasksList tasks={[optionTask]} api={api} />);
    fireEvent.click(getByText("明白"));
    await waitFor(() =>
      expect(getByTestId("task-done").textContent).toContain("其他通道已答"),
    );
  });
});
