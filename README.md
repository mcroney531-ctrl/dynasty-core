# dynasty-core

Shared provider/domain primitives for **Ddreportcards** and **scoutcap**.

## Modules

- `dynasty_core.sleeper`: Sleeper league, roster, player-catalog, and trending primitives
- `dynasty_core.espn`: ESPN active-NFL stats, team map, and injury notes

### ESPN stat names repeat across categories

ESPN uses the same stat name in more than one category, with different meanings:

| Name | Offensive category | Defensive category |
|---|---|---|
| `interceptions` | `passing`: thrown | `defensiveInterceptions`: made |
| `sacks` | `passing`: taken | `defensive`: made |
| `stuffs` | `rushing`: stuffed | `defensive`: made |

How the two functions handle this:

- `flatten_statistics(payload, position=None)` keeps one value per name. A
  defensive category never overrides an offensive one for an offensive player.
  That's the default, including `position=None`. For a defender (`position` in
  DL/DE/DT/LB/DB/CB/S and the like) it's the other way round. Collisions
  between categories on the same side of the ball keep ESPN's order, as before.
- `statistics_by_category(payload)` returns `{category: {stat: value}}` and
  loses nothing. Use it when the category matters.
- `dynasty_core.fantasycalc`: FantasyCalc dynasty values, indexes, and grades
- `dynasty_core.settings`: package-owned FantasyCalc query-profile defaults

Requires Python >= 3.12. The only runtime dependency is `httpx`.

## Consuming this package

Consumers **must** pin an exact 40-character commit SHA:

```
dynasty-core @ git+https://github.com/mcroney531-ctrl/dynasty-core.git@<40-char commit SHA>
```

Tags and version names (e.g. `v0.1.0`) are human labels only. The commit SHA
is the deployment identity; never pin a branch or a tag.

## Release process

1. Run the package test suite: `python -m unittest discover -s tests -v`.
2. Commit, and never rewrite a commit once a consumer has tested or pinned it.
3. Verify an exact-SHA install from GitHub in a clean Python 3.12 environment.
4. Update each consumer's `requirements.txt` to the new SHA.
