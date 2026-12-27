# 数据集说明

本目录为“花识 102”课程项目使用的数据集合集，包含原始图片、manifest、标注与知识库。

## 1. 目录结构

| 目录/文件 | 内容 |
|---|---|
| `raw/` | 原始图片：`oxford102/`、`openimages_gate/`、`openimages_gate_art/` |
| `manifests/` | 分类/门控 manifest、split、fold、质量报告、SHA256SUMS |
| `annotations/` | `oxford102_class_names.csv`、`oxford102_labels.csv` |
| `knowledge/` | knowledge v1.0 102 条、26 字段 schema、状态与复核队列 |

## 2. 规模

- **Oxford 102 Flowers**：原始 8,189 张，MD5 精确去重后 8,185 张，102 类，每类 40–258 张，均值约 80 张。
- **Open Images V7（门控补充）**：3,006 张，其中 2,100 张非花卉、906 张花/域正样本。
- **门控合并数据**：11,191 条；3,136 train / 1,446 val / 6,609 test；test 中 6,301 花/域正样本 + 308 非花卉。
- **分类数据**：1,019 train / 1,019 val / 6,147 test；非测试开发池 2,038 张，用于 5 折交叉验证与阈值/温度校准。
- **知识库**：102 条，全部为 pending；0 条 verified；33 条 high-risk；当前尚未达到 production_ready。

## 3. 许可与使用边界

- Oxford 102 Flowers 来自 Nilsback & Zisserman / VGG Oxford；项目实际使用 The Alan Turing Institute 在 Zenodo 的镜像（DOI: 10.5281/zenodo.7107236）。镜像 Rights 标注为 CC BY 4.0，上游表述存在差异，本项目按更严格的 CC BY 4.0 口径处理，保留作者、机构、DOI 与许可信息。
- Open Images V7 所选图片的元数据许可为 CC BY 2.0；每条记录保留 image_id、作者、URL、license、domain 与 MD5。
- 原始图片仅用于课程非商业学习，不在本项目内公开再分发；引用与署名信息保留在 manifest 与知识库中。
- 分类 test 6,147 张与门控 test 6,609 条为锁定测试集，不参与训练、早停、阈值、温度或展示策略选择。

## 4. 训练与评估约定

- 分类最终模型使用 train+dev 共 2,038 张，12 epoch；门控使用 6 epoch，best epoch 2。
- 预处理统一为 EXIF → RGB → Resize(256) → CenterCrop(224) → ImageNet 标准化。
- 最终分类关闭强增强，使用基础增强；门控配置 `style_prob=0`。
- 原始训练日志位于 `源代码/ml/artifacts/`（或项目 `ml/artifacts/`），逐 epoch 指标在对应实验目录的 `history.json`。
