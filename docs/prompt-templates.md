# 生图提示词模板

把占位内容换成当前SKU信息，坐标均基于实际生成尺寸。不要混用原生图和目标图坐标。输入图片要明确标注为空背景编辑目标、色彩参考或产品理解参考；最终产品不交给AI重画。

## 新环境场景

```text
Use case: photorealistic-natural.
Create one new [aspect ratio] photograph of an attainable American [room] in [style].
Background only for later local insertion of the ORIGINAL product PNG. No fixture, fan, mounting marker or glow.
Camera: [height], normal [focal length] lens impression, [upward pitch], [three-quarter angle].
Normal [ceiling height] flat ceiling, two adjacent walls and ordinary furniture scale.
Reserve a broad continuous ceiling at [installation region]; wall-ceiling lines remain safely outside the full planned product contour.
Furniture: [unique bed/sofa/console], window: [type, treatment, direction], useful daily details: [restrained list].
Match the approved current-SKU color and exposure reference. Keep directional window light, far-side shade and material detail.
No global yellow filter, flat overexposure, grey-dark room, extra fixture, text, watermark or people.
```

## A+特写

```text
Create a new [ratio] upper-room close-up photograph matching the original product angle.
Background only. Keep [window/curtain] on one lower side and [thin artwork/material detail] on the other.
Only elements physically visible from this one upward-looking camera; no floor or forced low furniture.
The future complete product contour occupies [region]. Keep wall-ceiling lines comfortably below the nearest contour, not merely non-overlapping.
Preserve approved neutral-warm paint and directional daylight. No generated fixture, placeholder or fixture glow.
```

## 装修风格对比组

每组先确定两个清晰风格，再分别描述家具形态、材质、窗饰与布局；例如皮革与木脚的中世纪客厅，对比亚麻裙摆沙发与百叶窗的海岸客厅。保持相近住宅档次、摄影质感和产品色彩关系，不能只换靠垫颜色。

## 手机端重新构图

```text
Input image 1 is the approved EMPTY room edit target.
Recompose the SAME room identity as a new native 3:5 portrait photograph.
Do not crop or stretch the landscape reference. Reposition one real camera and rebuild the framing.
Retain characteristic furniture design, window treatment, material colors and daylight direction.
Reserve enough ceiling for the entire planned product contour, with clear top and wall-ceiling-line margins.
Show useful furniture and lived-in details in the middle and lower portrait; avoid excessive empty ceiling or floor.
No fixture or glow; the original product is composited locally afterwards.
```

## 局部反馈

灯具放大、缩小和移动由本地原始锁定图层处理，不重新生图。只有修改场景内容或真实取景时使用生图编辑。色调调整先改一张，确认后扩展；提示词只保留一个清楚的改动目标，并明确保持的内容。
