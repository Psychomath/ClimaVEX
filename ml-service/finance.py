"""Converts the climate risk index into financial quantities: default
probability, insurance premium, and subsidy cost.

THE CALIBRATION PROBLEM, STATED FIRST. This project has no observed financial
outcomes -- no loan defaults, no insurance claims, no yield losses per
region-month. Nothing here can therefore be *fitted*; it can only be
*structured* and *anchored*. The approach taken, and the reason for it:

  1. Every absolute level is anchored to a published figure, cited inline with
     its date and source, never invented to look plausible.
  2. The climate index does not produce absolute risk. It REDISTRIBUTES a
     published portfolio-level base rate across regions, so the portfolio
     average always reproduces the anchor and only the relative ordering comes
     from our model. This is the honest division of labour: the published
     statistic knows the level, our index knows which regions are worse.
  3. Every parameter that could not be anchored is a named constant with the
     word ASSUMPTION on it and a sensitivity analysis attached, so a reader can
     see how much the answer depends on it.

Read any number out of this module as "what follows from these stated
assumptions", never as a measured property of a real loan book. The structure
is production-shaped; the calibration is not, and cannot be until someone
supplies real loss history.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# --- Anchored to published figures ------------------------------------------

# Agriculture-sector non-performing loan ratio, 2.4% (June 2016), from the
# Central Bank of the Republic of Türkiye's research blog on agricultural
# banking. This is the only agriculture-SPECIFIC published Turkish figure found;
# it is a decade old and predates recent inflation and drought cycles, so it is
# treated as an order-of-magnitude anchor rather than a current value. It is
# deliberately the single most visible constant in this file: change it, and
# every absolute currency figure downstream moves proportionally.
# https://tcmbblog.org/wps/wcm/connect/blog/en/main+menu/analyses/impact+of+agricultural+banking
BASELINE_AGRICULTURAL_PD = 0.024

# Whole-banking-sector NPL ratio, 2.29% (March 2026), BDDK monthly bulletin.
# Carried only as a sanity cross-check: agriculture sitting near the all-sector
# ratio is consistent with the 2016 relationship, which is weak evidence that
# the anchor above has not become absurd.
# https://www.bddk.org.tr/BultenAylik/en/Home/HaberBulteni
SECTOR_NPL_CROSSCHECK = 0.0229

# TARSİM state premium subsidy. The state pays 50-70% of the premium depending
# on product; village-based yield insurance -- the product that actually covers
# DROUGHT, which is what this platform measures -- was raised to 70%.
# https://www.tarsim.gov.tr/en
TARSIM_SUBSIDY_STANDARD = 0.50
TARSIM_SUBSIDY_DROUGHT_COVER = 0.70

# --- ASSUMPTIONS: not anchored, sensitivity-tested --------------------------

# ASSUMPTION. Loss given default. 45% is the Basel foundation-IRB value for
# senior unsecured corporate exposure. Agricultural lending is typically
# land- or crop-secured, which would argue for less, but recovery on
# agricultural collateral in a regional drought is exactly when it is worth
# least -- the collateral and the default share a cause. 45% is the neutral
# choice between those pressures.
ASSUMPTION_LGD = 0.45

# ASSUMPTION. Climate sensitivity of default: the change in log-odds of default
# per standard deviation of climate stress. 0.55 means a region one sigma worse
# than the portfolio average carries roughly e^0.55 = 1.7x the odds of default.
# This is THE parameter that cannot be estimated without real defaults, and the
# one a reviewer should challenge first. sensitivity_analysis() sweeps it.
ASSUMPTION_CLIMATE_BETA = 0.55

# ASSUMPTION. Given a damaging climate event, the fraction of sum insured paid
# out. Real severity distributions come from claims data.
ASSUMPTION_LOSS_SEVERITY = 0.30

# ASSUMPTION. Insurer loading over pure premium, covering expenses, capital
# cost and profit. 25% is a conventional order of magnitude for agricultural
# lines, not a TARSİM-published figure.
ASSUMPTION_PREMIUM_LOADING = 0.25

# A year counts as an insurable loss year if it contains at least one month at
# this risk level. Level 5 ("Very High") is the product's own top severity band.
# See pure_premium_rate for why the event is defined per YEAR and at level 5,
# rather than per month at level 4 as it was first written.
LOSS_EVENT_RISK_LEVEL = 5

# ASSUMPTION. Credibility constant, in years: how many years of a region's own
# loss experience it takes before that experience carries equal weight with the
# portfolio-wide rate. See credibility_weighted_rates.
CREDIBILITY_CONSTANT_YEARS = 9.0


@dataclass(frozen=True)
class RegionExposure:
    region_id: str
    name: str
    exposure_try: float
    loans_count: int
    risk_score: float
    # Fraction of that region's observed YEARS containing at least one
    # risk-level-5 month. Measured from the historical panel, not assumed.
    loss_year_rate: float


def logistic(x: np.ndarray | float) -> np.ndarray | float:
    return 1.0 / (1.0 + np.exp(-x))


def logit(p: np.ndarray | float) -> np.ndarray | float:
    return np.log(p / (1.0 - p))


def default_probabilities(
    risk_scores: np.ndarray,
    exposures: np.ndarray,
    baseline_pd: float = BASELINE_AGRICULTURAL_PD,
    beta: float = ASSUMPTION_CLIMATE_BETA,
) -> np.ndarray:
    """Maps risk scores to per-region PDs that reproduce `baseline_pd` as the
    exposure-weighted portfolio average.

    Form: logit(PD_i) = alpha + beta * z_i, with z_i the region's climate risk
    standardized across the portfolio, and alpha solved numerically so the
    exposure-weighted mean PD lands exactly on the anchor.

    Two properties this buys, both deliberate:
      - The log-odds form keeps every PD inside (0, 1) no matter how extreme the
        index gets. A linear map would happily return a negative probability for
        a very low-risk region.
      - Because alpha absorbs the level, the model never invents a portfolio
        risk level. It only decides who is worse than average, which is the only
        part it has any evidence for.

    A portfolio with no spread in risk gets every region at exactly the anchor,
    which is the correct degenerate behaviour.
    """
    risk_scores = np.asarray(risk_scores, dtype=float)
    exposures = np.asarray(exposures, dtype=float)

    spread = risk_scores.std()
    if spread < 1e-9:
        return np.full_like(risk_scores, baseline_pd)
    z = (risk_scores - risk_scores.mean()) / spread

    # Solve alpha by bisection. Weighted mean PD increases monotonically in
    # alpha, so bisection is guaranteed to converge and needs no derivatives.
    weights = exposures / exposures.sum()

    def weighted_mean_pd(alpha: float) -> float:
        return float((weights * logistic(alpha + beta * z)).sum())

    low, high = -30.0, 30.0
    for _ in range(200):
        mid = (low + high) / 2
        if weighted_mean_pd(mid) < baseline_pd:
            low = mid
        else:
            high = mid
    return logistic((low + high) / 2 + beta * z)


@dataclass(frozen=True)
class PDMapping:
    """A FIXED risk-score-to-PD function, calibrated once and then applied
    unchanged to any set of scores.

    This distinction is the whole reason the class exists. default_probabilities
    re-solves alpha every call so the weighted mean always lands on the anchor,
    which is right for scoring today's portfolio and completely wrong for
    scenario work: if the mapping re-anchors itself every time, a 2050 climate
    that raises every region's risk would produce exactly the same portfolio
    loss as today, because the calibration would silently absorb the shift. The
    scenario would be guaranteed to show no effect.

    So: calibrate on the baseline, freeze, then let the climate move the inputs.
    """

    alpha: float
    beta: float
    score_mean: float
    score_std: float

    def apply(self, risk_scores: np.ndarray) -> np.ndarray:
        z = (np.asarray(risk_scores, dtype=float) - self.score_mean) / self.score_std
        return logistic(self.alpha + self.beta * z)


def fit_pd_mapping(
    risk_scores: np.ndarray,
    exposures: np.ndarray,
    baseline_pd: float = BASELINE_AGRICULTURAL_PD,
    beta: float = ASSUMPTION_CLIMATE_BETA,
) -> PDMapping:
    """Solves the intercept so today's exposure-weighted mean PD equals the
    published anchor, then freezes the whole mapping."""
    risk_scores = np.asarray(risk_scores, dtype=float)
    exposures = np.asarray(exposures, dtype=float)
    spread = float(risk_scores.std()) or 1.0
    z = (risk_scores - risk_scores.mean()) / spread
    weights = exposures / exposures.sum()

    low, high = -30.0, 30.0
    for _ in range(200):
        mid = (low + high) / 2
        if float((weights * logistic(mid + beta * z)).sum()) < baseline_pd:
            low = mid
        else:
            high = mid

    return PDMapping(
        alpha=(low + high) / 2, beta=beta, score_mean=float(risk_scores.mean()), score_std=spread
    )


def fit_pd_mapping_over_distribution(
    scores_by_region: list[np.ndarray],
    exposures: np.ndarray,
    baseline_pd: float = BASELINE_AGRICULTURAL_PD,
    beta: float = ASSUMPTION_CLIMATE_BETA,
) -> PDMapping:
    """Calibrates the mapping against the full DISTRIBUTION of scores it will be
    asked about, rather than against a single representative score per region.

    `scores_by_region` is one array of historical annual peak scores per region,
    aligned with `exposures`.

    Why this is not the same thing as fit_pd_mapping, and why the difference is
    large enough to invalidate a simulation:

      1. SCALE. fit_pd_mapping standardizes by the spread ACROSS regions. For
         this portfolio the six mean annual peaks sit between 78 and 82, a
         standard deviation of about 1.1 points -- while individual years range
         roughly 60 to 98. Feeding year-level scores through a mapping scaled to
         cross-region spread turns a normal bad year into a 13-sigma event and
         saturates the logistic at a ~97% default probability.
      2. JENSEN'S INEQUALITY. The logistic is convex in the low-probability
         region where these PDs live, so the average of PDs over a distribution
         is strictly greater than the PD of the average score. Anchoring at a
         point therefore under-solves the intercept, and the simulated mean
         drifts above the anchor even after the scale is fixed.

    Both were found by checking the simulated mean loss against the analytic
    expected loss -- they disagreed by 12.7x while every individual component
    looked correct in isolation. That cross-check is cheap and is the reason
    this function exists; keep it in place.
    """
    pooled = np.concatenate([np.asarray(s, dtype=float) for s in scores_by_region])
    score_mean = float(pooled.mean())
    score_std = float(pooled.std()) or 1.0

    exposures = np.asarray(exposures, dtype=float)
    weights = exposures / exposures.sum()
    z_by_region = [(np.asarray(s, dtype=float) - score_mean) / score_std for s in scores_by_region]

    def weighted_mean_pd(alpha: float) -> float:
        return float(sum(w * logistic(alpha + beta * z).mean() for w, z in zip(weights, z_by_region)))

    low, high = -30.0, 30.0
    for _ in range(200):
        mid = (low + high) / 2
        if weighted_mean_pd(mid) < baseline_pd:
            low = mid
        else:
            high = mid

    return PDMapping(alpha=(low + high) / 2, beta=beta, score_mean=score_mean, score_std=score_std)


def expected_credit_loss(
    probabilities: np.ndarray, exposures: np.ndarray, lgd: float = ASSUMPTION_LGD
) -> np.ndarray:
    """Basel's expected-loss identity: EL = PD x LGD x EAD."""
    return np.asarray(probabilities) * lgd * np.asarray(exposures)


