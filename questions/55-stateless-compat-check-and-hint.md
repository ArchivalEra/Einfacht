# 55: 无历史现态对比的 `--check-upgrade` 兼容性检查与 Hint 输出

**What to build:** 在 `zreflect/trust.py` 中新增无升级历史依赖的现态比对函数 `compat_report(src, dst)` 与 CLI 子命令 `--check-upgrade <src>`：即时比对「当前消费仓 `dst`（`zreflect/check_*.py`、`knobs.json`、`ANCHORS.json["off_gates"]`、当前 `upstream_repo`/`suite_seq`）」与「目标源 `src`」，输出结构化变更方向（`upgrade` / `downgrade` / `switch`）、新增 gate/knob 与目标版已不再包含的 `retired_gates` / `retired_knobs` / `stale_off_gates` Hint，零历史表开销。

**Blocked by:** None

**Status:** ready-for-agent

**Settling:** python3 -c "import sys; sys.path.insert(0,'zreflect'); import trust; sys.exit(0 if callable(getattr(trust, 'compat_report', None)) else 1)" -- rc=0 => stateless compat_report and --check-upgrade hint inspector are available; rc!=0 => upgrade compatibility hints not yet implemented
