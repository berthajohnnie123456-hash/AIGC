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
Provider = Literal["mock", "trellis", "tripo", "gateway"]


class Run(Contract):
    id: str
    name: str
    created: datetime
    mode: Provider = "mock"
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
