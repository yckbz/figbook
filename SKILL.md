---
name: figbook
description: Keeps research figures traceable and reproducible. Figures are drawn as drafts; the ones the user keeps get a folder with script, plot data, a short README on origin and method, and saved versions; numbered figures export as a submission package with Source Data. Use whenever drawing or revising a figure for a research project or paper, together with nature-figure or any other plotting skill (this one decides where files go, not how a figure looks), and when the user keeps a figure, gives it a figure number, wants an old version back, registers existing figures, asks where a figure came from, or exports figures, Source Data or code. 画图、改图、科研绘图、留下这张图、就用这个、放到 Fig 2b、换回上一版、登记已有的图、这张图怎么来的、数据口径、导出投稿包。
---

# figbook

Every figure the user keeps must be redrawable from its own folder, and its README must say where the data came from and how the numbers were computed. Follow these conventions quietly: do not explain them or ask about them while the user is just exploring data.

The tool is `python3 "${CLAUDE_SKILL_DIR}/fig.py"`, written `fig.py` below. Run it from the top folder of the project, the one that holds `figures.txt` or the figure folders. It needs only Python 3.9+ and git. This page is all you need to use it: do not read the source or work out beforehand whether `save` will accept a figure. Just run it; when `save` or `export` fails, it says what to fix and leaves the figure folders as they were.

## Drawing and revising

- Work in `fig-draft/<name>/`, with the plotting script saved as a file there. Always save a PNG next to the PDF or SVG; it is what gets compared later.
- To revise a kept figure, copy its folder to `fig-draft/<name>/` and change the copy. If a draft of that name is left from an earlier revision, neither continue in it nor overwrite it, but use a new name: it may hold a state that the user has rejected since. Never edit a kept figure folder directly.
- To compare alternatives, give each its own name, because the user may go back to an earlier one.
- Nothing else is needed at this stage: no README, no tidying.

## Keeping a figure

Only when the user says so ("keep this one", "留下", "就用这个"). In the draft folder:

1. Split the work into two scripts if one does both: extraction (raw data → plot data, may need a server) and plotting (reads only files in this folder). Save the plot data as `.csv` with the column names in the first row, or as `.dat` with the column names and nothing else in the comment line right above the data (`# x y` or `# columns: x y`). Write the names in one of these places only, never in both. Fix random seeds, or store the jittered or embedded coordinates in the plot data. If you change a script here, first copy every PNG that the user approved into `approved/` in the draft folder, and compare the new ones with them afterwards: `save` cannot notice a difference, because it only knows the new ones. If you can see a difference and cannot correct it, do not save yet: show the user both pictures and ask which one to keep.
2. Write `README.md` as described below.
3. Run `fig.py save fig-draft/<name> --to <figure folder> -m "<what is new>"`. `--to` is the folder of this one figure, not its parent. Use the place where the project already keeps figures, otherwise `figures/<name>`. Folder names carry no figure numbers.
4. If the user gave a figure number, set its line in `figures.txt`, but only once `save` has worked: until then the number must keep pointing at the old picture. There is no need to save again afterwards.
5. Tell the user in a sentence what was saved, and read out the Method line, because nobody but the user can tell whether it is right. Name first what you decided yourself, such as a bin width, a filter or what n counts.

`save` redraws the figure in an empty folder from the listed files alone and compares the result. Nothing is written to the figure folder unless that works. When it does not:

- **Redraw failed**: follow the hint. Usually a file is missing under "Plot data", or the script reads something outside the folder; copy the needed numbers into the plot data.
- **The picture differs**: show the user both files named in the message and ask which one is right. Do not decide this yourself. If the message names a change of software, say that it alters every picture a little but may not be the only reason. If it is the redrawn one, run the script in the draft folder and save again.

## README

One block per plotting script. Only origin and method: no results, interpretation or styling notes. The labels may also be Chinese: 图、原始数据、模型、提取、绘图数据、口径、环境、重画.

```
- Figure: survival
- Raw data: hpc1:/data/tcga/clin_2024.h5, table "patients"
- Extraction: extract.py, run on the server
- Plot data: survival.csv
- Method: patients with < 30 days of follow-up removed (512 → 487)
  n = patients; band = 95% confidence interval (Greenwood)
- Redraw: python plot.py
```

- **Figure**: picture names without suffix; several if one script draws several.
- **Raw data**: machine and full path, as `hpc1:/data/...`; exports hide both. Elsewhere in the README and in comments write "the server" instead of its name. Never copy raw data into the folder.
- **Plot data**: every file the plotting script reads, helper modules included. Names with spaces or brackets go in backticks.
- **Method**: filters with counts before and after, what n counts, what centre and error bars show, tests, smoothing, normalisation, units. Take this from the code that ran and from the readme or file header that comes with the raw data, not from memory. Write down what those say about how the numbers were made, such as where weights come from or how many seeds were averaged; do not just refer to them, because the server may be out of reach later.
- **Model**: which model or checkpoint each name in the figure stands for, what it was trained on, and whether it is a single model or the mean of several seeds. Leave this line out only if no model is involved.
- **Redraw**: runs inside the folder. If plain `python` lacks the packages, use the full path of the right one. For hand-made figures write `none (assembled in Illustrator)`.
- Optional: **Extraction**, **Environment**.
- Write "unknown" (不清楚) for whatever you cannot establish, and tell the user. Never guess.

## Figure numbers

They live only in `figures.txt` at the top of the project, one line per picture. Renumbering means editing this file and nothing else. Leave the old number behind as a comment, and turn the line of a picture that loses its number into a comment too, because reviewers go on using the old numbers.

```
Fig 2c   = figures/survival/survival    # was Fig 3a
Fig 4c,d = figures/profiles/profiles
SI Fig 9 = figures/parity/parity
# dropped: SI Fig 2 = figures/spread/spread
```

## Other requests

- **An old version**: `fig.py old "Fig 2b"` (or the folder) lists versions, `fig.py old "Fig 2b" 3` puts version 3 into `fig-draft/`. Show it to the user; if they want it back, run the command it prints.
- **Existing figure folders**: leave them where they are. Add the README block at the top of the existing README, keep the rest of the text, then `fig.py save <folder> [<folder> ...]`. Before this first save change only what `save` asks for, so that the history has the folder as you found it.
- **Submission package**: `fig.py export`. It exports all numbered figures or, if anything is wrong, lists everything to fix and writes nothing. Pass its notes on to the user, and offer to translate any Chinese text it names. Then search the package yourself for every server, account and group name you know from this project, because the notes only list names that are easy to recognise. Reword what you find in the figure it comes from, like any other change, and export again. First make sure that a saved version has the original wording: it may be the only record of where the data came from.
- **Where a figure came from**: look it up in `figures.txt`, for an old number in the comments, and read that folder's README.
