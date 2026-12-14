from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    tripo_api_key: SecretStr = SecretStr("")
    tripo_china: bool = False
    tripo_model: str = "v3.1-20260211"
    timeout_s: int = Field(900, ge=30, le=3600)
    trellis_steps: int = Field(12, ge=1, le=50)
    trellis_seed: int = Field(42, ge=0, le=2147483647)
    trellis_port: int = Field(8787, ge=1024, le=65535)
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="FORMA_", extra="ignore")
    output: Path = ROOT / "outputs"
    max_rounds: int = Field(5, ge=1, le=10)
    max_mb: int = Field(10, ge=1, le=25)
    iou: float = Field(0.75, ge=0, le=1)
    ssim: float = Field(0.70, ge=0, le=1)
    lpips: float = Field(0.30, ge=0, le=1)
