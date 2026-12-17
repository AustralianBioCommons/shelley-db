"""Tests for shelley_db.tags (conda-style ordering of container tags)."""

import pytest

from shelley_db import tags as sh_tags


@pytest.mark.parametrize(
    ("raw", "version", "build"),
    [
        ("1.21--h50ea8bc_3", "1.21", "h50ea8bc_3"),
        ("1.4.1", "1.4.1", None),
        ("v1.0--0", "1.0", "0"),
        ("v.1.1.0--r1", "1.1.0", "r1"),
        ("vcf2maf", "vcf2maf", None),  # a leading v that is not a version prefix stays
    ],
)
def test_version_and_build(raw: str, version: str, build: str | None) -> None:
    tag = sh_tags.Tag(raw)
    got = (tag.version, tag.build)
    expect = (version, build)
    assert got == expect


@pytest.mark.parametrize(
    ("requested", "expect"),
    [
        ("1.10--h2e538c0_3", True),
        ("1.10", True),
        ("1.1", False),  # prefix matching made 1.1 look installed
        ("1", False),
    ],
)
def test_matches_exact_tag_or_version_never_prefix(
    requested: str, expect: bool
) -> None:
    got = sh_tags.Tag("1.10--h2e538c0_3").matches(requested)
    assert got == expect


@pytest.mark.parametrize(("raw", "requested"), [("v1.0--0", "1.0"), ("1.0--0", "v1.0")])
def test_matches_ignores_leading_v(raw: str, requested: str) -> None:
    assert sh_tags.Tag(raw).matches(requested)


@pytest.mark.parametrize(
    ("raw", "expect"),
    [
        ("1.21--h50ea8bc_3", True),
        ("latest--0", False),
        ("broken--0", False),
        ("date.2011_11_26--0", False),
        ("_1.1--py27_0", False),  # conda cannot parse it
    ],
)
def test_is_release(raw: str, expect: bool) -> None:
    got = sh_tags.Tag(raw).is_release
    assert got == expect


def test_non_versions_sort_below_any_release() -> None:
    assert sh_tags.Tag("latest--0") < sh_tags.Tag("0.0.1--0")
    got = sh_tags.newest_first([sh_tags.Tag("broken--0"), sh_tags.Tag("0.1--0")])[0].raw
    expect = "0.1--0"
    assert got == expect


def test_newest_build_wins_within_a_version() -> None:
    got = max(sh_tags.Tag("1.5--h577a1d6_0"), sh_tags.Tag("1.5--h577a1d6_1")).raw
    expect = "1.5--h577a1d6_1"
    assert got == expect


def test_equality_is_by_full_tag() -> None:
    assert sh_tags.Tag("1.0--0") == sh_tags.Tag("1.0--0")
    assert sh_tags.Tag("1.0--0") != sh_tags.Tag("1.0--1")
    assert sh_tags.Tag("1.0--0").same_version(sh_tags.Tag("v1.0--3"))
    assert len({sh_tags.Tag("1.0--0"), sh_tags.Tag("1.0--0")}) == 1


def test_newest_first_orders_conda_versions() -> None:
    raws = ["1.9--0", "1.10--0", "1.10.1--0", "1.2--1", "1.10--1"]
    got = [t.raw for t in sh_tags.newest_first([sh_tags.Tag(r) for r in raws])]
    expect = ["1.10.1--0", "1.10--1", "1.10--0", "1.9--0", "1.2--1"]
    assert got == expect


@pytest.mark.parametrize(
    ("tool", "expect"),
    [
        ("mulled-v2-abc123", True),
        ("Mulled-v1-abc123", True),
        ("samtools", False),
    ],
)
def test_is_unordered(tool: str, expect: bool) -> None:
    got = sh_tags.is_unordered(tool)
    assert got == expect