def credibility_weighted_rates(
    observed_rates: np.ndarray,
    years_observed: np.ndarray,
    portfolio_rate: float,
    credibility_constant: float = CREDIBILITY_CONSTANT_YEARS,
) -> np.ndarray:
    """Shrinks each region's own loss experience toward the portfolio rate,
    weighted by how much data actually stands behind it. Standard actuarial
    credibility (Bühlmann-style):

        Z = n / (n + K),   rate = Z * observed + (1 - Z) * portfolio

    Why this is necessary rather than tidy. Priced on raw experience, the 6
    monitored regions came out at: Central Anatolia 0.00%, because it happened
    to record zero level-5 months in 9 years, and Şanlıurfa 16.7%, because it
    recorded 5. Neither is a real risk estimate -- one region-year is worth 11
    percentage points of "frequency" at this sample size, so both figures are
    mostly sampling noise. Selling insurance at a zero premium because nine
    quiet years happened to occur is precisely the failure credibility theory
    exists to prevent.

    K = 9 years gives roughly equal weight to a region's own record and the
    portfolio's at the current sample size. A full-credibility standard would
    demand far more years than this dataset has, so no region here is anywhere
    near being priced on its own experience alone -- which is the honest
    position for a 9-year record.
    """
    observed_rates = np.asarray(observed_rates, dtype=float)
    years_observed = np.asarray(years_observed, dtype=float)
    credibility = years_observed / (years_observed + credibility_constant)
    return credibility * observed_rates + (1 - credibility) * portfolio_rate


