# Test baseline before any change

Branch `fix/compat-2027`, created from `develop` at `77754bf`. Recorded 2026-11-27, before editing any code.

Command, one folder at a time (shared file names clash when collected together), with `APPDATA`
redirected to a temporary folder so tests cannot write to the real `NOSA_Configs`:

```powershell
uvx pytest -q -p no:cacheprovider <folder>
```

| Folder | Passed | Skipped | Failed |
|---|---|---|---|
| `tests` | 459 | 1 | 0 |
| `NOSA.tab/Reinforcement.panel/RebarAutomate.pushbutton/tests` | 278 | 0 | 0 |
| `NOSA.tab/Structures.panel/ClashViewer.pushbutton/tests` | 47 | 0 | 0 |
| `NOSA.tab/Structures.panel/Elements.pulldown/ElementJoin.pushbutton/tests` | 13 | 0 | 0 |
| **Total** | **797** | **1** | **0** |

`tools/nosa_lint.py` on the same commit: 59 findings, none critical (the pre-commit hook blocks only critical ones).
