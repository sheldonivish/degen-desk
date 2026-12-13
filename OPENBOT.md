# Running Degen Desk on OpenBot (or any OpenClaw-style agent)

OpenBot here means an open-source agent runtime that reads markdown skills and an instruction file, runs shell and
Python, and can schedule prompts on a cron. `<openbot>` below stands for its CLI.

1. **Clone**: `git clone https://github.com/sheldonivish/degen-desk.git && cd degen-desk`
2. **Python**: `python3 -m venv .venv && . .venv/bin/activate && pip install requests numpy pandas matplotlib pillow websockets`
   (add `paramiko` for VPS sync, the Lighter SDK for `lighter.py` / `calls/` / `autopilot/`).
3. **Desk skills**: `SKILLS_DIR=<openbot skills dir> DD_SRC=$PWD bash install-desk-skills.sh` (12 skills, including
   btc-gold-setup-calls with COURSE_METHOD.md and RULES.md).
4. **Clawd pack (optional)**: `SKILLS_DIR=<openbot skills dir> bash install-skills.sh`. It verifies pinned SHA256s and falls
   back to the vendored manifests in `clawd/plugin-fallback/`; set `CLAWD_ALLOW_UPSTREAM_CHANGE=1` only after checking a
   changed upstream bundle yourself.
5. **Trenches tools**: `TARGET=<dir> bash install.sh`, then add X list ids to `lists.txt`.
6. **Telegram**: set `TELEGRAM_BOT_TOKEN` in OpenBot's secret store, copy `telegram/config.example.json` to
   `config.json` with your group ids, test with `python3 telegram/tg.py whoami` and `chats`.
7. **Agent instructions**: start from `skills/degen-desk-getting-started/SKILL.md` and `skills/degen-desk-skill-map/SKILL.md`;
   the call procedure is `course/STRATEGY_PLAYBOOK.md`, the rulebook `course/METHODOLOGY.md`.
8. **Schedules** (Asia/Dubai by default, `DD_TZ` to change): call tracker every 30 min (`26,56 * * * *`), trenches report
   hourly (`16 8-23 * * *`), weekly scorecard (`47 20 * * 0`). Use OpenBot's scheduler, or system cron:
   `CRON_TZ=Asia/Dubai` then `26,56 * * * * cd ~/degen-desk && <openbot> run --prompt-file <your prompt>.md`.

Secrets (Telegram token, exchange keys) stay in OpenBot's secret store or chmod-600 env files, never in the repo. Live
trading only with the owner's explicit yes; everything defaults to dry-run / practice. Not financial advice.
