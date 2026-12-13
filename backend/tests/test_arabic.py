from datetime import date
from types import SimpleNamespace

from app.services.arabic import fold_arabic, risk_words
from app.services.extraction.dates import _plausible, resolve_due
from app.services.extraction.owners import match_owner, normalize_name, owner_from_text
from app.services.extraction.verify import has_risk_language

REF = date(2026, 11, 2)
MEMBERS = [SimpleNamespace(full_name="أحمد خان"), SimpleNamespace(full_name="سارة علي")]


def test_fold_arabic_unifies_spellings():
    assert fold_arabic("أحمد") == fold_arabic("احمد") == "احمد"
    assert fold_arabic("مُحَمَّد") == "محمد"
    assert fold_arabic("سارة") == fold_arabic("ساره")
    assert fold_arabic("\u0662\u0660\u0662\u0666") == "2026"
    assert fold_arabic("Steel 7 December") == "Steel 7 December"


def test_risk_lexicon_loaded():
    assert len(risk_words()) > 50


def test_names_match_across_spellings_and_prefixes():
    assert normalize_name("أحمد") == normalize_name("احمد")
    assert normalize_name("Ahmed Khan") == "ahmed khan"
    assert match_owner("احمد", MEMBERS) is MEMBERS[0]
    assert owner_from_text("سيسلم التقرير لأحمد", MEMBERS) is MEMBERS[0]
    assert owner_from_text("وسارة ستراجع الخطة", MEMBERS) is MEMBERS[1]


def test_gulf_month_dates():
    assert resolve_due("بحلول 13 نوفمبر 2026", REF) == date(2026, 11, 13)
    assert resolve_due("7 ديسمبر 2026", REF) == date(2026, 12, 7)
    assert resolve_due("\u0661\u0663 نوفمبر \u0662\u0660\u0662\u0666", REF) == date(2026, 11, 13)


def test_levant_month_dates_are_not_silently_wrong():
    assert resolve_due("13 تشرين الثاني 2026", REF) == date(2026, 11, 13)
    assert resolve_due("7 كانون الأول 2026", REF) == date(2026, 12, 7)
    assert resolve_due("20 أيلول 2027", REF) == date(2027, 9, 20)


def test_english_and_relative_dates_unchanged():
    assert resolve_due("13 November 2026", REF) == date(2026, 11, 13)
    assert resolve_due("غدا", REF) == date(2026, 11, 3)


def test_wrong_day_in_arabic_text_is_rejected():
    assert _plausible(date(2026, 11, 2), "13 شهر 2026") is False
    assert _plausible(date(2026, 11, 13), "13 نوفمبر 2026") is True
    assert _plausible(date(2026, 11, 2), "13 November 2026") is True


def test_arabic_risk_language():
    assert has_risk_language("قد يتأخر تسليم الحديد بسبب ازدحام الميناء")
    assert has_risk_language("السقالات الشرقية تفتقر إلى حماية الحواف")
    assert has_risk_language("لم تتم الموافقة على رخصة البناء بعد")
    assert has_risk_language("التأخير في التسليم يهدد الجدول")
    assert not has_risk_language("ستبدأ سارة تركيب الهيكل الفولاذي في 14 ديسمبر 2026.")
    assert not has_risk_language("لا يمكن بدء التنقيب إلا بعد اكتمال المسح")


def test_english_risk_language_unchanged():
    assert has_risk_language("Steel delivery may be delayed by two weeks")
    assert not has_risk_language("Sara will begin steel frame erection on 14 December 2026")

def test_tokens_ignore_vowel_marks_and_alef_variants():
    from app.services.extraction.verify import coverage, quote_supported

    assert coverage("أحمد", "سيقدم احمد الطلب") == 1.0
    assert quote_supported("ستبدأ سارةُ أعمالَ الحفر", "ستبدأ سارة أعمال الحفر في 23 نوفمبر")


def test_title_coverage_ignores_article_and_filler_words():
    from app.services.extraction.verify import title_coverage

    assert title_coverage("الحصول على موافقة رخصة البناء", "قبل الموافقة على رخصة البناء") >= 0.7
    assert title_coverage("Receive the steel delivery on site", "until the steel delivery is complete") >= 0.4

def test_hedged_sentences_are_detected():
    from app.services.extraction.verify import is_hedged

    assert is_hedged("Steel delivery may be delayed by two weeks")
    assert is_hedged("Delivery could slip")
    assert not is_hedged("Ahmed will submit the application by 5 May 2026")
    assert is_hedged("قد يتأخر تسليم الحديد أسبوعين بسبب ازدحام الميناء")
    assert not is_hedged("ستبدأ سارة أعمال الحفر في 23 نوفمبر 2026")


def test_dependency_cue_required():
    from app.services.extraction.verify import has_dependency_cue

    assert has_dependency_cue("Excavation can only start after the site survey is complete")
    assert has_dependency_cue("Piling work cannot start until the building permit is approved")
    assert not has_dependency_cue("Ahmed will submit the building permit application by 13 November 2026")
    assert has_dependency_cue("لا يمكن بدء أعمال الحفر إلا بعد اكتمال مسح الموقع")
    assert has_dependency_cue("مما يعطل أعمال الخوازيق")
    assert not has_dependency_cue("سيقدم أحمد طلب رخصة البناء بحلول 13 نوفمبر 2026")


def test_refusal_follows_the_question_language():
    from app.services.qa.answering import NOT_FOUND_MESSAGE, refusal

    assert refusal("How many floors?") == NOT_FOUND_MESSAGE
    arabic = refusal("كم طابقا سيكون في البرج؟")
    assert arabic != NOT_FOUND_MESSAGE and "المشروع" in arabic


def test_best_prerequisite_prefers_the_task_the_quote_names():
    from app.services.extraction.dependencies import _best_prerequisite

    titles = {1: "بدء أعمال الخوازيق", 2: "تقديم طلب رخصة البناء", 3: "الحصول على موافقة رخصة البناء"}
    quote = "لا يمكن البدء في أعمال الخوازيق قبل الموافقة على رخصة البناء"
    assert _best_prerequisite(1, quote, titles)[0] == 3

def test_best_prerequisite_prefers_approval_over_application():
    from app.services.extraction.dependencies import _best_prerequisite

    titles = {1: "بدء أعمال الخوازيق", 2: "يقدم طلب رخصة البناء", 3: "يحصل أحمد على موافقة رخصة البناء"}
    quote = "لا يمكن البدء في أعمال الخوازيق قبل الموافقة على رخصة البناء"
    best, score = _best_prerequisite(1, quote, titles)
    assert best == 3 and score >= 0.55