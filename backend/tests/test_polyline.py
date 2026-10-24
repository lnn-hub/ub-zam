from app import polyline


def test_decode_google_reference_example():
    # Google-ийн баримт бичгийн жишээ (precision 5)
    points = polyline.decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    assert points == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_roundtrip_precision6():
    points = [(47.9188, 106.9176), (47.91, 106.915123), (47.887, 106.912)]
    assert polyline.decode(polyline.encode(points)) == points
