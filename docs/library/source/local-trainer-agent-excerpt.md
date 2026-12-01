# 本地 trainer agent 的历史摘录

来源：项目 `.cursor/agents/ptcg-rl-trainer.md`，原件声明为 2026-06-22 reset 阶段；导出于 2026-12-01。

这是实际本地 **agent角色配置**，不是 `SKILL.md`。原件的旧机器路径、Lucario训练命令及过时门槛均未作为当前操作指引发布。以下只摘录当时的任务协调部分，非完整原件。

## 3. Coordination

Before starting training:
- Check no other job is writing the same `--work` directory.
- Log command + PID in `.cursor/SESSION.md`.
- **Do not kill** background trains unless user asks.

Parallel safe work while CPU train runs: `core/` scaffold, docs, `gate_dragapult.py` probes — no edits to `lucario_mcts_runtime.py` mid-train without reason.

---


当前训练入口见 `docs/history/TRAINING_GUIDE.md`。历史配置存在，不证明每轮都成功执行或退休训练器已重新验证。