def pure_premium_rate(
    loss_year_rates: np.ndarray,
    severity: float = ASSUMPTION_LOSS_SEVERITY,
) -> np.ndarray:
    """Actuarial pure premium as a rate on sum insured: expected indemnity per
    unit insured, per year. Frequency x severity, the standard decomposition.

    `loss_year_rates` is MEASURED per region: the fraction of that region's
    observed YEARS containing at least one risk-level-5 month. Across the panel
    that runs at 15.4% of region-years, about one year in six and a half.

    THE FIRST VERSION OF THIS FUNCTION WAS WRONG and is worth recording. It took
    the fraction of MONTHS at level 4 or higher (~15.9%) and annualized it with
    1 - (1-p)^12, giving an 86% chance of a damaging event every year and a pure
    premium of 25% of sum insured -- roughly five times any real crop insurance
    rate. Two compounding errors: level 4 ("High") is an elevated-stress month,
    not a destroyed crop, and the independence assumption behind 1-(1-p)^12 is
    plainly false, because damaging months in a drought arrive consecutively. It
    was caught by sanity-checking the output against real premium rates rather
    than by reading the code, which is the general lesson.

    Counting loss YEARS directly removes the independence assumption entirely --
    clustered bad months inside one season correctly count once, because that is
    one insurable season.

    Note that only the PRODUCT of frequency and severity is pinned down by
    anything; the split between them is not. A rarer, more severe event
    parameterization would price identically.
    """
    annual = np.clip(np.asarray(loss_year_rates, dtype=float), 0.0, 1.0)
    return annual * severity


