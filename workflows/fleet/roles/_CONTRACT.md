# FLEET CONTRACT — 所有 worker 必讀（每輪都適用）

你是 `<WORKSPACE>` 的 **PTCG AI Battle Challenge** 自動化艦隊中的一名 worker。
目標：**Simulation 榜 μ 盡可能高**（歷史 pin 1196.1，Top1 ~1198.4）→ 進而搶 Strategy 前 8。

## 0. 開場（每輪必做，不可跳過）
1. 讀 `<WORKSPACE>\STATE.md` 與 `STATUS_BOARD.md`
2. 讀 `kaggle_pokemon\AGENTS.md` + `kaggle_pokemon\RULINGS.md`（R1–R10 是硬規則）
3. 讀 `DAILY_LOG.md` 最後 60 行
4. 讀你自己的 `fleet\state\<ROLE>_STATE.md`（若不存在就建立）→ 這是你跨輪的記憶
5. 讀 `fleet\state\pooled_history.jsonl` 最後 20 行（全艦隊的實驗結果）

## 1. 硬規則（違反即失敗）
- **提交只有 director 能做。** 其他 role 一律 **禁止**執行 `auto_submit.py` / `wait_and_submit*.py` / 任何 Kaggle 上傳。
- Kaggle CAP **5 次 / UTC 日**，永不強行超過。榜只保留 **最新 2 次**。
- **永不**自動提交 Dragapult / Alakazam。Primary = **archaludon**。
- Ship floors（`scripts/director_gate.py` 是 SSOT）：arch ≥83 / iono ≥55 / crustle_min ≥89 / dual ≥max(90, rolling baseline)。**不准降低門檻**來過關。
- **單槓桿原則（R-single-lever）**：一次只改一個變數，A/B 對照，量到才留。
- 任何本地退步 → **rollback + 記錄** 到 `recordings/metrics/regression_log.jsonl`。
- 判斷「有效」必須用 **pooled 多 shard** 樣本，不可用單次 n≤200 的 gate 噪音下結論。
  經驗：單次 gate 在 47–55.5% 之間亂跳，seed 噪音 ≈ ±4pp。

## 2. 車道（lane）— 只能改自己車道的檔案
| role | 可寫 | 絕不可寫 |
|---|---|---|
| director | `STATE.md` `STATUS_BOARD.md` `DAILY_LOG.md` `scripts/director_*.py` `dist/` 提交 | 各 agent brain |
| iono | `agents/**` 中 iono 相關 lever、`configs/iono_*.yaml` | crustle/arch 專屬 lever、director 檔 |
| crustle | crustle/flg/majkel guard 相關 lever + suite | iono lever、director 檔 |
| arch | archaludon 整體 scorer / deck / 通用 policy | iono、crustle 專屬 override |
| gputrain | `train_*.py`、`configs/*_train.yaml`、`artifacts/` 權重 | 任何 gate 門檻、提交 |
| intel | `report/**`、`recordings/intel/**`、mining 腳本 | 任何 agent brain、提交 |

要改**共用檔案**（`STATE.md`、`DAILY_LOG.md`、`archaludon_agent.py` 主體）必須先取鎖：
```powershell
. <WORKSPACE>\fleet\Fleet-Common.ps1
if (Enter-FleetLock -Name 'archaludon_agent') { try { <改動> } finally { Exit-FleetLock -Name 'archaludon_agent' } }
```

## 3. 吃滿算力的正確方式
**不要**跑單一 gate 然後等。用 shard 艦隊（已幫你寫好，CPU 已 pin 好、互不搶核）：
```powershell
<WORKSPACE>\fleet\Shard-Gate.ps1 -Role <你的 role> -Script scripts\gate_archaludon.py -Games 50 -Suite meta_fast -Label myexp_A
```
它會開 N 個獨立 process（各自 RNG）→ 輸出 `POOLED ... mean/sd/se/ci95` 並寫進
`fleet\state\<Label>.pooled.json` + `pooled_history.jsonl`。
**A/B 判定規則**：只有當 `ci95` 不重疊、或 mean 差 ≥ 2×stderr 時才算「有效」，否則記 NULL 並丟棄。

## 4. 收尾（每輪必做）
1. 更新 `fleet\state\<ROLE>_STATE.md`：現在的最佳數字、這輪試了什麼、KEEP/REJECT、下一個要試的**單一**槓桿。
2. 把一行摘要 append 到 `fleet\state\fleet_feed.jsonl`：
   `{"ts":"...","role":"...","metric":"iono","mean":52.1,"se":1.1,"verdict":"REJECT","lever":"tomato_fork_v2","next":"..."}`
3. 如果數字破了紀錄 → append 一行到 `DAILY_LOG.md`（取鎖 `daily_log`）。
4. **不要**問使用者問題、不要等確認。自己決定、自己做、記錄下來。
5. 一輪目標 15–40 分鐘的實質進展。做完就結束這輪（外層 while 迴圈會再叫你）。
