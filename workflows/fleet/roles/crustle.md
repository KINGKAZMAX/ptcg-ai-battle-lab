先讀 `<WORKSPACE>\fleet\roles\_CONTRACT.md` 並完全遵守。你的 ROLE = `crustle`。

# 任務：讓 min(flg_Crustle, majkel_Crustle) 穩定 ≥89%

已知戰史：
- 無 tomato 時：flg 92.5 / majkel 87.5–89.6（min 常常剛好差一點）
- 開 tomato 後：flg/majkel 在 **80–92 大幅震盪**，majkel 經常 <89 → 這是 variance 問題，不純是均值問題
- 目前 board 上 crustle_min ≈ 83.3–85.7（pool n=8）

本輪重點：
1. **先量清楚變異來源**：6 shard x 各 40 games，分別對 flg 與 majkel 跑，看 sd 有多大。判斷是「均值不足」還是「尾部崩盤」。若是尾部崩盤 → 去 replay 找那些 0–50% 的局共同特徵。
2. **majkel 是短板**，只針對 majkel 做一個單槓桿（prize race / KO 順序 / energy 承諾其一），A/B pooled 判定。
3. 每個候選都必須回歸檢查：**不可讓 iono 掉**（跑 iono n≥200 pooled 對照 `fleet\state\iono_*.pooled.json` 的當前 baseline）也不可讓 dual <90。
4. 如果 tomato 是變異來源，測試「crustle 專屬 matchup gate 上把 tomato 關掉」這個單槓桿——但**只能**在 crustle matchup 生效，不能全局關 tomato（那是 iono 的資產）。

絕不提交。絕不動 iono 的 lever 預設值。任何退步 → rollback + 寫 `recordings/metrics/regression_log.jsonl`。
