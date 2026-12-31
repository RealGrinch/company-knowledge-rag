from company_knowledge_rag.cli import main


def test_cli_index_and_ask(settings, capsys) -> None:
    assert main(["index", str(settings.data_dir)]) == 0
    captured = capsys.readouterr()
    assert "Проиндексировано" in captured.out

    assert main(["ask", "Сколько", "дней", "ежегодного", "отпуска", "положено", "сотруднику?"]) == 0
    asked = capsys.readouterr()
    assert "28" in asked.out

    assert main(["sources"]) == 0
    sources = capsys.readouterr()
    assert "01-polozhenie-ob-otpuskah.md" in sources.out


def test_cli_demo(settings, capsys) -> None:
    assert main(["demo"]) == 0
    captured = capsys.readouterr()
    assert "Демо-корпус" in captured.out
    assert "28" in captured.out
    assert "нет достаточных сведений" in captured.out
