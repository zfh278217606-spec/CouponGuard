# CouponGuard — Free-Prototyping Process-Risk Checker

#嘉立创EDA AI生态热身赛

> **English summary only. The Chinese [README.md](README.md) is the
> authoritative version** — if anything here disagrees with it, the
> Chinese text wins. Issue templates and reports are in Chinese.

CouponGuard checks, *before* you order, whether a PCB design will
void a JLCPCB free-prototyping coupon or cost extra: board outline
over 100×100 mm or narrower/shorter than 1 cm on either side,
layers beyond 6 (FR-4), solder mask that is not green on 1/4/6-layer
boards (2-layer boards accept any colour), board thickness outside
0.8–1.6 mm (4/6-layer boards must be 1.6 mm), impedance control
(not supported by free prototyping; declared via `impedance`),
conditional ENIG fee eligibility (actual settlement unknown),
ENIG area above 20% of the board
(`enig_area_ratio`) or single-sided ENIG, pin
pitch, BGA pitch and tiny packages that economy SMT rejects (not proof of
via-in-pad/HDI or PCB coupon invalidation), and similar traps
that otherwise only surface on the order page. It emits a
red/yellow/green/grey report in Chinese: 🔴 known service/process/coupon or circuit restriction,
🟡 extra cost or review needed, 🟢 within checked limits, ⚪ unknown — data that cannot
be extracted is reported as "to confirm", never as a false green.

## What it does

- Parses JLC EDA (EasyEDA Pro) projects offline: legacy `.eprj3`
  folder projects, `.epru` array-record documents and `.epro`
  ZIP packages (read-only, no extraction to disk, path-traversal
  members rejected). Pure Python standard library, zero
  dependencies (Python 3.11+ for `tomllib`).
- Coupon/process rules externalised in `rules.toml` (12 rules:
  thresholds, wording, coupon impact; 11 verified against official
  JLC pages on 2026-12-31 — free-prototyping scope: board size
  ≤100 mm, size ≥1 cm, layers 1–6, thickness 0.8–1.6 mm with
  1.6 mm only for 4/6 layers, mask colours, no impedance control,
  ENIG area ≤20% / no single-sided ENIG; via-in-pad free and
  standard on 6+ layers but a charged service on 2/4 layers
  (suspended 2026-12-22); economy SMT: BGA pitch <0.5 mm, pin
  pitch <0.4 mm, packages below 0402 — and the rest marked
  "to verify" — with conflict resolution and grey degradation
  on corrupt rule files.
- Optional checks via `--checks`: ERC (I2C address conflicts,
  pull-ups, power shorts, floating pins), static power checks
  (IPC-2221 trace width, voltage drop, decoupling distance),
  DFM geometry, routing quality (acute angles, stubs, necking),
  plus an official-DRC aggregation bridge (`--official-drc-json`)
  that recursively flattens the nested DRC result tree.
- Order options that are not in the project file (solder-mask
  colour, surface finish, layers, thickness) are explicit inputs
  (`--solder-mask`, `--order-config`, …) with provenance in the
  report; missing values stay grey, never guessed.
- Via-in-pad geometric detection from pad/via coordinates
  (spatial-grid pairing), HTML report (`--html`), SMT
  admission/billing (`--bill`, unknown prices stay unknown),
  and a stdlib MCP server (`mcp_server.py`, path allow-list).

## Quick start

```bash
git clone https://github.com/zfh278217606-spec/CouponGuard.git
cd CouponGuard
python3 couponguard.py examples/normal.json     # all green, exit 0
python3 couponguard.py examples/bga-trap.json   # 0.4mm BGA trap, exit 1
python3 couponguard.py project.epro --solder-mask black \
    --surface-finish OSP --layers 2 --board-thickness 1.6
python3 -m unittest discover -s tests           # full test suite
```

Exit codes: `0` all green or yellow only, `1` red present,
`2` input/rule-file error, `3` no red but grey present
(CI must not treat grey as pass).

## Honest limitations

- Unofficial personal contest entry, not affiliated with JLC;
  it does not replace the official DRC or order-page review.
- DFM thresholds, SMT/ENIG prices and I2C address tables are
  marked "to verify" until checked against official pages or
  datasheets; unverified items report grey instead of invented
  numbers.
- Real-project validation is partial (desktop V4.1.140 evidence:
  `.epru` records, `.epro` layout, nested DRC tree); pad/line/
  via/net field layout and full-project re-runs are still being
  confirmed. Repository fixtures are synthetic and labelled so.
- Benchmark numbers are from synthetic mutation samples and do
  not claim real-project detection rates.

See the Chinese [README.md](README.md) for usage, the acceptance
table, and per-version notes, and [docs/FAQ.md](docs/FAQ.md) for
the user guide.
