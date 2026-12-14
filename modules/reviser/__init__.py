from agent.state import Report


def revise(report: Report, lens_scale: float) -> tuple[float, str]:
    if lens_scale < 1:
        return 1.0, f"模拟轮廓 IoU {report.iou:.2f}，将镜头直径从 {lens_scale:.0%} 调至 100%"
    return lens_scale, "已达预设尺寸，保持参数复测"
