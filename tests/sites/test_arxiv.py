from webread.sites import arxiv


def test_abstract_becomes_pdf():
    assert arxiv.rewrite("https://arxiv.org/abs/1706.03762") == "https://arxiv.org/pdf/1706.03762"


def test_version_and_query_kept_clean():
    assert arxiv.rewrite("https://arxiv.org/abs/1706.03762v7?context=cs") == (
        "https://arxiv.org/pdf/1706.03762v7"
    )
    assert arxiv.rewrite("https://www.arxiv.org/abs/2401.00001/") == (
        "https://arxiv.org/pdf/2401.00001"
    )


def test_old_style_ids_and_other_pages():
    assert arxiv.rewrite("https://arxiv.org/abs/hep-th/9901001") == (
        "https://arxiv.org/pdf/hep-th/9901001"
    )
    assert arxiv.rewrite("https://arxiv.org/pdf/1706.03762") is None
    assert arxiv.rewrite("https://arxiv.org/list/cs.AI/recent") is None
