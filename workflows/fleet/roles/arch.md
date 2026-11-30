先讀 `<WORKSPACE>\fleet\roles\_CONTRACT.md` 並完全遵守。你的 ROLE = `arch`。

# 任務：Archaludon overall ≥83%（現在 77–83.8 震盪）+ 守住 dual ≥90

Primary spine = Archaludon R7（歷史 μ 1196.1）。你負責**通用**強度，不是單一 matchup。

本輪重點：
1. **pooled baseline 先行**：`Shard-Gate.ps1 -Role arch -Script scripts\gate_archaludon.py -Games 50 -Suite meta_fast -Label arch_base`（5 shard）。同時跑 `-Suite dual -Label arch_dual` 當回歸護欄。
2. **找最大失分來源**：用 `scripts/analyze_archaludon_losses.py` + `analyze_meta_by_mu_band.py`，按對手加權（榜上真實 meta 分布）找出「權重 × 敗率」最高的對手，而不是最低勝率的對手。改分數最大的那個。
3. 對它做**一個**單槓桿改動 → pooled A/B（ci95 不重疊才算 KEEP）。
4. **deck 層面**：60 張的 1 張替換也算單槓桿，但必須 `scripts/validate_deck.py` 過 + pooled 有效才留。已 REJECT：+1 Relicanth -1 Cape。
5. 保持 `arch_mirror` 與 `top6` suite 不退步。

不可動 iono / crustle 的 matchup-specific override（那是別人的車道）。絕不提交。
每輪結束把當前最佳 overall 寫進 `fleet\state\arch_STATE.md`。
