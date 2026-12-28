#!/usr/bin/env python3
"""Check the cross-references between paper/main.tex and paper/supplement.tex.

The article cites the Supplementary Material as "Supplementary Note n" and
"Supplementary Table n" through macros with hard-coded numbers
(\\SMmixing -> 1, ..., \\SMtabtrace -> 3) defined in the preamble of main.tex,
so that main.tex compiles without the supplement.  This script verifies, after
both documents have been compiled, that

  1. every macro value equals the number the supplement assigns to the
     corresponding label (read from paper/supplement.aux),
  2. every macro is used at least once, and every note and table of the
     supplement is cited from the article,
  3. the article contains no hard-coded "Supplementary Note~<n>" or
     "Supplementary Table~<n>", and
  4. the reference list of the article is in order of first citation.

Build first:  cd paper && pdflatex main && pdflatex main && pdflatex main
              && pdflatex supplement && pdflatex supplement
Run:          python3 scripts/check_supplement_pointers.py
Exit status 0 if all checks pass, 1 otherwise.  Stdlib only.
"""
import os
import re
import sys

PAPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "paper")

# macro in main.tex -> label in supplement.tex
POINTERS = {
    "SMmixing": "sm:mixing", "SMproofs": "sm:proofs", "SMbattery": "sm:battery",
    "SMpolicy": "sm:policy", "SMtail": "sm:tail", "SMrucop": "sm:rucop",
    "SMmixbound": "sm:mixbound", "SMsetup": "sm:setup",
    "SMtworelay": "sm:tworelay", "SMunified": "sm:unified",
    "SMephem": "sm:ephem", "SMmatched": "sm:matched", "SMrules": "sm:rules",
    "SMbursty": "sm:e19", "SMion": "sm:ion", "SMorder": "sm:e20",
    "SMestimator": "sm:estimator", "SMcapacity": "sm:e17",
    "SMtabexact": "sm:tab:exact", "SMtabq": "sm:tab:q",
    "SMtabtrace": "sm:tab:trace", "SMtabion": "sm:tab:ion",
}


def main():
    try:
        tex = open(os.path.join(PAPER, "main.tex")).read()
        aux = open(os.path.join(PAPER, "supplement.aux")).read()
    except FileNotFoundError as err:
        sys.exit(f"missing file ({err.filename}); compile both documents first")

    labels = {m.group(1): m.group(2) for m in
              re.finditer(r"\\newlabel\{(sm:[^}]*)\}\{\{([^}]*)\}", aux)}
    ok = True

    defined = dict(re.findall(r"\\newcommand\{\\(SM\w+)\}\{(\d+)\}", tex))
    for macro, label in POINTERS.items():
        value, want = defined.get(macro), labels.get(label)
        uses = len(re.findall(r"\\" + macro + r"\{\}", tex))
        good = value is not None and value == want and uses > 0
        ok &= good
        print(f"{'ok  ' if good else 'FAIL'} \\{macro:12s} article={value}  "
              f"supplement={want}  uses={uses}")
    extra = sorted(set(defined) - set(POINTERS))
    if extra:
        ok = False
        print("FAIL macros defined in main.tex but unknown to this script:", extra)

    notes = {l for l in labels if not l.startswith("sm:tab")}
    uncited = sorted(set(labels) - set(POINTERS.values()))
    print(f"supplement: {len(notes)} notes, {len(labels) - len(notes)} tables; "
          f"not cited from the article: {uncited if uncited else 'none'}")
    ok &= not uncited

    hard = re.findall(r"Supplementary\s+(?:Notes?|Tables?)~\d+", tex)
    print("hard-coded supplement numbers in main.tex:", hard if hard else "none")
    ok &= not hard

    body = tex.split("\\begin{thebibliography}")[0]
    cited = []
    for m in re.finditer(r"\\cite\{([^}]*)\}", body):
        for key in m.group(1).split(","):
            key = key.strip()
            if key not in cited:
                cited.append(key)
    bib = re.findall(r"\\bibitem\{([^}]*)\}", tex)
    in_order = cited == bib
    print(f"references: {len(bib)}; cited: {len(cited)}; "
          f"list in order of first citation: {in_order}")
    ok &= in_order

    print("ALL CHECKS PASS" if ok else "CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