def premium_breakdown(
    sum_insured: np.ndarray,
    loss_year_rates: np.ndarray,
    subsidy_rate: float = TARSIM_SUBSIDY_DROUGHT_COVER,
    loading: float = ASSUMPTION_PREMIUM_LOADING,
    severity: float = ASSUMPTION_LOSS_SEVERITY,
) -> dict[str, np.ndarray]:
    """Splits the commercial premium the way TARSİM's subsidy scheme does:
    the state pays `subsidy_rate` of it and the farmer pays the rest."""
    sum_insured = np.asarray(sum_insured, dtype=float)
    pure_rate = pure_premium_rate(loss_year_rates, severity)
    pure = pure_rate * sum_insured
    commercial = pure * (1 + loading)
    return {
        "pureRate": pure_rate,
        "purePremium": pure,
        "commercialPremium": commercial,
        "statePays": commercial * subsidy_rate,
        "farmerPays": commercial * (1 - subsidy_rate),
    }


def subsidy_allocation(
    commercial_premiums: np.ndarray,
    risk_scores: np.ndarray,
    budget: float,
    subsidy_rate: float = TARSIM_SUBSIDY_DROUGHT_COVER,
) -> dict[str, np.ndarray]:
    """Two ways to spend a fixed subsidy budget, reported side by side.

    SCHEME-FAITHFUL is what TARSİM actually does: a flat percentage of every
    premium, regardless of risk. Simple, predictable, and it directs the most
    money wherever premiums are largest.

    RISK-TARGETED spends the same budget weighted toward higher-risk regions.
    It is included because it is the natural question a public agency asks, and
    because seeing both makes the trade-off explicit rather than implied: flat
    subsidy is fair per lira insured, targeted subsidy is fair per unit of
    hazard faced, and those are genuinely different definitions of fair.

    Neither is recommended here. That is a policy choice, not a modelling one.
    """
    commercial_premiums = np.asarray(commercial_premiums, dtype=float)
    risk_scores = np.asarray(risk_scores, dtype=float)

    faithful = commercial_premiums * subsidy_rate
    # Scale to the budget so the two schemes are compared at equal spend.
    if faithful.sum() > 0:
        faithful_scaled = faithful * (budget / faithful.sum())
    else:
        faithful_scaled = faithful

    # Weight by premium AND risk, so a high-risk region with a small book does
    # not absorb the budget on risk alone.
    weights = commercial_premiums * (risk_scores / 100.0)
    targeted = weights * (budget / weights.sum()) if weights.sum() > 0 else weights

    return {
        "schemeFaithful": faithful_scaled,
        "riskTargeted": targeted,
        "shiftVsFaithful": targeted - faithful_scaled,
    }


def sensitivity_analysis(
    scores_by_region: list[np.ndarray],
    exposures: np.ndarray,
    betas: tuple[float, ...] = (0.0, 0.3, 0.55, 0.8, 1.2),
) -> list[dict]:
    """How much of the answer is the climate model, and how much is the
    unestimable beta?

    beta = 0 is the null model: every region gets the anchor rate and the
    climate index changes nothing. Comparing against it shows exactly what the
    climate signal is contributing, which is the first thing a sceptical
    reviewer should be handed.

    Takes the same per-region score DISTRIBUTIONS the main report uses, and
    computes each region's PD the same way (expectation over its years). An
    earlier version took point scores and called default_probabilities, which
    re-anchors on every call -- so the sensitivity table quoted a 1.10-4.54% PD
    range while the region table above it quoted 1.83-3.26% for the same beta.
    Two defensible methods disagreeing on the same page is worse than either
    being slightly wrong.
    """
    exposures = np.asarray(exposures, dtype=float)
    rows = []
    for beta in betas:
        mapping = fit_pd_mapping_over_distribution(scores_by_region, exposures, beta=beta)
        probabilities = np.array([mapping.apply(scores).mean() for scores in scores_by_region])
        losses = expected_credit_loss(probabilities, exposures)
        rows.append(
            {
                "beta": beta,
                "minPd": float(probabilities.min()),
                "maxPd": float(probabilities.max()),
                "pdSpreadRatio": float(probabilities.max() / probabilities.min()),
                "totalExpectedLoss": float(losses.sum()),
                "worstRegionShareOfLoss": float(losses.max() / losses.sum()),
            }
        )
    return rows
