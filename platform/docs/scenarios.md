# The Scenario Engine — change the ask, see what moves

The parcels do not change; the question asked of them does. The Scenario
Engine re-runs the platform's own engines against a changed ask and shows
what moved — on a search and on a site.

## On a search

Every search carries a parsed profile: the use, the load, the water, the
acreage window, the miles to transmission, a substation, an interstate, an
exit, rail, the floodplain and slope ceilings, the readiness floor. A
scenario changes any of those on the parsed profile and re-runs the funnel:

- `POST /api/search` takes `overrides` — a dict of profile keys and
  numbers (`load_mw`, `water_afy`, `acres_min`, `acres_max`,
  `transmission_max_mi`, `transmission_min_kv`, `substation_max_mi`,
  `interstate_max_mi`, `exit_max_mi`, `rail_max_mi`, `fiber_max_mi`, `pipeline_max_mi`, `hospital_max_mi`,
  `flood_max_pct`, `floodway_max_pct`, `slope_max_pct`, `min_readiness`, and how far to keep
  from each of these things, a highway or an airport: `pipeline_min_mi` and the like; a null drops the
  term), each range-checked; the profile's `understood` chips gain
  "scenario: load 300 MW; acres at most 900 acres" so the result says what
  it answered.
- `POST /api/search/scenarios` takes the ask, an optional `base` set of
  overrides and one to six `variants`, each `{label?, overrides}`; it runs
  the base and every variant through the funnel and answers with the
  counts at each step (analysed → hard requirements → qualified → Tier 1),
  the target, and against the base: the parcels that **enter** Tier 1, the
  ones that **leave**, how many **stay**, and the scores that **moved**
  among those that stay. A variant without a label is named by what it
  changes.

The search page's **Scenario** panel pre-fills the parsed numbers; change
one and **Compare** shows the two funnels side by side with the entrants
and the leavers; **Apply** re-runs the page in the scenario — the tables,
the exports and the saved search then carry it — and "Back to the ask"
returns. The funnel's cache keys on the profile, so a scenario already run
answers in under a second.

## On a site

`GET /api/site/{county}/{apn}/scenarios.json?use=&load_mw=150,300&water_afy=500,1500`
runs the readiness engine, the Development Cost Estimator and the residual
against every combination of the loads and the waters asked (comma lists,
up to twelve combinations) and answers with each row's Acre score and
verdict, the component scores, the count of penalties and open questions,
the budget total and the residual, with the workspace's own target marked
as the base. The site page's **Scenario** card pre-fills the target and
its double (and a third of the water); **Compare** shows the table with
the score's change against the base on each row.

Under the hood nothing new is computed: a scenario is `target_from` with
different numbers, and the same `site_payload` — the interconnection
allowance per MW, the wells per acre-foot, the residual's value per MW and
the water read's shortfall all move because they always read the target.

## What it is not

A scenario changes the ask, not the ground: a tract that lacks the acres
still lacks them, and a load the engine cannot yet confirm at 150 MW is not
confirmed at 300. The verification workflow answers the questions; the
scenario engine only re-asks them.
