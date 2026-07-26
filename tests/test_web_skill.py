from jarvis.skills.web_skill import WebSkill


def make_skill(opened: list[str]) -> WebSkill:
    return WebSkill(
        search_url="https://example.com/search?q={query}",
        known_sites={"github": "https://github.com"},
        opener=lambda url: not opened.append(url),
    )


def test_search_opens_encoded_query() -> None:
    opened: list[str] = []
    skill = make_skill(opened)
    match = skill.match("搜索 SQL 窗口函数")

    result = skill.execute("搜索 SQL 窗口函数", **match.extracted_parameters)

    assert result.success is True
    assert opened == ["https://example.com/search?q=SQL+%E7%AA%97%E5%8F%A3%E5%87%BD%E6%95%B0"]


def test_known_site_opens_in_default_browser() -> None:
    opened: list[str] = []
    skill = make_skill(opened)
    match = skill.match("打开 GitHub")

    result = skill.execute("打开 GitHub", **match.extracted_parameters)

    assert result.success is True
    assert opened == ["https://github.com"]


def test_non_http_url_is_rejected_without_opening_browser() -> None:
    opened: list[str] = []
    result = make_skill(opened).execute(
        "ignored", operation="open_url", url="file:///C:/secret.txt"
    )

    assert result.success is False
    assert opened == []
