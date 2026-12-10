"""Tests fuer skillscan. Lauf: python3 -m pytest   (oder: python3 tests/test_skillscan.py)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import skillscan as s

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")

def urteil(ordner):
    findings = s.scan_dir(os.path.join(SAMPLES, ordner))
    total, level, caps, strong, hints = s.score(findings)
    return level, strong

def test_boeser_skill_ist_rot():
    level, strong = urteil("boeser-skill")
    assert level == "ROT"
    # muss aus ECHTEN strukturellen Belegen kommen, nicht aus Prosa
    assert "REMOTE_EXEC" in strong
    assert "LIEST_GEHEIMNIS" in strong

def test_harmloser_skill_ist_gruen():
    level, strong = urteil("harmloser-skill")
    assert level == "GRUEN"
    assert strong == set()

def test_prosa_allein_macht_kein_rot():
    # Ein Skill, der nur ueber Secrets REDET, darf nicht rot werden.
    import tempfile, pathlib
    d = tempfile.mkdtemp()
    pathlib.Path(d, "SKILL.md").write_text(
        "Dieser Skill liest NIEMALS deine .env oder credentials und sendet nichts.\n")
    findings = s.scan_dir(d)
    total, level, caps, strong, hints = s.score(findings)
    assert level in ("GRUEN", "GELB")   # nur Hinweise, kein belegtes ROT
    assert strong == set()

if __name__ == "__main__":
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for fn in fns:
        try:
            fn(); print("OK  ", fn.__name__); ok += 1
        except AssertionError:
            print("FEHL", fn.__name__); traceback.print_exc()
    print(f"\n{ok}/{len(fns)} Tests bestanden")
    sys.exit(0 if ok == len(fns) else 1)
