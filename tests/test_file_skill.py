from pathlib import Path

from jarvis.skills.file_skill import FileSkill


def make_skill(tmp_path: Path, opened: list[Path] | None = None) -> FileSkill:
    desktop = tmp_path / "Desktop"
    downloads = tmp_path / "Downloads"
    documents = tmp_path / "Documents"
    for directory in (desktop, downloads, documents):
        directory.mkdir()
    return FileSkill(
        {"desktop": desktop, "downloads": downloads, "documents": documents},
        opener=(opened if opened is not None else []).append,
    )


def test_open_download_directory(tmp_path: Path) -> None:
    opened: list[Path] = []
    skill = make_skill(tmp_path, opened)
    match = skill.match("打开下载文件夹")

    result = skill.execute("打开下载文件夹", **match.extracted_parameters)

    assert result.success is True
    assert opened == [(tmp_path / "Downloads").resolve()]


def test_search_pdf_is_limited_to_selected_directory(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    desktop_pdf = tmp_path / "Desktop" / "resume.pdf"
    downloads_pdf = tmp_path / "Downloads" / "other.pdf"
    outside_pdf = tmp_path / "outside.pdf"
    desktop_pdf.write_text("resume", encoding="utf-8")
    downloads_pdf.write_text("other", encoding="utf-8")
    outside_pdf.write_text("outside", encoding="utf-8")

    match = skill.match("查找桌面上的 PDF")
    result = skill.execute("查找桌面上的 PDF", **match.extracted_parameters)

    assert result.success is True
    assert result.data["paths"] == [str(desktop_pdf.resolve())]
    assert str(outside_pdf.resolve()) not in result.data["paths"]


def test_open_named_file(tmp_path: Path) -> None:
    opened: list[Path] = []
    skill = make_skill(tmp_path, opened)
    plan = tmp_path / "Documents" / "项目计划书.txt"
    plan.write_text("content", encoding="utf-8")
    match = skill.match("打开名为项目计划书的文件")

    result = skill.execute("打开名为项目计划书的文件", **match.extracted_parameters)

    assert result.success is True
    assert opened == [plan.resolve()]


def test_dangerous_path_is_rejected(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")

    result = skill.execute(
        "ignored",
        operation="open_file",
        query=str(outside.resolve()),
        directory_key=None,
    )

    assert result.success is False
    assert "不在允许范围" in result.message


def test_missing_file_returns_failure(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    result = skill.execute(
        "ignored", operation="open_file", query="不存在", directory_key=None
    )

    assert result.success is False
    assert "未找到" in result.message
