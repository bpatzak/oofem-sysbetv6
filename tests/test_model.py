"""Tests of the study model."""
from sysbet.generators import build_sm, build_tm
from sysbet.model import SM_INPUT, TM_INPUT, Specimen, Study, deep_merge


def test_default_specimens():
    study = Study()
    assert [s.size for s in study.specimens] == [[0.1, 0.1, 0.4], [0.15, 0.15, 0.7]]
    assert study.specimens[0].half_height == 0.2


def test_configs_for_sets_size_names_and_vtk():
    study = Study(vtk=True)
    spec = Specimen("big one", 0.15, 0.15, 0.7)
    tm, sm = study.configs_for(spec)
    assert tm["size"] == sm["size"] == [0.15, 0.15, 0.7]
    assert (tm["output"], sm["output"]) == (TM_INPUT, SM_INPUT)
    assert tm["vtk"] is sm["vtk"] is True
    # both configurations are valid for the generators
    build_tm(tm)
    build_sm(sm)


def test_overrides_are_merged():
    study = Study(tm_overrides={"rh_env": 0.6}, sm_overrides={"engngmodel": {"rtolv": 1e-4}})
    tm, sm = study.configs_for(study.specimens[0])
    assert tm["rh_env"] == 0.6
    assert sm["engngmodel"]["rtolv"] == 1e-4
    assert sm["engngmodel"]["lstype"] == 4       # other keys of the table kept
    assert study.nsteps() == len(tm["times"]) == 35


def test_deep_merge_does_not_modify_base():
    base = {"a": {"b": 1, "c": 2}}
    merged = deep_merge(base, {"a": {"b": 5}})
    assert merged == {"a": {"b": 5, "c": 2}} and base == {"a": {"b": 1, "c": 2}}


def test_save_load_roundtrip(tmp_path):
    study = Study(vtk=True, experiments=["exp.csv"], tm_overrides={"rh_env": 0.6},
                  experiment_links={"exp.csv::small": "small 100x100x400"})
    study.specimens.append(Specimen("third", 0.2, 0.2, 0.8, enabled=False))
    study.save(tmp_path / "s.json")
    assert Study.load(tmp_path / "s.json") == study


def test_dirname_is_safe():
    assert Specimen("small 100x100/400", 0.1, 0.1, 0.4).dirname == "small_100x100_400"
