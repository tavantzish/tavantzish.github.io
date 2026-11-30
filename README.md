# tavantzish.github.io

Personal academic website of **Theocharis Tavantzis**, PhD Fellow, Department of
Computer Science, Aalborg University.

Live at <https://tavantzish.github.io>

## Structure

```
index.html                 the page; hand-edit anything outside the BEGIN/END markers
style.css                  design tokens at the top of the file
data/publications.json     papers (the sync adds new ones; see below)
data/awards.json           "Recognition" section
data/committees.json       organizing + program committees
data/news.json             News section and the pop-up
data/sync_ignore.json      DOIs/titles the sync should never add
scripts/build.py           renders data/*.json into index.html
scripts/sync_orcid.py      pulls new works from ORCID, citations/abstracts from OpenAlex
.github/workflows/update-site.yml
assets/                    photo and CV
.nojekyll                  tells GitHub Pages to serve the files as-is
```

## Updating

- **Edit a JSON file and push.** The workflow rebuilds `index.html` and commits it.
  To preview locally first: `python3 scripts/build.py`.
- **New paper:** usually nothing to do. Every Monday the workflow reads ORCID, adds
  new works (authors/venue from Crossref, abstract from OpenAlex), refreshes citation
  counts and opens a pull request. Preprints are not added automatically; when one is
  published, add the published version and delete the preprint entry. Merge the pull request after a glance; tweak the venue or badges
  if needed. Run it any time from *Actions → Update site → Run workflow*.
  This only sees what is on your ORCID record, so keep ORCID complete
  (ORCID → *Add works → Search & link → Crossref* turns on auto-updates).
- **Award:** add to `data/awards.json`; set `"award": "Best Paper Award"` on the
  paper in `publications.json` to show the badge there too.
- **Committee:** add to `data/committees.json`.
- **News / pop-up:** add an item to the top of `data/news.json`. Items with
  `"popup": true` appear as a small pop-up, once per visitor, until `popup_until`.
  Give every item a new `id`.

Publication fields: `type` (`journal`, `conference` or `preprint`), `year`, `title`, `authors`
(your name is bolded automatically), `venue` (may contain `<em>`), `badges`,
`award`, `open_access`, `doi`, `links` (label → URL), `abstract`, `citations`
(filled automatically).
