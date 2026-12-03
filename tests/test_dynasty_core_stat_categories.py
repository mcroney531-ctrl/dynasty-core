"""
Stat-name collisions across ESPN categories.

ESPN's statistics payloads reuse a stat name in more than one category. A
real 2026 season sample of 51 skill players showed, among others:
  interceptions  passing (thrown)           vs defensiveInterceptions (made)
  sacks          passing (taken)            vs defensive (made)
  stuffs         rushing (times stuffed)    vs defensive (stuffs made)
flatten_statistics used to let whichever category came LAST win. ESPN lists
the defensive categories after the offensive ones, so a quarterback's 7
interceptions thrown came back as 0 and his sacks taken disappeared.

The contract now:
  * A stat from a defensive category never overrides the same name from a
    non-defensive category, unless the caller says the player is a defender.
    Then it is the other way round.
  * Collisions between non-defensive categories (passing/rushing/receiving/
    scoring/general) are unchanged, because nothing showed those to be wrong
    and consumers already read them.
  * statistics_by_category() keeps every category's values, losslessly.

Mocked network only.
"""
import unittest
from unittest import mock

import dynasty_core.espn as espn


def _cat(name, **stats):
    return {"name": name, "stats": [{"name": k, "value": v} for k, v in stats.items()]}


# Category order as ESPN actually returns it: offense first, defense after.
QB_SEASON = {"splits": {"categories": [
    _cat("general", gamesPlayed=11.0, fumbles=9.0),
    _cat("passing", completions=215.0, passingAttempts=362.0, interceptions=7.0, sacks=15.0,
         passingTouchdowns=12.0, totalTouchdowns=13.0),
    _cat("rushing", rushingAttempts=40.0, stuffs=6.0, rushingTouchdowns=1.0),
    _cat("receiving", receptions=0.0),
    _cat("defensive", sacks=0.0, stuffs=0.0, totalTackles=1.0),
    _cat("defensiveInterceptions", interceptions=0.0),
    _cat("scoring", passingTouchdowns=12.0, totalTouchdowns=1.0),
]}}

DEFENDER_SEASON = {"splits": {"categories": [
    _cat("passing", interceptions=0.0, sacks=0.0),
    _cat("rushing", stuffs=0.0),
    _cat("defensive", sacks=6.5, stuffs=4.0, totalTackles=55.0),
    _cat("defensiveInterceptions", interceptions=3.0),
]}}


def _reverse(payload):
    cats = list(reversed(payload["splits"]["categories"]))
    return {"splits": {"categories": cats}}


class OffensiveDefaultTest(unittest.TestCase):
    def test_passing_interceptions_survive_defensive_interceptions(self):
        self.assertEqual(espn.flatten_statistics(QB_SEASON)["interceptions"], 7.0)

    def test_sacks_taken_survive_defensive_sacks(self):
        self.assertEqual(espn.flatten_statistics(QB_SEASON)["sacks"], 15.0)

    def test_times_stuffed_survive_defensive_stuffs(self):
        self.assertEqual(espn.flatten_statistics(QB_SEASON)["stuffs"], 6.0)

    def test_result_does_not_depend_on_category_order_for_defensive_collisions(self):
        flat = espn.flatten_statistics(_reverse(QB_SEASON))
        self.assertEqual((flat["interceptions"], flat["sacks"], flat["stuffs"]), (7.0, 15.0, 6.0))

    def test_offensive_positions_use_offensive_values(self):
        for pos in ("QB", "RB", "WR", "TE", "qb", None, ""):
            with self.subTest(pos):
                self.assertEqual(espn.flatten_statistics(QB_SEASON, pos)["interceptions"], 7.0)

    def test_unique_defensive_stats_still_present(self):
        # Unchanged contract: no category is filtered out, names stay unprefixed.
        flat = espn.flatten_statistics(QB_SEASON)
        self.assertEqual(flat["totalTackles"], 1.0)
        self.assertFalse(any("." in k for k in flat))


class NonDefensiveCollisionsUnchangedTest(unittest.TestCase):
    """passing/rushing/receiving/scoring/general collisions keep last-wins."""

    def test_scoring_still_wins_where_it_did(self):
        flat = espn.flatten_statistics(QB_SEASON)
        self.assertEqual(flat["totalTouchdowns"], 1.0)          # scoring came last
        self.assertEqual(flat["passingTouchdowns"], 12.0)

    def test_matches_old_behaviour_when_no_defensive_category_collides(self):
        payload = {"splits": {"categories": [
            _cat("passing", totalYards=10.0, yardsPerGame=1.0),
            _cat("rushing", totalYards=20.0),
            _cat("receiving", totalYards=30.0, yardsPerGame=3.0),
        ]}}
        old = {}
        for c in payload["splits"]["categories"]:
            for s in c["stats"]:
                old[s["name"]] = s["value"]
        self.assertEqual(espn.flatten_statistics(payload), old)


class DefenderTest(unittest.TestCase):
    def test_defender_gets_defensive_values(self):
        for pos in ("LB", "DL", "DE", "DT", "CB", "S", "DB", "EDGE", "lb"):
            with self.subTest(pos):
                flat = espn.flatten_statistics(DEFENDER_SEASON, pos)
                self.assertEqual((flat["interceptions"], flat["sacks"], flat["stuffs"]), (3.0, 6.5, 4.0))

    def test_defender_without_position_falls_back_to_offensive_reading(self):
        # Documented: the default reads a skill player. Defenders must say so.
        self.assertEqual(espn.flatten_statistics(DEFENDER_SEASON)["interceptions"], 0.0)


class ByCategoryTest(unittest.TestCase):
    def test_lossless(self):
        by = espn.statistics_by_category(QB_SEASON)
        self.assertEqual(by["passing"]["interceptions"], 7.0)
        self.assertEqual(by["defensiveInterceptions"]["interceptions"], 0.0)
        self.assertEqual(by["defensive"]["sacks"], 0.0)
        self.assertEqual(by["scoring"]["totalTouchdowns"], 1.0)
        self.assertEqual(sum(len(v) for v in by.values()),
                         sum(len(c["stats"]) for c in QB_SEASON["splits"]["categories"]))

    def test_empty(self):
        self.assertEqual(espn.statistics_by_category({}), {})
        self.assertEqual(espn.statistics_by_category({"splits": {}}), {})

    def test_missing_value_is_none(self):
        payload = {"splits": {"categories": [{"name": "general", "stats": [{"name": "gamesPlayed"}]}]}}
        self.assertEqual(espn.statistics_by_category(payload), {"general": {"gamesPlayed": None}})


class GameLogsUseThePositionTest(unittest.TestCase):
    """A per-game line goes through the same flattener: a QB's game keeps its INTs."""

    def test_qb_game_line_keeps_interceptions_thrown(self):
        game = {"splits": {"categories": [
            _cat("passing", passingAttempts=40.0, interceptions=2.0, sacks=3.0),
            _cat("defensive", sacks=0.0),
            _cat("defensiveInterceptions", interceptions=0.0),
        ]}}
        log = {"events": {"items": [{"played": True, "statistics": {"$ref": "stat-ref"}}]}}
        with mock.patch.object(espn, "get_event_log", return_value=log), \
             mock.patch.object(espn, "get_injury_detail", return_value=game):
            out = espn.get_recent_game_logs("1", limit=1, position="QB")
        self.assertEqual(out["games"][0]["stats"]["interceptions"], 2.0)
        self.assertEqual(out["games"][0]["stats"]["sacks"], 3.0)


if __name__ == "__main__":
    unittest.main()
