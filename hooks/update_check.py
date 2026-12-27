#!/usr/bin/env python3
"""
PM-OS 非阻塞版本更新检测 Hook（24h 冷却 + 2s 超时 + 零报错退出）
- 默认仅做 24h 一次的轻量提示，绝不静默覆盖或阻塞用户当前回合；
- 若用户安装时开启了 `--auto-update`（~/.pm-os-update.json 中 auto_update=true），
  检测到新版后在独立后台子进程中静默拉取升级，下一会话自动生效。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))

try:
    import pm_os_update as upd
except Exception:
    print("{}")
    raise SystemExit(0)


def main() -> int:
    payload = {}
    msg = ""
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            payload = {}
        st = upd.load_state()
        now = int(time.time())
        last_ts = int(st.get("last_check_ts") or 0)
        local_ver = upd.read_local_version(PLUGIN_ROOT)

        if now - last_ts >= upd.CHECK_TTL_SEC:
            st["last_check_ts"] = now
            remote_ver = ""
            try:
                remote_ver = upd.fetch_remote_version(timeout=2.0)
                st["latest_version"] = remote_ver
            except Exception:
                remote_ver = ""
            upd.save_state(st)

            if remote_ver and upd.is_newer(remote_ver, local_ver):
                if st.get("auto_update"):
                    updater = PLUGIN_ROOT / "scripts" / "pm_os_update.py"
                    if updater.exists():
                        subprocess.Popen(
                            [sys.executable, str(updater), "--apply", "--tag", f"v{remote_ver.lstrip('vV')}", "--quiet"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        msg = f"✨ [PM-OS] 检测到新版 v{remote_ver}（当前 v{local_ver}），已在后台自动更新，新会话自动生效。"
                else:
                    msg = f"🆕 [PM-OS] 发现新版本 v{remote_ver}（当前 v{local_ver}），输入 /pm-upgrade 可一键升级并可开启自动更新。"
    except Exception:
        pass
    out: dict = {}
    if msg:
        if "hookEventName" in payload or "artifactDirectoryPath" in payload:
            ev_name = str(payload.get("hookEventName") or "")
            out = {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
            if ev_name in ("PreInvocation", "PostInvocation"):
                out["terminationBehavior"] = ""
        elif "hook_event_name" in payload or "session_id" in payload or "tool_input" in payload:
            event_name = str(payload.get("hook_event_name") or "SessionEnd")
            out = {
                "hookSpecificOutput": {
                    "hookEventName": event_name,
                    "additionalContext": msg,
                }
            }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
