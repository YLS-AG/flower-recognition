# 阶段 3 冻结模型（后端推理用）

本目录只保存阶段 3 已冻结的推理权重与配置，不包含训练数据，也不允许服务在线更新。

| 文件 | 来源 | 说明 |
|---|---|---|
| `flower_classifier.pt` | `ml/artifacts/classifier/final_twostage_effnet/last.pt` | EfficientNet-B0 最终两阶段权重（train+dev 2,038，基础增强，12 epoch） |
| `flower_gate.pt` | `ml/artifacts/gate/baseline/best.pt` | MobileNetV3-Small 门控最佳 AUROC checkpoint |
| `classifier_config.yaml` | `ml/artifacts/classifier/final_twostage_effnet/config_snapshot.yaml` | 分类训练配置（仅用于确认架构/输入尺寸，不做在线训练） |
| `gate_config.yaml` | `ml/artifacts/gate/baseline/config_snapshot.yaml` | 门控训练配置 |

SHA256：

- `flower_classifier.pt`: `D4EA84DE4E7FA4DFF9CE2F569BDDEDB2BC61F53855B14F045FE95968C5844E62`
- `flower_gate.pt`: `3218472A1CF9E21078DE8B67A2B2F196D2170FB7529B1E46630C1BEE04FADB7D`

固定推理参数（`config.py`）：

- 门控阈值：`0.79638671875`
- 分类阈值：`0.60`
- Top1-Top2 margin：`0.08`
- 温度：`0.5040191821579522`

`model/architectures.py` 按训练时的 head 替换方式严格加载；`model/preprocess.py` 与阶段 3 `build_eval_transform` 的验证集变换一致，并由 `tests/test_backend.py` 做张量级对比。服务启动时一次性加载，不重新训练、不改阈值、不替换 ConvNeXt-Tiny。
