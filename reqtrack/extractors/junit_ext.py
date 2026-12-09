"""Extracteur JUnit XML (SDD_REQTRACK_FR_0150_a).

Chaque cas de test est rendu en lignes normalisées capturables par expressions régulières :

    [testsuite] <nom de la suite>
    [testcase] <classname>::<name>
    [verdict] passed|failed|error|skipped
    [time] <secondes>
    [message] <message>              (si présent)
    [property] <nom> = <valeur>      (pour chaque propriété)
    <ligne vide>
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from ..core.model import Location, TextBuilder, TextSource


def _one_line(text: str | None) -> str:
    return " ".join((text or "").split())


def case_verdict(case: ET.Element) -> tuple[str, str]:
    """Verdict JUnit d'un ``testcase`` et message associé."""
    for tag, verdict in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
        node = case.find(tag)
        if node is not None:
            return verdict, _one_line(node.get("message") or node.text)
    return "passed", ""


def case_properties(case: ET.Element) -> list[tuple[str, str]]:
    return [(p.get("name", ""), p.get("value", p.text or ""))
            for p in case.findall("properties/property")]


def iter_cases(root: ET.Element):
    """(suite, testcase) pour chaque cas, racine ``testsuites`` ou ``testsuite``."""
    for suite in root.iter("testsuite"):
        for case in suite.findall("testcase"):
            yield suite, case


def parse_junit(path: Path) -> ET.Element:
    with open(path, "rb") as fh:  # lecture seule
        return ET.parse(fh).getroot()


def extract_junit(path: Path, options: dict) -> TextSource:
    root = parse_junit(path)
    builder = TextBuilder()
    for rank, (suite, case) in enumerate(iter_cases(root), start=1):
        loc = Location(line=rank)
        verdict, message = case_verdict(case)
        builder.add(f"[testsuite] {suite.get('name', '')}", loc)
        builder.add(f"[testcase] {case.get('classname', '')}::{case.get('name', '')}", loc)
        builder.add(f"[verdict] {verdict}", loc)
        builder.add(f"[time] {case.get('time', '')}", loc)
        if message:
            builder.add(f"[message] {message}", loc)
        for name, value in case_properties(case):
            builder.add(f"[property] {name} = {value}", loc)
        builder.add("", loc)
    return builder.build()
