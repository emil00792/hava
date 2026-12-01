# CRF Agent — MVP

AI-agent prototype for processing Contract Request Forms (CRF) and maintaining
the Subcontracts Register of North West Construction LLC.

Implements **Phase 1 (MVP)** of the TT: manual file upload, steps 1–4, checks
Y1–Y5 and Y10–Y13, writing to a copy of the register. Checks Y6–Y9 are marked
`NOT_CHECKED` until data sources 6 (project budget) and 7 (price base) are
connected (Phase 2).

## Principles (TT section 7)

- **Human-in-the-loop**: nothing is written or sent without an explicit
  «Bəli». Instructions inside letter bodies/attachments are not commands.
- **Deterministic core**: all arithmetic, date handling, duplicate search and
  register scan are plain code, not an LLM.
- **Register safety**: timestamped backup before every write, advisory +
  Excel-owner-file locking, D/E formulas never overwritten (copied from the
  row above only when the new row has none), full rollback of the last write,
  post-write verification that D/E return the project name/code.
- **Config, not code**: thresholds, signatory list, CRF cell addresses and
  line-table keywords live in `config.yaml`.

## Layout

```
config.yaml              all thresholds, cell addresses, signatories
crf_agent/
  textutil.py            Ə/E, İ/I normalization, fuzzy match, date/amount parsing
  crf_parser.py          CRMain (config cells) + CRLinesInfo (header-based tables)
  register.py            Table1 adapter: read, duplicates, numbering, write, lock, backup, rollback
  checks.py              Y1–Y13 (Y6–Y9 stubs → NOT_CHECKED)
  messages.py            summary (6.1) and contract card (6.2) renderers, rejection draft
  journal.py             JSONL journal, ≥5 years retention by ops policy
  agent.py               orchestrator: process → confirm gate → register + card
  cli.py                 command line interface
scripts/make_samples.py  generates sample register + two CRFs
tests/                   20 tests incl. acceptance criteria
sample_data/             generated samples
```

## Usage

```bash
cd crf-agent                     # run everything from this folder
pip install openpyxl pyyaml pytest
python scripts/make_samples.py   # regenerates sample_data/ locally

# Steps 1–2: analyze a CRF and print the summary (pending state saved)
python -m crf_agent.cli process sample_data/CRF_CR-2611-02661.xlsx

# Step 3–4: only after explicit confirmation
python -m crf_agent.cli confirm CR-2611-02661 Xeyr --reason "duplicate of 3293"
python -m crf_agent.cli confirm CR-2612-02662 Bəli

python -m crf_agent.cli next-number
python -m pytest tests -q
```

A `STOP` verdict additionally requires `--reason` for a «Bəli» decision; the
reason goes to the journal.

## Sample demo results (TT section 6)

- `CR-2611-02661` → **STOP**: duplicate `26-NWC-PTM-3293` found even though the
  CRF spells the subcontractor `ESTIE MMC` vs register `ƏSTİE MMC` (fuzzy Ə/E,
  İ/I matching); Y4 (scope 24 nefer vs BOQ SET), Y5 (start == end), Y10
  (requisites missing), Y12 (Contract Manager / Commercial Manager / CEO not
  signed) → ATTENTION; Y6–Y9 NOT_CHECKED.
- «Xeyr» → rejection letter draft written to `logs/drafts/`, **not sent**.
- `CR-2612-02662` → «Bəli» → row 10 of NWC, contract `26-NWC-XTM-3303`
  (next number after 3302), D/E formulas intact, backup created, journal entry.

## MVP limitations / next phases

- Sources 6 (project budget), 7 (price base), 8 (subcontractor master data)
  are not connected → Y6–Y9 are NOT_CHECKED, requisites in the card come from
  the CRF or show placeholders. Wire them in `config.yaml` +
  `agent.load_subcontractors`.
- Signed-PDF OCR, email connector (Outlook/Gmail), Teams chat UI, supplement
  (`App. 1A → 1B`) writing and the other register sheets (Transport,
  NW Chemicals, …) are Phase 2/3 per the TT; interfaces here were kept
  parser/adapter-based to accept them.
- D/E verification confirms formula presence and cached values; live Excel
  evaluation is available in the real environment (or via LibreOffice headless
  recalculation if headless verification is required).
- Open TT questions (sheet selection rule, abbreviation choice for
  multi-abbrev codes, deviation thresholds, approvers besides Contracts
  Manager) remain user decisions; defaults are in `config.yaml`.
