from pathlib import Path

from agent.state import Report


def compare(model: Path, iteration: int) -> Report:
    # These constants are fixtures for testing routing, never measurements.
    if not model.is_file():
        raise FileNotFoundError(model)
    values = (0.63, 0.62, 0.41) if iteration == 1 else (0.86, 0.81, 0.19)
    return Report(iou=values[0], ssim=values[1], lpips=values[2], physics="mock_pass")
