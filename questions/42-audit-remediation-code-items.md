```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "-m",
          "ruff",
          "check",
          "."
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/trust.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/doctor.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_world.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_facts_replay.py",
          "--selftest"
        ]
      }
    ],
    "on_zero": "all remediation code items pass lint and selftests",
    "on_nonzero": "Q42 incomplete or regression"
  }
}
```

# 42: 整改清单非 README 代码与 CI 项落地（R-01 / R-08 / R-09 / R-10 / R-11）

**What to build:** 在暂不重写 `README*.md` 的前提下，先完成整改清单中的代码、门禁与 CI 项：
1. **R-01（外部密钥闭环脚手架）**：在 `zreflect/trust.py` 提供本机 Ed25519 密钥生成/轮换入口（如 `--keygen`），输出公钥写入 `/etc/einfacht-approver/signing_pub.pem` 或替换 `PINNED_APPROVER_PUB` + `--reseal` 的 3 步闭环指引。
2. **R-08（防已审批 `cmd` 静默漂移）**：在 `zreflect/check_facts_replay.py`（及/或 `Einfacht-approve-individual` 审入检查）对台账/规则中无保护裸管道 `|`（未带 `pipefail` 或路径先验如 `test -f`/`test -d`/`test -e`）给出明确拒批/告警，避免文件移动后静默产出 `0`。
3. **R-09（运行时真相补强）**：为 `zreflect/doctor.py` / `zreflect/check_world.py` 增加可选探针模式，区分 `unknown` / `inferred` / `pending` / `failed`。
4. **R-10（`--upgrade` 原子升级与回滚）**：改造 `zreflect/trust.py` `_run_upgrade` 为临时目录 staging + 备份回滚，并在 `--selftest` 中模拟中途中断（`KeyboardInterrupt` / 异常）验证工作区不残留半拉子 `zreflect/`。
5. **R-11（Python 3.11+ 门槛复核）**：复核 `zreflect/` 是否存在 Python 3.13 独有特性；若无强依赖，将 `ruff.toml` `target-version` 与 `.github/workflows/gates.yml` 矩阵下探至 `["3.11", "3.12", "3.13"]` 并实测通过。

> 注：R-02、R-03、R-04（Repo Description/Topics 与外发）、R-05（MPL-2.0 说明）、R-06（`secrets.json` 消歧）、R-07（门禁准入线文档）随后续 README 重写一并处理。

**Blocked by:** None
