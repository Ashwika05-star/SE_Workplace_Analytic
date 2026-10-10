# UI/UX redesign (branch `ui-redesign`)

This redesign changes **presentation only**. Controllers, models, the database, the REST API
and every statistical calculation are untouched. The only Python changes are:

| File | Why |
|---|---|
| `analysis/visualization.py` | Chart **theme** only: new palette, Inter font, transparent backgrounds, and a light + dark variant embedded in each figure so charts can switch with dark mode. No figure data changes. |
| `app_core/__init__.py` | Template helpers only: the sidebar/breadcrumb data (`nav`), and the filters `initials`, `insight_kind`, `insight_effect` used to style insight cards. |
| `utils/navigation.py` (new) | The per-role sidebar structure (groups, labels, icons) as plain data. |
| `routes/hr.py`, `routes/admin.py` (dashboards only) | Pass recent analyses / unread feedback, and recent backups / datasets, to the activity column, using existing controller methods. |
| `tests/test_conventions.py` | Two extra convention checks: scripts never set inline styles; templates load no remote assets. |

All 410 tests pass, including the strict run (`-W error::RuntimeWarning -W error::DeprecationWarning`).

## 1. Design system

### Palette — warm coral / peach (all values are CSS variables in the single `:root` block of `static/css/app.css`)

The second iteration of the redesign takes its **layout** from a "welcome banner + stat tiles +
activity column" dashboard and its **colours** from a warm coral/peach portfolio style.

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--color-shell-from` → `-to` (+ coral glow) | `#FFF6F1` → `#FCDCCB` | `#0C0C0F` → `#16161B` | soft peach page frame behind the sidebar and panel |
| `--color-page-bg` | `#FFFAF7` | `#141417` | main rounded panel |
| `--color-surface` | `#FFFFFF` | `#1C1C21` | cards, tables, modals |
| `--color-primary` / `-hover` | `#C9502B` / `#B8481F` | `#F08A64` / `#F4A182` | buttons, links, active nav pill (white text 4.5:1) |
| `--color-accent` | `#EE7752` (vivid salmon) | `#F08A64` | icons, logo, glows, bars — never behind small text |
| `--color-banner-from` → `-to` | `#FFEEE5` → `#FCD4C0` | `#1E1E24` → `#26262D` | welcome banner (dark text, name in coral) |
| `--color-panel-bg` | `#FFF1EA` | `#18181C` | right-hand activity column |
| `--color-sidebar-text` | `#3A2A22` | `#E4E4EA` | sidebar links (sidebar is transparent on the peach frame) |
| `--color-success` | `#2F7D5B` (green) | `#6FCF9F` | significant results, positive states |
| `--color-warning` | `#B45309` (amber) | `#FBBF24` | notes, warnings |
| `--color-danger` | `#C8233F` (rose) | `#F47C8E` | errors, attrition highlights |
| `--color-text` / `-muted` | `#1F1A17` / `#75655D` | `#F2F2F5` / `#A6A6B0` | text |
| `--color-border` | `#F6E3D9` | `#30303A` | dividers |
| `--color-input-border` | `#9A877E` | `#6E6E7A` | form controls (≥ 3:1 contrast against the card, WCAG 1.4.11) |

Dark mode uses neutral charcoal greys (no warm/brown tint) so coral stays the only warm colour.

Buttons are pill-shaped. The vivid salmon of the reference (`#EE7752`) is used wherever no small text
sits on it; filled buttons use the slightly deeper `#C9502B` so white text keeps AA contrast (4.5:1).

Contrast checked: white on the coral button 4.5:1, dark text on the light banner ≥ 6:1, muted text
4.6–5.2:1 on the page and cards (WCAG AA).

### Layout (iteration 2)
- **Shell:** a soft peach gradient frames the page; the sidebar sits on it and the content is in a
  large rounded panel. The active menu item is a filled coral pill.
- **Sidebar footer:** user card (initials avatar, name, role with a green status dot) and a
  **Light / Dark** switch; the top-bar theme button only appears on phones or when the sidebar is collapsed.
- **Dashboards (HR, admin, employee):** coloured welcome banner with action buttons, a row of compact
  stat tiles (icon square + value + label), and a right-hand **Activity** column with date-badge
  cards. Everything in it is real data: HR sees recent saved analyses and unread feedback; admin sees
  the latest backups and datasets; employees see their reviews, survey answers and reports.
- **HR dashboard:** "Attrition by department" is shown as coloured progress bars (with the exact
  table under "View data table"); departments hidden by the privacy rule show "insufficient responses" and no bar.
