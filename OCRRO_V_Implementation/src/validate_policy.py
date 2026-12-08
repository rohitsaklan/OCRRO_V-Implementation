from policy import CandidateStats, select_candidate, value_of_evidence
from shift_detector import RollingShiftDetector

def main():
    cs=[CandidateStats("A",100,10,25),CandidateStats("B",100,20,25)]
    selected=select_candidate(cs)
    assert selected.name=="A", "Risk-adjusted selection should prefer A under current settings"
    voe=value_of_evidence(120,90,5,.5)
    assert voe["acquire_more_evidence"] is True
    det=RollingShiftDetector([10]*20,window_size=3,z_threshold=3)
    assert det.update(10)["shift"] is False
    det.update(10); result=det.update(20)
    assert result["shift"] is True
    print("Policy unit tests passed. These are software tests, NOT Oracle benchmark results.")

if __name__=="__main__": main()
