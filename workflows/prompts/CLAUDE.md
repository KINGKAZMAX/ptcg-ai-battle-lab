# PTCG AI Battle Challenge — 工作區規則（每個 Claude session 自動載入）

**目標**：Kaggle Simulation 榜 μ 最大化（歷史 pin **1196.1**，Top1 ~1198.4）→ Strategy 前 8。
**Canonical code**：`<WORKSPACE>\kaggle_pokemon`
**Python**：`<WORKSPACE>\.venv\Scripts\python.exe`（3.12，torch 2.6.0+cu124，CUDA OK）

## 開場必讀
`STATE.md` → `STATUS_BOARD.md` → `kaggle_pokemon\AGENTS.md` → `kaggle_pokemon\RULINGS.md` → `DAILY_LOG.md`（尾 60 行）

## 硬規則
1. Kaggle CAP **5 次 / UTC 日**，永不超過。榜只保留**最新 2 次**提交（新提交以 rating 600 進池）。
2. Primary agent = **archaludon**。**永不**自動提交 Dragapult / Alakazam。
3. Ship floors（SSOT = `scripts/director_gate.py`）：arch ≥83 / iono ≥55 / crustle_min ≥89 / dual ≥max(90, rolling baseline)。**不准為了過關而降門檻。**
4. **單槓桿原則**：一次只改一個變數 + A/B 對照。
5. 判定有效必須用 **pooled 多 shard** 樣本（單次 gate seed 噪音 ≈ ±4pp）。mean 差 ≥ 2×stderr 或 ci95 不重疊才算 KEEP。
6. 任何本地退步 → rollback + 記 `recordings/metrics/regression_log.jsonl`。

## 艦隊（多 agent 分工）
`fleet\` 是多 Claude 終端艦隊。開啟：
```powershell
powershell -NoExit -ExecutionPolicy Bypass -File <WORKSPACE>\fleet\Launch-Fleet.ps1 -Watch
```
車道與寫檔權限見 `fleet\roles\_CONTRACT.md`。平行評估一律用：
```powershell
<WORKSPACE>\fleet\Shard-Gate.ps1 -Role <role> -Script scripts\gate_archaludon.py -Games 50 -Suite meta_fast -Label <exp>
```

## 目前瓶頸（2026-07-31）
- **Iono ~52% 天花板**（規則 lever 已窮盡；需要學習型策略 / oversample 訓練）← #1
- Crustle `min(flg,majkel)` 在 89 上下震盪（變異問題）
- Arch overall 77–83.8 震盪
- live μ 648/699 遠低於 pin 1196.1 → 池中 agent 可能弱於已驗證的 R7 spine
