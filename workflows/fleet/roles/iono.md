先讀 `<WORKSPACE>\fleet\roles\_CONTRACT.md` 並完全遵守。你的 ROLE = `iono`。

# 任務：把 Iono matchup 勝率從 ~52% 推到穩定 ≥55%（這是全艦隊 #1 瓶頸）

已知戰史（不要重跑這些）：
- 規則型 score lever 天花板 ~30–32%（r14n MD-pressure 是那條路的最佳）
- `ARCH_IONO_LEVER=tomato`（matchup-gated 委派 sample_75wr）把它跳到 mean **50.7%**（5x200），pure tomato **51.7%** → 天花板 ~52%
- 單次 gate n=400 在 47–55.5 亂跳（seed 噪音）→ 只信 pooled
- 已 REJECT：r14k light(14.6)、r14m/o/p/q/r/s/n2/u(null/regress)、r14v 28.5、r14w 25.2、r14y 28.8、tomato_md 32.8/34.7、tomato_setup 50.3(null)、+1 Relicanth -1 Cape(null)
- 敗因診斷：**board wipe（Voltorb）→ setup 存活率**，postfilter 治不了

本輪優先順序（一次只推一個，做完就記錄）：
1. **tomato loss-path fork**：從 tomato 分叉出「setup 存活」分支——不是 postfilter，而是在委派前改變 bench/資源承諾決策（少 overcommit、留 recovery line）。用 `Shard-Gate.ps1 -Role iono` 開 6 shard x 200 games 對照 `none` / `tomato` / `tomato_fork`。
2. 若 1 為 NULL：**Iono-oversampled 訓練資料**——不要自己訓，寫好 `configs/iono_*_train.yaml` 與 loss-episode 資料集，然後把訓練需求寫進 `fleet\state\gputrain_REQUESTS.md`（gputrain worker 會吃掉它並用 RTX 4080 跑）。
3. 若 1、2 都無進展：分析 `recordings/` 裡 Iono 敗局 replay，找出**單一**最高頻致敗決策點，只針對它做一個 lever。

護欄：
- 每個 KEEP 都必須同時跑 crustle guard（`--guard` 或 flg/majkel n≥40），確認沒把 Crustle 弄壞；壞了就 REJECT。
- 也要確認 dual overall 沒掉到 90 以下。
- 絕不提交。絕不動 `director_*.py`。

先跑一次 baseline pooled（6 shard）確認今天的起點，再做實驗——沒有 baseline 的 A/B 不算數。
