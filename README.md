# 灯具场景图制作流程

一套用于美国亚马逊灯具主图、副图、A+和手机端场景的制作规则与本地工具，也保留Wayfair平台分流。

核心方法：**AI生成无灯背景 → 用用户原始透明PNG锁定合成 → 导出精确JPG → 检查实际成品 → 确认后归档。**

本仓库保存流程、提示词和通用工具。产品原图、客户图片、生成图库及成品留在本地，不随仓库提交。

## 开始使用

需要Python 3.11或更新版本：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

1. 阅读[项目规则](AGENTS.md)和[完整制作流程](docs/workflow.md)。
2. 把产品PNG和光效参考放入本地 `inputs/<SKU>/`。
3. 复制[产品需求模板](examples/product-spec.example.json)，填写尺寸、类型、房型与画幅；以当次需求覆盖默认值。
4. 按[提示词模板](docs/prompt-templates.md)调用可用的生图工具，先确认一张，再扩展。生图阶段不画灯具。
5. 将生成工具返回的场景文件整理为精确JPG。手机端需要重新构图，禁止用横版直接裁切替代。
6. 填写[合成配置模板](examples/jobs.example.json)，用原产品PNG本地合成。所有配置路径相对于配置文件所在目录。
7. 检查实际JPG、产品完整性、光效、真实相机逻辑及墙顶线净空。
8. 用户确认后，把生成的检查报告中对应条目的 `approved` 改为 `true`，晋升至正式交付目录。

## 本地命令

```powershell
# 全画面导出：比例不一致会拒绝，不自动裁剪
python scripts/scene_workflow.py export --source local/generated-bedroom.png --output-root output/DEMO --output backgrounds/bedroom.jpg --size 1200 1600

# 从明确选定的远离光晕天花样本拟合源光效底色，样本坐标必须来自实际图像
python scripts/scene_workflow.py fit-light --photo inputs/DEMO/light-effect.png --body-bbox 100 100 900 600 --sample-box 0 0 200 80 --sample-box 800 0 1000 80 --sample-box 0 600 200 700 --output local/DEMO-light-recipe.json

# 合成前必须填写准确的产品边界、位置、天花折线与最小净空
python scripts/scene_workflow.py compose --manifest examples/jobs.local.json

# 检查尺寸、格式及成品/配对背景是否存在；视觉检查仍须逐张进行
python scripts/scene_workflow.py qc --manifest output/DEMO/composition-report.json

# 仅晋升已经确认的条目，逐文件原字节校验，不重编码、不删除原图
python scripts/scene_workflow.py finalize --manifest output/DEMO/composition-report.json --destination output/DEMO/delivery

# 本地验证
python -m unittest discover -s tests -v
```

`fit-light` 的本体框和三个采样框只是命令格式，必须替换为实际源图坐标。拟合后把 [光效配置模板](examples/light.example.json) 的字段填入合成配置的 `light` 对象；配置路径相对于合成配置文件。没有源光效照片时可省略光效配置；需要自动光效时先做小样确认，不默认叠加程序光晕。

## 文件说明

| 文件 | 用途 |
|---|---|
| [AGENTS.md](AGENTS.md) | AI助手执行任务时应遵守的制作规则 |
| [docs/workflow.md](docs/workflow.md) | 从接收需求到交付的完整流程 |
| [docs/platforms.md](docs/platforms.md) | Amazon、Wayfair与用户自定义画幅 |
| [docs/quality-checks.md](docs/quality-checks.md) | 摄影、产品锁定、光效和净空检查 |
| [docs/prompt-templates.md](docs/prompt-templates.md) | 新场景、特写、对比组与手机端提示词 |
| [docs/color-and-light.md](docs/color-and-light.md) | 环境色、方向光与源光效融合 |
| [docs/github-sync.md](docs/github-sync.md) | 仓库范围、同步和本地数据保护 |
| [scripts/scene_workflow.py](scripts/scene_workflow.py) | JPG导出、光效拟合、原图合成、核验和归档 |
| [examples](examples/) | 无私人路径、无真实产品素材的配置模板 |

本地脚本不调用图像模型，也不需要或保存任何API密钥。AI生成和视觉复核由当前可用的工具完成；这些规则不构成平台审核通过的保证。

## 版本原则

基于截至2026-11-27确认的制作方法整理。继承摄影、颜色组织及产品保护方法，不复制上一SKU的家具，也不把某款的RGB、灯具占比或数量设为所有新品的固定标准。旧版临时脚本中的自动裁切、白底自动抠图和默认程序光晕没有带入本仓库。
