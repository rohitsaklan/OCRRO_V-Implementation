from dataclasses import dataclass
from math import sqrt

@dataclass
class CandidateStats:
    name: str
    mean_ms: float
    stdev_ms: float
    sample_count: int
    downside_penalty_ms: float = 0.0

    @property
    def uncertainty_ms(self):
        # Standard error as a simple uncertainty proxy; use bootstrap intervals for publication.
        return self.stdev_ms / sqrt(max(self.sample_count, 1))

    @property
    def risk_adjusted_score(self):
        # Lower is better. Conservative risk penalty is configurable in production experiments.
        return self.mean_ms + 1.0*self.uncertainty_ms + self.downside_penalty_ms

def select_candidate(candidates, risk_weight=1.0):
    if not candidates:
        raise ValueError("At least one candidate is required")
    return min(candidates, key=lambda c: c.mean_ms + risk_weight*c.uncertainty_ms + c.downside_penalty_ms)

def value_of_evidence(current_score_ms, best_possible_score_ms, evidence_cost_ms, confidence=0.5):
    """Simple VoE gate: expected benefit from another observation minus evidence cost.
    This is a transparent baseline, not a validated optimal stopping theorem.
    """
    expected_benefit = max(0.0, current_score_ms-best_possible_score_ms) * max(0.0,min(1.0,confidence))
    net_value = expected_benefit-evidence_cost_ms
    return {"acquire_more_evidence": net_value > 0, "expected_benefit_ms": expected_benefit,
            "evidence_cost_ms": evidence_cost_ms, "net_value_ms": net_value}
