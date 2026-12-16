from datetime import datetime
from pathlib import Path
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Hypothesis(Contract):
    part: str
    evidence: str


class Analysis(Contract):
    subject: str
    viewpoint: str
    occlusions: list[str]
    proportions: str
    unseen_hypotheses: list[Hypothesis]


class Report(Contract):
    iou: float = Field(ge=0, le=1)
    ssim: float = Field(ge=0, le=1)
    lpips: float = Field(ge=0)
    physics: Literal["mock_pass", "mock_fail"]


class Round(Contract):
    iteration: int
    model_path: str
    compare_report: Report | None
    passed: bool | None
    revision_action: str | None
    lens_scale: float | None


Status = Literal["passed", "limit", "stalled", "manual", "failed", "running", "generated"]
Provider = Literal["mock", "trellis", "tripo", "gateway", "codex"]
Category = Literal["auto", "sculpture", "building", "general"]


class MeshStats(Contract):
    faces: int
    boundary: int
    nonmanifold: int
    duplicate: int
    degenerate: int
    intersections: int | None
    components: int
    detached: int
    supported: bool
    closed: bool
    winding: bool
    thin: float | None
    genus: int | None
    alignment: float
    flags: list[str]


class Repair(Contract):
    state: Literal["pending", "checked", "review", "accepted", "reverted", "clean", "failed"] = (
        "pending"
    )
    category: Category = "auto"
    action: Literal["inspect", "volume", "local"] = "inspect"
    reason: str = ""
    source_sha: str = ""
    before: MeshStats | None = None
    after: MeshStats | None = None
    overlaps: list[float] = Field(default_factory=list)
    fragments: int = 0


class Studio(Contract):
    category: Category = "auto"
    profile: Literal["fast", "quality", "ultra", "extreme"] = "quality"
    seed: int = Field(default=42, ge=0, le=2147483647)
    dual: bool = False
    viewset: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")
    selected: list[int] = Field(default_factory=list, max_length=6)


class Run(Contract):
    id: str
    name: str
    created: datetime
    mode: Provider | Literal["repair"] = "mock"
    parent_id: str | None = None
    parent_iteration: int | None = None
    repair: Repair | None = None
    studio: Studio | None = None
    previews: list[Literal["structure", "mesh"]] = Field(default_factory=list)
    check_only: bool = False
    task_id: str | None = None
    generation: dict[str, str | int | float] | None = None
    image_path: str
    analysis: Analysis | None
    rounds: list[Round]
    status: Status
    reason: str
    review: Literal["pending"] = "pending"
    thresholds: dict[str, float]
    max_rounds: int


class State(TypedDict, total=False):
    image_path: Path
    analysis: Analysis
    model_path: Path
    compare_report: Report
    iteration: int
    status: Status | Literal["running"]
    rounds: list[Round]
    lens_scale: float
    revision_action: str | None
    reason: str
    manual_reason: str
