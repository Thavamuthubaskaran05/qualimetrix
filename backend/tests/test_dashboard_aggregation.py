"""Pure-function unit tests for the KPI/rollup helpers in
app.routers.dashboard — §5.5's weighted accept rate and §5.9's adoption-skew
formula are exactly the kind of plausible-looking-but-wrong bug the spec
warns about, so they're worth locking down even though they don't need a
database to exercise. See test_aggregation_integration.py for the parts of
§2.5/§2.6 (upsert idempotency, unmapped-identity bucketing) that do."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.routers.dashboard import _adoption_skew, _build_person_rows


class TestAdoptionSkew:
    def test_matches_spec_formula_top_decile_mean_over_median(self):
        # 10 people: nine earning 10, one power user earning 1000.
        # median = 10, top decile (ceil(10*0.1)=1 person) = the power user.
        costs = [10.0] * 9 + [1000.0]
        assert _adoption_skew(costs) == pytest.approx(1000.0 / 10.0)

    def test_uniform_spend_gives_skew_of_one(self):
        assert _adoption_skew([50.0] * 12) == pytest.approx(1.0)

    def test_empty_list_returns_none(self):
        assert _adoption_skew([]) is None

    def test_zero_median_returns_none_rather_than_dividing_by_zero(self):
        assert _adoption_skew([0.0, 0.0, 0.0, 5.0]) is None

    def test_single_person_is_skew_of_one(self):
        assert _adoption_skew([42.0]) == pytest.approx(1.0)


class TestBuildPersonRows:
    @staticmethod
    def _row(employee_id, model_key, cost, tokens, offered, accepted, **extra):
        return SimpleNamespace(
            employee_id=employee_id,
            full_name=extra.get("full_name", employee_id),
            role=extra.get("role", "Developer"),
            squad=extra.get("squad", "Atlas"),
            model_key=model_key,
            total_cost_usd=cost,
            total_tokens=tokens,
            total_offered=offered,
            total_accepted=accepted,
        )

    def test_accept_rate_is_weighted_across_models_not_averaged(self):
        # Same trap as §5.5, at the person level: two per-model rollup rows
        # for one person. A naive average of (1/3, 1/1) would give 0.667;
        # the correct SUM(accepted)/SUM(offered) figure is (1+1)/(3+1)=0.5.
        rows = [
            self._row("emp_0001", "claude-sonnet-4-5", cost=1.0, tokens=100, offered=3, accepted=1),
            self._row("emp_0001", "gpt-5-codex", cost=2.0, tokens=200, offered=1, accepted=1),
        ]
        result = _build_person_rows(rows)
        assert len(result) == 1
        assert result[0].accept_rate == pytest.approx(0.5)
        naive_average = (1 / 3 + 1 / 1) / 2
        assert result[0].accept_rate != pytest.approx(naive_average)

    def test_top_model_is_the_one_with_most_tokens_not_most_cost(self):
        rows = [
            self._row("emp_0001", "cheap-but-verbose", cost=0.5, tokens=9000, offered=1, accepted=1),
            self._row("emp_0001", "expensive-but-terse", cost=5.0, tokens=100, offered=1, accepted=1),
        ]
        result = _build_person_rows(rows)
        assert result[0].top_model == "cheap-but-verbose"
        assert result[0].cost_usd == pytest.approx(5.5)  # cost still sums across all models

    def test_zero_offered_gives_none_accept_rate_not_zero_division(self):
        rows = [self._row("emp_0001", "m", cost=1.0, tokens=10, offered=0, accepted=0)]
        result = _build_person_rows(rows)
        assert result[0].accept_rate is None

    def test_two_people_stay_separate(self):
        rows = [
            self._row("emp_0001", "m", cost=1.0, tokens=10, offered=1, accepted=1),
            self._row("emp_0002", "m", cost=2.0, tokens=20, offered=1, accepted=0),
        ]
        result = _build_person_rows(rows)
        by_id = {r.employee_id: r for r in result}
        assert set(by_id) == {"emp_0001", "emp_0002"}
        assert by_id["emp_0001"].accept_rate == pytest.approx(1.0)
        assert by_id["emp_0002"].accept_rate == pytest.approx(0.0)
