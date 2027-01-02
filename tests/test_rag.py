def test_vacation_answer_cites_policy(kb) -> None:
    answer = kb.ask("Сколько дней ежегодного отпуска положено сотруднику?")
    assert answer.refused is False
    assert "28" in answer.text
    assert answer.citations
    assert any("otpuskah" in item.filename for item in answer.citations)


def test_price_answer_uses_spreadsheet(kb) -> None:
    answer = kb.ask("Сколько стоит внедрение базы знаний?")
    assert answer.refused is False
    assert "180000" in answer.text or "180 000" in answer.text
    assert any(item.filename.endswith(".xlsx") for item in answer.citations)


def test_remote_work_from_another_city(kb) -> None:
    answer = kb.ask("Можно ли работать удалённо из другого города?")
    assert answer.refused is False
    assert "согласован" in answer.text.lower()


def test_unknown_question_is_refused(kb) -> None:
    answer = kb.ask("Какой курс доллара будет завтра?")
    assert answer.refused is True
    assert "нет достаточных сведений" in answer.text


def test_sources_list_sample_files(kb) -> None:
    names = {item["filename"] for item in kb.sources()}
    assert "01-polozhenie-ob-otpuskah.md" in names
    assert "03-prajs-list.xlsx" in names
    assert "04-faq-klientov.pdf" in names
    assert "README.md" not in names
    assert "07-rukovodstvo-printer-x.md" in names
