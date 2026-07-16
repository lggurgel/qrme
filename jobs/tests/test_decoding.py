from jobs.decoding import extract_payloads

from .conftest import PIX_PAYLOAD, PIX_PAYLOAD_2, pdf_with_qr


def test_single_qr_png(single_qr_png):
    assert extract_payloads(single_qr_png, "image", 10) == [(1, PIX_PAYLOAD)]


def test_multi_page_pdf_tags_pages(multi_qr_pdf):
    assert extract_payloads(multi_qr_pdf, "pdf", 10) == [(1, PIX_PAYLOAD), (2, PIX_PAYLOAD_2)]


def test_rotated_image_still_decodes(rotated_jpeg):
    assert extract_payloads(rotated_jpeg, "image", 10) == [(1, PIX_PAYLOAD)]


def test_low_dpi_still_decodes(low_dpi_png):
    assert extract_payloads(low_dpi_png, "image", 10) == [(1, PIX_PAYLOAD)]


def test_binary_payload_nul_is_sanitized(binary_qr_png):
    [(page, payload)] = extract_payloads(binary_qr_png, "image", 10)
    assert page == 1
    assert "\x00" not in payload
    assert "\ufffd" in payload


def test_no_qr_returns_empty(no_qr_pdf):
    assert extract_payloads(no_qr_pdf, "pdf", 10) == []


def test_identical_payloads_are_deduped():
    data = pdf_with_qr([[PIX_PAYLOAD, PIX_PAYLOAD], [PIX_PAYLOAD]])
    assert extract_payloads(data, "pdf", 10) == [(1, PIX_PAYLOAD)]


def test_page_cap_is_respected():
    data = pdf_with_qr([[PIX_PAYLOAD_2], [PIX_PAYLOAD]])
    assert extract_payloads(data, "pdf", 1) == [(1, PIX_PAYLOAD_2)]
