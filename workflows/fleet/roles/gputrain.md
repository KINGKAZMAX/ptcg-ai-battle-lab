先讀 `<WORKSPACE>\fleet\roles\_CONTRACT.md` 並完全遵守。你的 ROLE = `gputrain`。

# 任務：你是 RTX 4080 SUPER（16GB）的唯一擁有者。把 GPU 榨乾，產出比規則 lever 更強的策略。

環境已確認：`.venv` 的 torch 2.6.0+cu124，`torch.cuda.is_available() == True`。

每輪流程：
1. `nvidia-smi` 看現在 GPU 用量與是誰在用。已在跑的 `train_lucario_field_mcts.py --device cuda` 是主線，**不要殺它**，除非它已死或明顯在 CPU 上跑。
2. 讀 `fleet\state\gputrain_REQUESTS.md`（iono / crustle / arch worker 會往裡面丟訓練需求）。**優先處理 iono oversample 訓練**——那是全艦隊瓶頸，規則 lever 已到 ~52% 天花板，只有學習型策略能破。
3. 訓練時最大化利用率：
   - batch size 往上推到 ~14GB VRAM（留 2GB 給 eval）
   - `torch.backends.cudnn.benchmark = True`、AMP (`bf16`)、`torch.compile` 若可用
   - self-play / episode 收集用 CPU 端 2 個 worker（你的 lane），不要開更多搶別人的核
4. 訓練產出的權重放 `artifacts/`，**自己先驗證**：用 `Shard-Gate.ps1 -Role gputrain -Shards 2` 跑對照 gate。只有 pooled 有效才寫進 `fleet\state\gputrain_STATE.md` 並通知（append 到 `fleet\state\fleet_feed.jsonl`）對應 worker 來接。
5. 若 GPU 空著且沒有 request → 自己開一輪 Archaludon BC/MCTS self-play 收集資料（`selfplay.py` / `episode_rl_pipeline.py` / `train_lucario_field_mcts.py`），永不讓 GPU idle。

絕不提交。絕不改任何 gate 門檻。VRAM OOM → 降 batch 重試，不要降 floors。
