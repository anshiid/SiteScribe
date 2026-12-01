from app.services.ingestion.chunking import chunk_text


def test_empty_text_has_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("  \n\n  ") == []


def test_short_text_is_one_chunk():
    assert chunk_text("Hello world.") == ["Hello world."]


def test_long_text_splits_with_overlap():
    text = " ".join(f"Sentence number {i} ends here." for i in range(200))
    chunks = chunk_text(text, size=500, overlap=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 600 for chunk in chunks)
    assert chunks[0].split()[-1] in chunks[1][:200]


def test_text_without_spaces_is_hard_split():
    chunks = chunk_text("x" * 5000, size=1000, overlap=100)
    assert len(chunks) > 1
    assert max(len(chunk) for chunk in chunks) <= 1100


def test_arabic_sentences_are_split():
    sentence = "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645\u061f "
    chunks = chunk_text(sentence * 300, size=500, overlap=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 600 for chunk in chunks)
