"""Web image sourcing: licence filtering, relevance and attribution.

No network calls here. The search itself is exercised against real Commons only in
manual verification; the rules that decide what may be stored are pure functions so
they can be tested deterministically.
"""

from __future__ import annotations

from app.ai import web_images
from app.ai.web_images import WebImage, licence_is_acceptable


def _image(title: str, licence: str = "CC BY-SA 4.0", author: str = "A. Photographer", width: int = 1200) -> WebImage:
    return WebImage(
        title=title,
        description="",
        url="https://example.org/full.jpg",
        thumb_url="https://example.org/thumb.jpg",
        page_url="https://commons.wikimedia.org/wiki/File:Example.jpg",
        licence=licence,
        author=author,
        width=width,
        height=800,
    )


class TestLicenceFilter:
    def test_accepts_reusable_licences(self):
        for licence in (
            "CC0",
            "Public domain",
            "PD",
            "CC BY 4.0",
            "CC BY-SA 4.0",
            "cc by-sa 3.0",
            "CC BY 2.0",
        ):
            assert licence_is_acceptable(licence), licence

    def test_rejects_licences_that_do_not_permit_reuse(self):
        for licence in ("", None, "All rights reserved", "Fair use", "Non-free", "CC BY-NC 4.0"):
            assert not licence_is_acceptable(licence), licence

    def test_unknown_licence_is_not_stored(self):
        assert not licence_is_acceptable("see file page")


class TestRelevance:
    def test_prefers_a_photograph_of_the_topic(self):
        topic = "photosynthesis"
        on_topic = _image("Photosynthesis in action.jpg")
        unrelated = _image("Seawifs global biosphere.jpg")
        assert web_images._relevance(on_topic, topic) > web_images._relevance(unrelated, topic)

    def test_penalises_charts_and_maps(self):
        topic = "water cycle"
        photo = _image("Water cycle in a jar.jpg")
        chart = _image("Water Cycle chart.png")
        assert web_images._relevance(photo, topic) > web_images._relevance(chart, topic)

    def test_prefers_landscape_orientation(self):
        topic = "leaf"
        landscape = _image("Leaf close up.jpg")
        portrait = WebImage(
            title="Leaf close up.jpg",
            description="",
            url="",
            thumb_url="",
            page_url="",
            licence="CC BY 4.0",
            author="x",
            width=600,
            height=1200,
        )
        assert web_images._relevance(landscape, topic) > web_images._relevance(portrait, topic)


class TestAttribution:
    def test_credit_names_author_and_licence(self):
        image = _image("Leaf.jpg", licence="CC BY-SA 4.0", author="Jane Doe")
        assert "Jane Doe" in image.credit
        assert "CC BY-SA 4.0" in image.credit
        assert "Wikimedia Commons" in image.credit

    def test_missing_author_is_stated_not_invented(self):
        image = _image("Leaf.jpg", author="")
        assert "Unknown author" in image.credit


class TestParsing:
    def test_parses_a_commons_page_into_an_image(self):
        page = {
            "title": "File:Leaf macro.jpg",
            "index": 1,
            "imageinfo": [
                {
                    "url": "https://upload.wikimedia.org/full.jpg",
                    "thumburl": "https://upload.wikimedia.org/thumb.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Leaf_macro.jpg",
                    "thumbwidth": 1024,
                    "thumbheight": 768,
                    "extmetadata": {
                        "LicenseShortName": {"value": "CC BY-SA 4.0"},
                        "Artist": {"value": '<a href="/wiki/User:X">Jane Doe</a>'},
                        "ImageDescription": {"value": "A leaf &amp; sunlight"},
                    },
                }
            ],
        }
        image = web_images._from_page(page)
        assert image is not None
        assert image.title == "Leaf macro.jpg"
        assert image.licence == "CC BY-SA 4.0"
        assert image.author == "Jane Doe"
        assert "&" in image.description

    def test_rejects_a_page_without_an_acceptable_licence(self):
        page = {
            "title": "File:Logo.png",
            "imageinfo": [
                {
                    "url": "https://upload.wikimedia.org/logo.png",
                    "thumburl": "https://upload.wikimedia.org/thumb.png",
                    "extmetadata": {"LicenseShortName": {"value": "All rights reserved"}},
                }
            ],
        }
        assert web_images._from_page(page) is None

    def test_rejects_a_page_with_no_image(self):
        assert web_images._from_page({"title": "File:Nothing.jpg", "imageinfo": [{}]}) is None
