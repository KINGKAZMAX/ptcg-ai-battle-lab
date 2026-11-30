# 精简时间线与实验结论

时间线采用项目原始记录中的日期，不使用文件复制时间推断训练时间。归档整理日期为 2026-11-30。完整重复日志和失败权重不纳入推荐发布。

| 日期/阶段 | 保留的关键信息 | 对继续训练的意义 |
|---|---|---|
| 2026-06-22，Session 44 reset | 规则/搜索优先；停止仅在 random/mirror 自博弈上验证的复杂模型 | 先建立可信真实对手评测，再增加模型复杂度 |
| 2026-06-26，Session 49 | 完整 brain×deck catalog；Lucario RL+MCTS field v5 未超过 basic/Search | 不把更多训练轮数等同于更强 agent |
| 2026-06-28，Archaludon 主线 | R7 空后备保护版本历史 pin 1196.1 μ；报告峰值 1224.2 μ | pin 属于明确旧版本；后续源码不冒充同一 artifact |
| 2026-07-30/31，多 lane 工厂 | Arch / Iono / Crustle / GPU / intel / director；确立单杠杆 pooled A/B 与不可降低的门槛 | 记录对手 pilot、数据集、代码指纹与统计误差 |
| 2026-07-31，测量修正 | 多个随机 pilot gate 虚高；Iono pooled 仍在约 50–54% 区间；拒绝 noisy max-latch | meta_fast 高分不能作为实战能力证明 |
| 2026-08-09 至 08-14，学习型 prior | Top10 可见决策 curriculum；CUDA option/route prior；精确同状态动作支持持续不足 | 用 prior 选择挖掘队列；没有 exact A/B 不接管 runtime |
| 2026-08-14，最后一批明确实验结论 | Alpha Alakazam g640 59.53%；独立 g320 52.50%；route_not_ready_T4+ 弱点稳定；多个 forced replay 未触发 | 跨样本的路线弱点可复现；替代动作的收益仍未建立 |
| 2026-08-16，状态板快照 | INSTRUMENT_DRIFT / HOLD，四个 gate 缺有效当前证据；旧榜读数标记 STALE | 不能把 8 月状态快照写成当前可提交或当前排名 |
| 2026-11-30，本次整理 | 去重、分类、隐私处理、官方来源补充；修正公开副本 option-prior 泄漏与 holdout，7 项合成测试通过 | 目标是让别人从清楚的起点继续训练 |

## 被删除/缺失的证据

- `RULINGS.md` 曾将旧 RL/PPO/AZ/GA 源码指向 `graveyard/pre-reset-20260622`；当前本地仅有 main，读取该分支失败，不能保证恢复。
- `core/cards.py`、`engine.py`、`obs.py` 曾列在架构规划中，盘点时没有这些实现。
- 截图只收真实存在并完成隐私检查的文件；不存在的旧终端画面不会重建成“历史截图”。

机器可读摘要见 `catalogs/history/timeline.json`；复现入口见同目录 `TRAINING_GUIDE.md`。
