import pytest

from tools.release import archive_version, read_archive_name


@pytest.mark.parametrize("raw,expected", [
    ("0.5a0.dev0", "0.5-alpha-SNAPSHOT"),
    ("0.5a0", "0.5-alpha"),
    ("0.5a2", "0.5-alpha2"),
    ("0.5b1.dev0", "0.5-beta1-SNAPSHOT"),
    ("1.0rc0", "1.0-rc"),
    ("1.0rc2", "1.0-rc2"),
    ("1.2.3", "1.2.3"),
])
def test_archive_version_mapping(raw, expected):
    assert archive_version(raw) == expected


def test_read_archive_name_matches_pyproject():
    assert read_archive_name() == "CommuniCore-0.5-alpha-SNAPSHOT"
