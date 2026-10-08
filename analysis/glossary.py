"""Plain-language glossary and test explanations for the Methodology & Help page and the "?"
links next to statistics. Text only — every number on that page is read from the database."""

GLOSSARY = {
    "p-value": ("p-value", "How surprising the observed pattern would be if there were really no relationship. "
                "A small p (e.g. below 0.05) means the pattern is unlikely to be chance alone. It does not say how "
                "big or important the relationship is."),
    "adjusted-p": ("Adjusted p-value", "When many tests are run together, some look significant by luck. The adjusted "
                   "p-value corrects for the number of tests in the same analysis run. Significance in this app is "
                   "always decided on the adjusted p."),
    "alpha": ("Significance level (α)", "The cut-off for calling a result statistically significant, set by the "
              "administrator (default 0.05). A result is significant when its adjusted p is below α."),
    "benjamini-hochberg": ("Benjamini–Hochberg correction", "The default correction. It controls the false discovery "
                           "rate: among the results called significant, only a small share are expected to be false "
                           "alarms. It is less strict than Bonferroni."),
    "bonferroni": ("Bonferroni correction", "A stricter correction: each p-value is multiplied by the number of tests. "
                   "Fewer false alarms, but real but weak relationships are more likely to be missed."),
    "effect-size": ("Effect size", "How strong a relationship is, on a 0–1 scale (ignoring the sign): below 0.1 "
                    "negligible, 0.1–0.3 small, 0.3–0.5 medium, 0.5 or more large. With large samples even negligible "
                    "effects can be significant, so always read both."),
    "rank-biserial": ("Rank-biserial r", "Effect size of the Mann-Whitney test, from −1 to +1. Positive: the first "
                      "group (e.g. employees who left) tends to have higher values; negative: lower values."),
    "spearman": ("Spearman ρ (rho)", "Correlation based on ranks, from −1 to +1. It only needs values to be in order, "
                 "so it suits 1–4 rating scales."),
    "phi": ("φ (phi)", "Effect size for a 2×2 table (two yes/no variables), from −1 to +1. Positive means the two 'yes' "
            "categories tend to go together."),
    "cramers-v": ("Cramér's V", "Effect size for a larger cross-table (for example 4 rating levels × left/stayed or "
                  "several departments), from 0 to 1. It has no direction."),
    "cronbach-alpha": ("Cronbach's alpha", "Checks whether several survey items measure one common thing. 0.7 or more "
                       "is usually acceptable. If lower, the items are not combined into one score for testing."),
    "wbi": ("Well-Being Index (WBI)", "The average of the five 1–4 well-being items. Overtime is reported separately. "
            "Used as a descriptive summary."),
    "mann-whitney": ("Mann-Whitney U test", "Compares two groups (for example employees who left and who stayed) on an "
                     "ordered or numeric variable, without assuming a bell-shaped distribution. It detects an ordered "
                     "trend: one group tending to score higher."),
    "chi-square": ("Chi-square test", "Compares counts in a cross-table with what would be expected if the two "
                   "variables were unrelated. With rating levels it can detect any difference between levels, "
                   "including patterns that go up and down."),
    "fisher": ("Fisher's exact test", "Used instead of chi-square for a 2×2 table when some expected counts are below "
               "5, because the chi-square approximation is then unreliable."),
    "welch": ("Welch's t-test", "Compares the means of two groups without assuming equal spread. Shown only as a "
              "secondary reference next to Mann-Whitney."),
    "fingerprint": ("Reproducibility fingerprint", "A code (SHA-256) computed from everything that determines a result: "
                    "the dataset and its cleaning log, data source, survey period, filters, statistical settings, "
                    "analysis type and code version. The same inputs always give the same fingerprint."),
}

TEST_EXPLANATIONS = [
    ("Mann-Whitney U", "mann-whitney", "Two groups × an ordered or numeric variable (e.g. Job Satisfaction of leavers vs "
                                       "stayers).", "rank-biserial"),
    ("Chi-square", "chi-square", "Two categorical variables (e.g. Department × Attrition), and each rating level × "
                                 "Attrition.", "cramers-v"),
    ("Fisher's exact", "fisher", "Two yes/no variables when some expected counts are below 5.", "phi"),
    ("Spearman correlation", "spearman", "Two ordered or numeric variables (the correlation matrix).", "spearman"),
    ("Welch's t-test", "welch", "Secondary reference for numeric variables between two groups.", "effect-size"),
]


def glossary_entries() -> list:
    return [{"id": key, "term": term, "text": text} for key, (term, text) in GLOSSARY.items()]
