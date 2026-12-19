# -*- coding: utf-8 -*-
from archive_ai import org_units as ou


def test_split_and_compose():
    lv = ou.split_sender("وزارة الموارد النموذجية - الهيأة العامة للمشاريع النموذجية - قسم التخطيط")
    assert lv == {"ministry": "وزارة الموارد النموذجية",
                  "directorate": "الهيأة العامة للمشاريع النموذجية", "section": "قسم التخطيط"}
    assert ou.compose(lv) == "وزارة الموارد النموذجية - الهيأة العامة للمشاريع النموذجية - قسم التخطيط"
    assert ou.sender_type(lv) == "قسم"
    assert ou.sender_type({"directorate": "دائرة س"}) == "دائرة"
    assert ou.sender_type({}) is None


def test_unclassified_part_goes_to_next_free_level():
    assert ou.split_sender("مديرية الاختبار - الشعبة الفنية - وحدة الصيانة") == {
        "directorate": "مديرية الاختبار", "division": "الشعبة الفنية", "unit": "وحدة الصيانة"}
    assert ou.split_sender("قسم التخطيط - المتابعة") == {"section": "قسم التخطيط",
                                                        "division": "المتابعة"}
    assert ou.split_sender("") == {}


def test_match_known_names_normalizes_hamza_and_ta():
    units = {"directorate": ["الهيئة العامة للمشاريع النموذجية"], "section": ["قسم التخطيط والمتابعة"]}
    lv = ou.match_levels("الهيأة العامة للمشاريع النموذجيه - قسم التخطيط", units)
    assert lv["directorate"] == "الهيئة العامة للمشاريع النموذجية"
    assert lv["section"] == "قسم التخطيط"              # تشابه أقل من العتبة ← يبقى كما ورد


def test_learn_and_config():
    units = ou.units_from_config({})
    assert units["ministry"] == [ou.DEFAULT_MINISTRY]
    assert ou.learn(units, {"section": "قسم س", "ministry": "وزارة الموارد المائيه"}) is True
    assert units["section"] == ["قسم س"] and units["ministry"] == [ou.DEFAULT_MINISTRY]
    assert ou.learn(units, {"section": "قسم س"}) is False
    cfg = {"org_units": {"unit": ["وحدة أ", "", 3], "bogus": ["x"]}}
    assert ou.units_from_config(cfg)["unit"] == ["وحدة أ"]


def test_split_without_separator_and_with_slash():
    assert ou.split_sender("دائرة الموارد النموذجية قسم الصيانة") == {
        "directorate": "دائرة الموارد النموذجية", "section": "قسم الصيانة"}
    assert ou.split_sender("وزارة الموارد المائية / دائرة التخطيط / قسم الحسابات") == {
        "ministry": "وزارة الموارد المائية", "directorate": "دائرة التخطيط",
        "section": "قسم الحسابات"}
    # لا يُقسم عند كلمة مستوى أعلى داخل الاسم
    assert ou.split_sender("قسم شؤون الدائرة") == {"section": "قسم شؤون الدائرة"}
