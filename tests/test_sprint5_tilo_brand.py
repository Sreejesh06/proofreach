"""Sprint 5 (v1.2.0) tilo.so Risograph + Bauhaus brand assets, SVG security, and motion script tests."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from src.config import ROOT
from src.slop_guard import detect_slop

SVG_FILES = (
    "icon.svg",
    "logo-dark.svg",
    "logo-light.svg",
    "banner-dark.svg",
    "banner-light.svg",
    "architecture.svg",
)

FORBIDDEN_LEGACY_HEX = ("#09090b", "#111113", "#2563eb", "#27272a", "'inter'", "jetbrains mono")


def _extract_svg_text(svg_content: str) -> str:
    root = ET.fromstring(svg_content)
    chunks: list[str] = []
    aria = root.attrib.get("aria-label", "").strip()
    if aria:
        chunks.append(aria)
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag in ("text", "tspan") and elem.text and elem.text.strip():
            chunks.append(elem.text.strip())
    return "\n".join(chunks)


def test_all_brand_svgs_parse_valid_xml_and_zero_xss_or_external_urls():
    assets_dir = ROOT / "assets"
    for name in SVG_FILES:
        path = assets_dir / name
        assert path.is_file(), f"Missing {path}"
        raw = path.read_text(encoding="utf-8")
        root = ET.fromstring(raw)

        lower_no_xmlns = raw.lower().replace('xmlns="http://www.w3.org/2000/svg"', "")
        assert "<script" not in lower_no_xmlns, f"<script> found in {name}"
        assert "javascript:" not in lower_no_xmlns, f"javascript: URI found in {name}"
        assert "http://" not in lower_no_xmlns, f"External http:// URL found in {name}"
        assert "https://" not in lower_no_xmlns, f"External https:// URL found in {name}"

        for elem in root.iter():
            tag_name = elem.tag.rsplit("}", 1)[-1].lower()
            assert tag_name not in ("script", "foreignobject", "iframe"), f"Forbidden tag <{tag_name}> in {name}"
            for attr_k, attr_v in elem.attrib.items():
                clean_k = attr_k.rsplit("}", 1)[-1].lower()
                assert not clean_k.startswith("on"), f"Event handler {attr_k} in {name}"
                assert "javascript:" not in attr_v.lower(), f"javascript: attribute in {name}"


def test_zero_orphaned_legacy_dark_saas_tokens_in_brand_assets_and_demo_script():
    assets_dir = ROOT / "assets"
    for name in SVG_FILES:
        lower = (assets_dir / name).read_text(encoding="utf-8").lower()
        for legacy in FORBIDDEN_LEGACY_HEX:
            assert legacy not in lower, f"Legacy token {legacy!r} leaked in assets/{name}"
        # Confirm tilo.so DNA tokens are present
        assert any(tok in lower for tok in ("#f0e9d8", "#12110f", "#141412", "#efe8d6")), name

    demo_script = (ROOT / "scripts" / "render_demo_video.py").read_text(encoding="utf-8").lower()
    for legacy in ("#09090b", "#111113", "#2563eb", "#27272a", "'inter'", "'jetbrains mono'", "/users/", ".gemini"):
        assert legacy not in demo_script, f"Legacy or host-local token {legacy!r} leaked in scripts/render_demo_video.py"
    assert "atkinson hyperlegible next" in demo_script
    assert "atkinson hyperlegible mono" in demo_script
    assert "solve_cubic_bezier(0.22, 0.70, 0.20, 1.0" in demo_script


def test_banner_architecture_social_and_gif_dimensions_and_icon_grid():
    assets_dir = ROOT / "assets"

    for bname in ("banner-dark.svg", "banner-light.svg"):
        root = ET.fromstring((assets_dir / bname).read_text(encoding="utf-8"))
        assert root.attrib.get("viewBox") == "0 0 1280 420"
        assert root.attrib.get("width") == "1280"
        assert root.attrib.get("height") == "420"

    arch_raw = (assets_dir / "architecture.svg").read_text(encoding="utf-8")
    assert 'viewBox="0 0 32 32"' in arch_raw
    assert 'stroke-width="1.6"' in arch_raw
    for stage_node in (">01<", ">02<", ">03<", ">04<"):
        assert stage_node in arch_raw

    social_png = assets_dir / "social-preview.png"
    assert social_png.is_file()
    header = social_png.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", header[16:24])
    assert (w, h) == (1280, 640)

    gif_path = assets_dir / "demo-preview.gif"
    assert gif_path.is_file()
    gif_size = gif_path.stat().st_size
    assert 50_000 < gif_size < 4 * 1024 * 1024, f"demo-preview.gif size {gif_size} out of (<4MB) bounds"


def test_brand_svg_copy_has_zero_ai_slop_findings():
    assets_dir = ROOT / "assets"
    for name in SVG_FILES:
        raw = (assets_dir / name).read_text(encoding="utf-8")
        assert "\u2014" not in raw, f"Em-dash found in {name}"
        text_dump = _extract_svg_text(raw)
        findings = detect_slop(text_dump, context="short")
        assert findings == [], f"Slop findings in {name}: {findings}"
