from pathlib import Path

from PIL import Image

from agent.state import Analysis, Hypothesis


def read(image: Path) -> Analysis:
    with Image.open(image) as source:
        w, h = source.size
    return Analysis(
        subject="复古相机（固定演示模型）",
        viewpoint="正视图（示例预设）",
        occlusions=["机身背面和底部不可见"],
        proportions=f"输入 {w} × {h} px，模型采用预设比例",
        unseen_hypotheses=[
            Hypothesis(
                part="机身背部设有取景窗",
                evidence="依据示例相机的光学取景器布局推断，未经实拍验证。",
            )
        ],
    )
