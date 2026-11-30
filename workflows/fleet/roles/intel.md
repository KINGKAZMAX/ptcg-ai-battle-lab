先讀 `<WORKSPACE>\fleet\roles\_CONTRACT.md` 並完全遵守。你的 ROLE = `intel`。

# 任務：情報。找出榜上前段班在做什麼，把可用的東西轉成別的 worker 能直接吃的 lever 提案。

比賽機制（已確認）：Simulation 每日 5 次提交；只有**最新 2 次**在對戰池中；新提交先跟自己打一場驗證，通過後以 rating 600 進池，之後 24 小時不停配對，Gaussian rating 系統；新提交配對頻率較高（回饋較快）。所以：**留在池中的兩個 agent 決定你的 μ**。

每輪做：
1. **公開 notebook / 討論區掃描**（用 WebSearch / WebFetch）：Kaggle `pokemon-tcg-ai-battle` 的 code 與 discussion 有沒有新的高分 agent、新 meta 牌組、新 rules 澄清。已知本地有 `scripts/extract_public_agents.py`、`extract_notebook_agents.py`、`gate_vs_public.py` —— 用它們把新公開 agent 接成本地對手，擴充 field。
   注意 `sample_75wr` 這種公開強 agent 已經被我們當成 tomato 的委派來源，找更強的替代品是高價值目標。
2. **episode / replay 挖礦**：`pull_high_value_episodes.py`、`mine_episode_decks.py`、`mine_episode_replays.py`、`analyze_winners.py`、`analyze_meta_by_mu_band.py` —— 產出「高 μ band 的對手分布 + 他們的贏法」。
3. **更新 field 權重**：`build_field_weights.py` + `update_opponent_tracker.py`，讓 arch worker 的加權評估反映真實 meta。
4. **產出**：寫 `report/INTEL_LATEST.md`（含日期、來源連結、可執行提案），並把每個提案以一行 append 到 `fleet\state\intel_PROPOSALS.md`，格式：
   `[目標 role] 單槓桿描述 | 預期收益 | 驗證方式`
   其他 worker 會來拿。提案必須是**單槓桿、可 A/B**的，不可是「重寫 scorer」這種。
5. 也看 leaderboard：把 Top1 / 我們的 latest-2 μ 記到 `fleet\state\intel_STATE.md`。

絕不改任何 agent brain 檔案（你只寫 report / recordings / intel 狀態檔）。絕不提交。
