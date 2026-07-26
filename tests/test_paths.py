from pathlib import Path

import pytest

from jarvis.utils.paths import build_allowed_directories, require_allowed_path


def test_build_known_directories_from_home(tmp_path: Path) -> None:
    directories = build_allowed_directories(
        ["Desktop", "Downloads", "Documents"], home=tmp_path
    )

    assert directories["desktop"] == (tmp_path / "Desktop").resolve()
    assert directories["downloads"] == (tmp_path / "Downloads").resolve()


def test_path_containment_rejects_outside_file(tmp_path: Path) -> None:
    allowed = (tmp_path / "allowed").resolve()
    allowed.mkdir()
    inside = allowed / "file.txt"
    outside = tmp_path / "outside.txt"

    assert require_allowed_path(inside, (allowed,)) == inside.resolve()
    with pytest.raises(PermissionError):
        require_allowed_path(outside, (allowed,))
