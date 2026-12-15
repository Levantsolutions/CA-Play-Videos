[readme.md](https://github.com/user-attachments/files/36355661/readme.md)
# CA-Play-Videos# Clean Arcade Gameplay Vault (121 Games x 2 Takes)

Automated Playwright + FFmpeg bot that discovers all 121 games on `https://cleanarcade.com`, plays each game twice (Take 1 in Arabic, Take 2 in English by default), and saves `1080x1920` (9:16) H.264 MP4 clips directly into `videos/<game-slug>/` in this repository.

## Quick Setup (Public GitHub Repo, $0)

1. Create a new **public** GitHub repository (for example, `cleanarcade-gameplay-vault`).
2. Add these files to the repo:
   - `record_all_games.py` in the repository root
   - `record-all-games.yml` inside `.github/workflows/record-all-games.yml`
   - `README.md` in the repository root (optional)
3. Go to **Settings > Actions > General > Workflow permissions**, select **Read and write permissions**, and click **Save**.
4. Open the **Actions** tab, select **Record All 121 Clean Arcade Games (2 Takes Each)**, and click **Run workflow**:
   - **Quick test first:** Enter `ca-studio-global-cup,dream-room-makeover` in `game_filter` to verify 2 games in ~2 minutes.
   - **Full 121-game sweep:** Leave `game_filter` blank. Ten parallel runners will record all 121 games x 2 takes (~20 to 25 minutes total) and commit every MP4 plus `videos/catalog.json` back into the repo.

## Output Structure

```text
videos/
  catalog.json
  ca-studio-global-cup/
    ca-studio-global-cup_take1.mp4
    ca-studio-global-cup_take2.mp4
    meta.json
  dream-room-makeover/
    dream-room-makeover_take1.mp4
    dream-room-makeover_take2.mp4
    meta.json
  ...
```

## Resuming and Updating

- The bot automatically skips any game take that already exists, so if you add new games to `cleanarcade.com` later or a single game fails, just click **Run workflow** again and it only records what is missing.
- Check **force_rerecord** only if you want to overwrite existing clips.
