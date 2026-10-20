from next_release_version import next_release_tag


def test_first_release_starts_at_zero_one_zero():
    assert next_release_tag([], []) == "v0.1.0"


def test_increments_highest_semantic_version_patch():
    tags = ["v1.2.9", "v1.10.0", "v1.3.12", "preview", "v2.0.0-rc1"]
    assert next_release_tag(tags, []) == "v1.10.1"


def test_skips_commits_that_already_have_a_release_tag():
    assert next_release_tag(["v0.1.0"], ["v0.1.0"]) == ""


def test_ignores_unrelated_tags_on_head():
    assert next_release_tag(["v0.1.0"], ["snapshot"]) == "v0.1.1"
