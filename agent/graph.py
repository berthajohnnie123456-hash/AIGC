from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from langgraph.graph import END, START, StateGraph

from agent.state import Analysis, Report, Round, State
from configs import Settings
from modules import builder, comparator, reader, reviser


@dataclass(frozen=True)
class Adapters:
    read: Callable[[Path], Analysis] = reader.read
    build: Callable[[Path, Analysis, Path, float], None] = builder.build
    compare: Callable[[Path, int], Report] = comparator.compare
    revise: Callable[[Report, float], tuple[float, str]] = reviser.revise


def pipeline(settings: Settings, adapters: Adapters = Adapters()):
    def read(state: State):
        return {
            "analysis": adapters.read(state["image_path"]),
            "iteration": 0,
            "rounds": [],
            "lens_scale": 0.76,
            "revision_action": None,
        }

    def build(state: State):
        path = state["image_path"].parent / f"iter_{state['iteration'] + 1}" / "model.glb"
        path.parent.mkdir(exist_ok=True)
        adapters.build(state["image_path"], state["analysis"], path, state["lens_scale"])
        return {"model_path": path}

    def compare(state: State):
        n = state["iteration"] + 1
        path = state["model_path"]
        r = adapters.compare(path, n)
        passed = (
            r.iou >= settings.iou
            and r.ssim >= settings.ssim
            and r.lpips <= settings.lpips
            and r.physics == "mock_pass"
        )
        item = Round(
            iteration=n,
            model_path=f"iter_{n}/model.glb",
            compare_report=r,
            passed=passed,
            revision_action=state["revision_action"],
            lens_scale=state["lens_scale"],
        )
        (path.parent / "round.json").write_text(item.model_dump_json(indent=2), encoding="utf-8")
        history = [*state["rounds"], item]
        status, reason = "running", "待修订"
        if passed:
            status, reason = "passed", "模拟指标达标，待人工评审"
        elif state.get("manual_reason", "").strip():
            status, reason = "manual", state["manual_reason"]
        elif n >= settings.max_rounds:
            status, reason = "limit", "达到迭代上限，模拟指标未达标"
        elif n >= 3:
            a, b, c = [x.compare_report for x in history[-3:]]
            if all(
                y.iou <= x.iou
                and y.ssim <= x.ssim
                and y.lpips >= x.lpips
                and not (x.physics == "mock_fail" and y.physics == "mock_pass")
                for x, y in [(a, b), (b, c)]
            ):
                status, reason = "stalled", "连续两轮无改善，转人工处理"
        return {
            "compare_report": r,
            "iteration": n,
            "rounds": history,
            "status": status,
            "reason": reason,
        }

    def revise(state: State):
        scale, action = adapters.revise(state["compare_report"], state["lens_scale"])
        return {"lens_scale": scale, "revision_action": action}

    def route(state: State) -> Literal["revise", "__end__"]:
        return "revise" if state["status"] == "running" else END

    graph = StateGraph(State)
    for name, node in [("read", read), ("build", build), ("compare", compare), ("revise", revise)]:
        graph.add_node(name, node)
    graph.add_edge(START, "read")
    graph.add_edge("read", "build")
    graph.add_edge("build", "compare")
    graph.add_conditional_edges("compare", route)
    graph.add_edge("revise", "build")
    return graph.compile()