- **Less text on screen (iteration 3):** dashboards show 4 headline tiles and one "overview" card
  (an SVG ring for stayed/left plus well-being bars out of 4); the three detailed Plotly charts are in a
  collapsible "Detailed charts" section. Analysis results show a one-line summary
  ("N significant · M not significant"), the top 4 findings and a "Show N more findings" toggle; the notes
  on how to read results collapse into one line (opened automatically when inferential tests were skipped).
  Employee profile and admin account details moved into the activity column. Nothing was removed.
- Two small route additions feed the activity column (`routes/hr.py` dashboard, `routes/admin.py`
  dashboard). They only call existing controller list methods; no business logic changed.

Text colour variants (`--color-success`, `--color-warning`) are darker than the accents so text on
light backgrounds meets WCAG AA (4.5:1).

**How dark mode works without breaking the "colours only in `:root`" rule:** every dark value is
also declared in `:root` as a `--dark-*` variable. The `[data-theme="dark"]` selector only
re-points `--color-*` to `var(--dark-*)`, so no colour literal exists outside `:root`
(the existing convention test still enforces this).

**Theme toggle:** button in the top bar (and top-left on the login page). The choice is stored in
`localStorage` (wrapped in `try/catch`); with no stored choice the OS preference is used.
`static/js/theme-init.js` runs in `<head>` before the page paints, so there is no flash of the
wrong theme.

### Charts
`THEME` in `analysis/visualization.py` holds a light and a dark palette: coral, blue, ochre, green,
plum (light `#D9603A #3A72B0 #C08A1E #2F8A66 #9B4FA6`; dark `#D26C47 #5E95D6 #B38328 #45A880 #B970C4`),
a warm single-hue sequential scale and a blue ↔ grey ↔ coral diverging scale. Both categorical
palettes pass all six checks of the colour-vision validator (lightness band, chroma, CVD separation,
normal-vision separation, contrast ≥ 3:1). Results saved before the redesign are redrawn in the current
theme (`refresh_theme`, display only — the stored data is not changed). Both variants are written into
`figure.layout.meta.theme`; `static/js/charts.js` applies the variant for the current mode and
redraws all charts on the `themechange` event. Categorical colours were checked for contrast
against both card colours. Each chart keeps its title with data source and n, and now has a
collapsible **"View data table"** showing the exact numbers behind it (built from the figure
data by the `figure_table` macro).

### Typography
Inter (400/500/600/700, `static/vendor/fonts/inter/`, SIL Open Font License) loaded with
`@font-face`. Page title 28px semibold (22px on phones), section titles 18px, body 15px,
KPI numbers 32px with tabular figures.

### Icons
Bootstrap Icons 1.11.3, served locally from `static/vendor/bootstrap-icons/`. One icon per nav item
(defined in `utils/navigation.py`) and per KPI card.

### Components (`templates/partials/components.html`)
All previous macro names and arguments still work; new optional arguments were added.

| Macro | Notes |
|---|---|
| `page_header`, `section_title`, `card(icon_name=…)` | consistent headings |
| `kpi_card(…, icon_name, tone)` | icon, caption, count-up animation, hover lift |
| `stat_badge`, `status_pill`, `source_badge` | coloured pills; data-source badge in the top bar |
| `p_badge`, `effect_badge`, `effect_label_badge`, `sig_badge` | p-values and effect sizes as coloured badges (teal = significant, grey = not) |
| `help_link(term)` | "?" link to the glossary with the definition as a tooltip; used next to p-value, adjusted p, effect size, Cramér's V, rank-biserial r, φ, Spearman, Cronbach's alpha, fingerprint |
| `data_table` | sortable columns, search box when > 10 rows, sticky header, zebra rows, horizontal scroll inside its card |
| `chart_container` + `figure_table` | chart card with "View data table" |
| `insights_panel` / `insight_card` | insights as cards; significant first, then not significant; long descriptive lists collapse |
| `details_panel` | collapsible "Details" sections for technical content |
| `stepper` | 4-step dataset import progress |
| `form_field` (FileField → drag-and-drop zone), `segmented_field`, `filter_chip`, `segmented_links` | form building blocks |
| `empty_state(…, icon_name)` | icon + one sentence + action button |
| `post_button(…, icon_name, confirm_action)` | opens the shared confirmation modal instead of `confirm()` |

### Interactivity (`static/js/app.js`, vanilla JS, no inline styles)
Theme toggle · collapsible sidebar (remembered) · off-canvas sidebar on mobile (backdrop and
Escape close it) · toasts (auto-dismiss after 6 s; errors stay until closed) · Bootstrap
confirmation modal for every `data-confirm` form · loading state on submit (spinner + label,
button disabled) · KPI count-up · table sorting (click, Enter or Space; `aria-sort` updated) and
search · drag-and-drop upload with file name and size · filter chips highlight when set ·
conditional fields (the survey-period field appears only for the live-survey source) · result
tabs open automatically when a link points at an anchor inside them · survey wizard.
`prefers-reduced-motion` disables animations and the count-up. Every control is reachable by
keyboard with a visible focus ring; a "Skip to content" link is the first focusable element.

