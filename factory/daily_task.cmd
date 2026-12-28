@echo off
rem Daily automation for the three channels: chess -> science -> biography.
rem Task Scheduler runs this; it only ever publishes from its own machine.
rem
rem GitHub Actions runs the very same pipeline (daily-3channels at
rem 00:30/02:30 Tehran, daily-chess at 11:00) independently of this PC, and
rem both sides sync their state through git: this script pulls before it
rem picks and pushes after it publishes.  A shut-down PC therefore never
rem stops the channels, and a failed GitHub run is caught by the next
rem local pass (the cursor only moves after a verified upload).
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d C:\Users\USER\Desktop\chess-repo

rem --- sync with GitHub first (best effort: the remote may be down) ---
git pull --rebase --autostash origin main >> "factory\state\logs\task.log" 2>&1
if errorlevel 1 git rebase --abort >> "factory\state\logs\task.log" 2>&1

cd /d C:\Users\USER\Desktop\chess-repo\factory
rem every mass-bank long needs its Short before the cursor reaches it
python gen_mass_shorts.py >> "C:\Users\USER\Desktop\chess-repo\factory\state\logs\task.log" 2>&1
python daily_local.py >> "C:\Users\USER\Desktop\chess-repo\factory\state\logs\task.log" 2>&1
rem Drip new thumbnails onto the chess channel (quota-limited, remembers done).
python _set_thumbs.py 2 >> "C:\Users\USER\Desktop\chess-repo\factory\state\logs\task.log" 2>&1

rem --- publish this machine's state so the GitHub runs see the same cursor
rem (best effort; a rejected push is retried by the next run's pull) ---
cd /d C:\Users\USER\Desktop\chess-repo
git add factory/state >> "factory\state\logs\task.log" 2>&1
git diff --cached --quiet || git commit -m "state: local run %DATE% %TIME%" >> "factory\state\logs\task.log" 2>&1
git push origin main >> "factory\state\logs\task.log" 2>&1
