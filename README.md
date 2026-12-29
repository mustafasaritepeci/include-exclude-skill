# include-exclude

**A language model skill for AI-assisted, human-verified literature screening.** [Türkçe](README.tr.md)

`include-exclude` takes the records you export from Web of Science, Scopus, PubMed, ERIC and similar databases and carries them from a written screening protocol to a final, analysis-ready dataset. The model proposes decisions; people make them; scripts do all the counting.

The skill was developed in the context of:

> Sarıtepeci, M. (2026). Mapping research on artificial intelligence in blended learning: A bibliometric analysis. *Instructional Technology and Lifelong Learning, 7*, 108–152. https://doi.org/10.52911/itall.2098703

Its data file can be used as the input of the companion analysis skill, [`bibliometric-auto`](https://github.com/mustafasaritepeci/bibliometric-auto-skill). The instructions, templates and reports are in Turkish.

## What it does

| Stage | Who | Output |
|---|---|---|
| 0. Protocol: criteria tied to research questions, ordered exclusion codes | Model drafts, researcher approves | `protokol.json` |
| 1–3. Import, duplicate detection, metadata filters | Scripts | records with permanent IDs, screening packages |
| 4–6. Title–abstract and full-text pre-coding, criterion by criterion, with evidence and confidence | Model | `kararlar.jsonl` |
| 7. Preliminary report | Scripts | XLSX + HTML with a PRISMA 2020 flow diagram |
| 8. Human review: uncertain and low-confidence decisions, possible duplicates, random audit, optional blind second coder | Researcher(s) | review and blind-coding workbooks |
| 9. Final decisions, agreement, analysis file | Scripts, after human decisions arrive | final XLSX + HTML, unified data file (CSV), field dictionary |

- AI and human decisions are stored in separate files.
- The final report and the analysis file cannot be produced while any record is unresolved.
- Pre-decisions that were not individually reviewed become final only with the researcher's explicit approval, and the report says so.

## Install

The skill consists of an instruction file (`SKILL.md`), reference documents and Python scripts. It can be used in ChatGPT, Claude, Gemini and other language models that can read files and run code.

1. Download `include-exclude.skill` from the [latest release](../../releases/latest). It is a ZIP archive; if your platform asks for a `.zip` file, change the extension.
2. If the platform supports skills, upload the file as a skill. If it does not, attach the file to a conversation and ask the model to follow the instructions in `SKILL.md`.

Code execution must be enabled. The required Python packages are listed in `include-exclude/requirements.txt`. The scripts can also be run on their own (Python 3.9+).

## Use

Give the model the title, aim, research questions and search strings of your study and attach the exported files:

> Use include-exclude. Here are my title, aim, research questions and search strings. Draft the protocol first; I will approve it before you screen the attached files.

If you plan co-citation or coupling analyses, export WoS records as *Plain text – Full Record and Cited References*.

## License

MIT (see [LICENSE](LICENSE)).
