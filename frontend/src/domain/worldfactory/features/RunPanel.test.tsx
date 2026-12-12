import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { RunCosts, RunState, RunTask } from "../api/client";
import { RunPanel, formatDuration } from "./RunPanel";

function task(overrides: Partial<RunTask>): RunTask {
  return {
    task_id: "t1", position: 1, handler: "diag.cpu", title: "Calcul CPU A", status: "running",
    attempts: 1, max_attempts: 3, weight: 3, error: null, key: "cpu_a", capability: "cpu",
    timeout_seconds: 300, depends_on: [], progress: null, has_checkpoint: false, liveness: null,
    ...overrides,
  };
}

function run(overrides: Partial<RunState>, tasks: RunTask[]): RunState {
  return {
    run_id: "r1", status: "running", kind: "diagnostic", blocked_reason: null,
    budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" },
    progress: { accepted_weight: 0, total_weight: 5, ratio: 0, tasks_done: 0, tasks_total: tasks.length },
    error: null, started_at: null, finished_at: null, last_heartbeat_at: null, last_summary_at: null,
    tasks, ...overrides,
  };
}

const costs: RunCosts = {
  run_id: "r1", mode: "LOCAL_ONLY", currency: "USD", maximum: "0", computed: "0", reserved: "0",
  billed: "0", unknown: { count: 0, reserved: "0" }, local_calls: 1, external_calls: 1,
  refused_calls: 1, scopes: [],
  lines: [{
    call_id: "c1", task_id: "t3", task_title: "Passerelle", purpose: "x", provider: "mock-paid",
    model: "synthetic-test", local: false, status: "refused", currency: "USD", reserved: "0",
    computed: null, billed: null, reason: "local_only: LOCAL_ONLY run", error: null, duration_ms: null,
  }],
};

describe("RunPanel", () => {
  it("formats durations", () => {
    expect(formatDuration(12.4)).toBe("12 s");
    expect(formatDuration(120)).toBe("2 min");
    expect(formatDuration(185)).toBe("3 min 5 s");
  });

  it("shows a silent task as alive, with drift since the last fetch", () => {
    const silent = task({
      liveness: { state: "silent", silent_for_s: 100, elapsed_s: 110, worker: "w1", timeout_s: 300 },
    });
    const waiting = task({ task_id: "t3", key: "model", title: "Passerelle", status: "queued",
      depends_on: ["cpu_a"] });
    render(<RunPanel run={run({}, [silent, waiting])} costs={costs} summary={null}
      lastSignalAt={1_000} fetchedAt={1_000} now={21_000} onCommand={() => undefined} />);
    expect(screen.getByText("silencieux depuis 2 min — worker vivant")).toBeTruthy();
    expect(screen.getByText("après : Calcul CPU A")).toBeTruthy();
    expect(screen.getByTestId("wf-supervisor").textContent).toContain("20 s");
  });

  it("explains a blocked run and offers resume / cancel", () => {
    const onCommand = vi.fn();
    const blocked = task({ status: "blocked", error: "local_only: LOCAL_ONLY run" });
    render(<RunPanel run={run({ status: "blocked", blocked_reason: "local_only: LOCAL_ONLY run" }, [blocked])}
      costs={costs} summary={null} lastSignalAt={null} fetchedAt={0} now={0} onCommand={onCommand} />);
    expect(screen.getByTestId("wf-blocked").textContent).toContain("le fournisseur n'a pas été appelé");
    fireEvent.click(screen.getByText("Annuler le run"));
    expect(onCommand).toHaveBeenCalledWith("cancel");
    expect(screen.getByTestId("wf-costs").textContent).toContain("0 USD calculé");
    expect(screen.getByTestId("wf-costs").textContent).toContain("1 refusé(s)");
  });
});
