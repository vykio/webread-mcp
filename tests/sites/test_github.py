from webread.sites import github


def test_blob_becomes_raw_file():
    assert (
        github.rewrite("https://github.com/psf/requests/blob/main/README.md")
        == "https://raw.githubusercontent.com/psf/requests/main/README.md"
    )


def test_nested_path_and_fragment():
    assert (
        github.rewrite("https://github.com/a/b/blob/v1.2/src/x/y.py#L10-L20")
        == "https://raw.githubusercontent.com/a/b/v1.2/src/x/y.py"
    )


def test_other_github_pages_untouched():
    for url in (
        "https://github.com/psf/requests",
        "https://github.com/psf/requests/issues/1",
        "https://github.com/psf/requests/tree/main/src",
        "https://gitlab.com/a/b/blob/main/README.md",
    ):
        assert github.rewrite(url) is None
