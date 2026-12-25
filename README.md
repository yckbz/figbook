# figbook

A skill for coding agents that keeps research figures traceable. Every figure you keep can say where its data came from and how the numbers were computed, and can be redrawn.

You draw as usual and decide which figures to keep; the agent does the bookkeeping.

| You say | You get |
|---|---|
| anything about drawing a figure | picture, script and data in a draft folder, away from the kept figures |
| "Keep this one, it is Fig 2b" | a figure folder with README, script and plot data, redrawn once to prove that it works, saved as a version |
| "Try other colours for 2b" … "use this" | the figure updated, the old version still there |
| "Put the previous 2b back" | its picture, script and data together |
| "Export the submission package" | pictures by figure number, Source Data in Excel, runnable code, a table of origins |

## Install

Needs Python 3.9 or newer and git, nothing else. Link this folder into your skills:

```bash
ln -s /path/to/figbook ~/.claude/skills/figbook
```

Update with `git pull`, remove by deleting the link. Your figures do not depend on the skill: they are ordinary folders.

## What it adds to a project

```
figures.txt              figure numbers, one line per picture
figures/<name>/          kept figures (or wherever your project keeps them)
  README.md  plot.py  points.csv  <name>.pdf  <name>.png
fig-draft/               drafts; delete it whenever you like
fig-export/<date>/       submission packages
.fighistory/             saved versions, independent of your own git repository
```

A figure README holds only origin and method:

```
- Figure: survival
- Raw data: hpc1:/data/tcga/clin_2024.h5, table "patients"
- Extraction: extract.py, run on the server
- Plot data: survival.csv
- Method: patients with < 30 days of follow-up removed (512 → 487)
  n = patients; band = 95% confidence interval (Greenwood)
- Redraw: python plot.py
```

The labels can be Chinese as well (图、原始数据、模型、提取、绘图数据、口径、环境、重画). Existing folders stay in place: add these lines to their README and save them once.

## Commands

The agent runs these for you, but they work by hand too, from the top folder of the project:

```bash
python3 fig.py save fig-draft/survival --to figures/survival -m "new colours"
python3 fig.py save data/fes data/parity          # existing folders, where they are
python3 fig.py old "Fig 2b"                       # list versions
python3 fig.py old "Fig 2b" 3                     # fetch version 3 as a draft
python3 fig.py export
```

`save` and `export` run the redraw command from each README, so use them only on figure folders you trust.

## What it cannot tell you

- Whether the method in a README is right. Read that line when you keep a figure.
- Whether a new version of your plotting software draws a kept figure well. Such figures keep the picture you approved, with a note; to renew one, run its script in a draft and keep that.
- Whether numbers were typed into the plotting script instead of coming from the plot data.
- Whether raw data on a server changed or disappeared. Only the path is recorded.
- Whether every internal path is hidden. Absolute paths and the server names in front of them are replaced, but not a path that a script glues together from pieces, a Windows network path (`\\server\share`) or a name on its own. Exporting lists the server and account names it recognises, but it cannot know all of them: search the package for yours before you submit it.

## Development

```bash
python3 -m unittest discover -s tests -t .
```

[docs/design.md](docs/design.md) explains the design and what was left out on purpose.

| Module | Job |
|---|---|
| `record.py` | read figure READMEs |
| `numbering.py` | read `figures.txt` |
| `redraw.py` | check a figure by redrawing it |
| `save.py`, `history.py` | keep figures and their versions |
| `export.py`, `tables.py`, `xlsx.py` | build the submission package |
| `privacy.py`, `names.py` | hide paths, point out names of servers and accounts |
| `png.py` | compare pictures |
| `project.py`, `textfile.py` | find the project, read text in any usual encoding |
| `cli.py` | the command line |

To support another data format, add a reader to `_READERS` in `tables.py`. To add a README field, add it to `FIELDS` in `record.py`.
