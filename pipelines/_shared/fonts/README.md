# Fonts of the pipeline figures

Three faces of Latin Modern Sans (GUST e-foundry, the `lm` package of TeX Live, version 2.004), distributed under
the GUST Font License (`GUST-FONT-LICENSE.TXT`, an instance of the LaTeX Project Public License):

| file | used for |
|---|---|
| `lmsans9-regular.otf` | all regular text of the smoke, heat, and norovirus figures |
| `lmsans10-bold.otf` | bold text (panel letters) |
| `lmsans9-oblique.otf` | oblique text |

They are held here because the family ships in several optical sizes under one family name, and which of them
matplotlib selects by name depends on the order of the machine's font cache. The figure scripts
(`*/code/04_figures.py`) therefore load these three files and drop every other face of the family from the process's
font list, so that the figures come out the same on every machine. The measles chain's figures use DejaVu Sans,
which matplotlib carries itself.