## 2. Page-by-page changes, and what moved behind "Details"

Nothing was removed: every feature, number and statistical detail is still on the page, at most
one click away.

| Page | What changed | Moved behind a collapsible / tab |
|---|---|---|
| Layout (all pages) | Grouped, collapsible sidebar with icons; top bar with breadcrumb, data-source badge, theme toggle, user menu (role badge, help, logout); flash banners → toasts | — |
| Login / register | Centred card on a gradient, product name and one-line description | — |
| Error pages (403/404/413/500) | Icon empty state with a "Go to my dashboard" button | — |
| Admin dashboard | KPI cards with icons and captions | — |
| Users | Role badges, active/inactive status pills, icon buttons | — |
| Departments | Same table style; disabled delete has a tooltip | — |
| Settings | Grouped into Statistics / Survey / Organisation cards with helper text | — |
| Backup & restore | Restore buttons open a confirmation modal; file name shown muted | Technical explanation (SQLite online backup API, `backups/` folder) → "How backups work" |
| Data repository | Status badges; file name under the dataset name | Table row counts → "Rows per database table" |
| HR dashboard | Segmented Historical / Live survey toggle; department filter chip; KPI icons and scale captions | — |
| Datasets | Status badges; empty state with upload action | — |
| Upload dataset | Stepper (Upload → Validate → Clean → Store); drag-and-drop zone; loading state | — |
| Dataset detail | Stepper shows progress or failure; validation as a pass/warning/fail checklist; cleaning log as a before/after summary plus readable steps | Affected row numbers → "Show affected rows" per check/step; columns not stored → collapsible panel |
| Analysis index | Analyses as clickable choice cards with icons | — |
| Run analysis / research question form | Data source as a segmented toggle; filters as chips; survey period only shown for live survey; "Running analysis…" loading state | — |
| Analysis result | Tabs **Summary** (KPIs + insight cards) / **Charts** / **Statistical tests** (rankings, tests with p and effect-size badges, stratified, supplementary) / **Data tables** (descriptives, distributions, rates) | Method block, result ID, fingerprint, Reproduce button and **raw parameters JSON** → "Method & reproducibility" panel |
| Research questions | Questions as clickable lists grouped by theme | — |
| Question result | Answer highlighted at the top; step 4 shows badges instead of the full table | Full test table → "Statistical tests" tab |
| Benchmark | Summary first, then charts and the test table with badges | "Distributions side by side" table → collapsible panel |
| Hotspots | Segmented source toggle; factor links in a side card | — |
| Reproduce | Large match / mismatch indicator; "Match" as a badge | — |
| Reports | Download buttons with icons | — |
| Employees / employee detail / feedback inbox | Segmented status filters; status pills; rating badges; icon buttons | — |
| Employee dashboard | Welcome header; survey card with a clear call to action; latest answers as horizontal score bars (with organisation mean when the group is large enough); history chart; review cards | — |
| Survey | One question per card, large rating buttons (Low / Medium / High / Very High; Bad / Good / Better / Best for work-life balance), progress bar, Back/Next, review screen with "Change" links, success screen. Without JavaScript all questions show on one page as before. | — |
| My performance / feedback | KPI icons, rating badges | — |
| Methodology & help | Card icons; clickable glossary index | — |

**Labels rewritten in plain language:** dataset status "cleaned" is shown as "stored"; "Recent
results" types show readable names ("Research question", "Department comparison"); rankings are
titled "Strongest relationships with …"; KPI cards have one-line explanations.

**Removed dead code:** the old sidebar/nav-pill CSS, `.sidebar-heading`, `.table-light`
overrides and the unused survey submit-all rule.

## 3. Accessibility checks
- Text contrast meets WCAG AA in both themes (tokens checked against their backgrounds); form-control borders meet 3:1.
- Charts are labelled (`role="img"` with a label that points to the data table); every chart has a data-table alternative.
- Tables use `scope="col"` and sortable headers announce `aria-sort`.
- Toasts use `role="status"` (errors use `role="alert"` and do not auto-dismiss).
- Checked in the browser: all three roles, light and dark mode, desktop and 375 px mobile width
  (no horizontal page scroll; wide tables scroll inside their card).

## 4. How to switch back to the old UI
The redesign lives only on the `ui-redesign` branch; `main` is unchanged.

```bash
git checkout main
```

Or, to view the last pre-redesign state by tag:

```bash
git checkout phase-11
```

To undo the redesign after a merge, revert the `UI:` commits (each is self-contained by module),
or restore the old frontend files from `main`:

```bash
git checkout phase-11 -- templates static/css static/js analysis/visualization.py app_core/__init__.py
```
