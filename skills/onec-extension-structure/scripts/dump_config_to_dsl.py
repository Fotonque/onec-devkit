#!/usr/bin/env python3
"""
Read a 1C configuration dump directory and generate a reference DSL file
listing all objects as `borrowed` with their UUIDs, forms, and attribute
details — ready to use when building an extension.

Usage:
    python dump_config_to_dsl.py <dump_dir> [--output reference.1cdsl]
                                             [--filter Контрагенты,Номенклатура]
                                             [--sections Catalogs,Documents]
"""
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

DELIMITER = "§"
MD_NS  = "http://v8.1c.ru/8.3/MDClasses"
V8_NS  = "http://v8.1c.ru/8.1/data/core"
XR_NS  = "http://v8.1c.ru/8.3/xcf/readable"

# Sections we know how to parse, in desired output order
SECTIONS = [
    "Subsystems",
    "CommonModules",
    "Catalogs",
    "Documents",
    "DataProcessors",
    "Reports",
    "InformationRegisters",
    "AccumulationRegisters",
]
SECTION_TAG = {
    "Subsystems":          "Subsystem",
    "CommonModules":       "CommonModule",
    "Catalogs":            "Catalog",
    "Documents":           "Document",
    "DataProcessors":      "DataProcessor",
    "Reports":             "Report",
    "InformationRegisters":"InformationRegister",
    "AccumulationRegisters":"AccumulationRegister",
}
SECTION_DIR = {s: s for s in SECTIONS}  # dir name == section name


# ── XML helpers ──────────────────────────────────────────────────────────────

def md(name: str) -> str:
    return f"{{{MD_NS}}}{name}"

def v8(name: str) -> str:
    return f"{{{V8_NS}}}{name}"

def xr(name: str) -> str:
    return f"{{{XR_NS}}}{name}"

def parse_xml(path: Path) -> ET.Element | None:
    try:
        return ET.parse(str(path)).getroot()
    except Exception:
        return None

def get_text(el: ET.Element, *tags: str) -> str:
    cur = el
    for t in tags:
        cur = cur.find(t)
        if cur is None:
            return ""
    return (cur.text or "").strip()

def get_synonym(props: ET.Element) -> str:
    syn = props.find(md("Synonym"))
    if syn is None:
        return ""
    for item in syn.findall(v8("item")):
        lang = item.find(v8("lang"))
        content = item.find(v8("content"))
        if lang is not None and lang.text == "ru" and content is not None:
            return (content.text or "").strip()
    return ""


# ── Type conversion ───────────────────────────────────────────────────────────

def convert_type_node(type_node: ET.Element) -> str:
    """Convert a <Type> element to compact DSL notation."""
    tokens: list[str] = []
    str_qual: dict[str, str] = {}
    num_qual: dict[str, str] = {}
    date_fractions = ""

    for child in type_node:
        tag = child.tag.split("}")[-1]
        text = (child.text or "").strip()

        if tag == "Type":
            tokens.append(text)
        elif tag == "StringQualifiers":
            for sq in child:
                sq_tag = sq.tag.split("}")[-1]
                str_qual[sq_tag] = (sq.text or "").strip()
        elif tag == "NumberQualifiers":
            for nq in child:
                nq_tag = nq.tag.split("}")[-1]
                num_qual[nq_tag] = (nq.text or "").strip()
        elif tag == "DateQualifiers":
            date_fractions = get_text(child, v8("DateFractions")) if False else ""
            for dq in child:
                if dq.tag.split("}")[-1] == "DateFractions":
                    date_fractions = (dq.text or "").strip()

    parts: list[str] = []
    for token in tokens:
        bare = token.split(":")[-1]  # strip namespace prefix
        if bare == "string":
            length = str_qual.get("Length", "")
            if length and length != "0":
                parts.append(f"String({length})")
            else:
                parts.append("String")
        elif bare == "decimal":
            digits = num_qual.get("Digits", "")
            frac = num_qual.get("FractionDigits", "0")
            if digits:
                parts.append(f"Number({digits},{frac})")
            else:
                parts.append("Number")
        elif bare == "boolean":
            parts.append("Boolean")
        elif bare == "dateTime":
            parts.append("Date")
        elif bare == "binary":
            parts.append("ValueStorage")
        else:
            # cfg:CatalogRef.Name → CatalogRef.Name
            # cfg:DefinedType.Name → DefinedType.Name
            parts.append(bare)

    return ",".join(parts) if parts else "String"


def get_fill_checking(props: ET.Element) -> str:
    fc = props.find(md("FillChecking"))
    if fc is not None and fc.text:
        return "true" if fc.text.strip() == "ShowError" else "false"
    return "false"


# ── Attribute extraction ──────────────────────────────────────────────────────

def extract_attrs(child_objects: ET.Element) -> list[dict]:
    attrs = []
    for attr in child_objects.findall(md("Attribute")):
        uuid = attr.get("uuid", "")
        props = attr.find(md("Properties"))
        if props is None:
            continue
        name = get_text(props, md("Name"))
        synonym = get_synonym(props)
        type_node = props.find(md("Type"))
        type_str = convert_type_node(type_node) if type_node is not None else "String"
        required = get_fill_checking(props)
        attrs.append({"name": name, "synonym": synonym, "uuid": uuid,
                      "type": type_str, "required": required})
    return attrs


def extract_tabular_sections(child_objects: ET.Element) -> list[dict]:
    tabs = []
    for ts in child_objects.findall(md("TabularSection")):
        props = ts.find(md("Properties"))
        if props is None:
            continue
        name = get_text(props, md("Name"))
        synonym = get_synonym(props)
        ts_co = ts.find(md("ChildObjects"))
        attrs = extract_attrs(ts_co) if ts_co is not None else []
        tabs.append({"name": name, "synonym": synonym, "attrs": attrs})
    return tabs


def extract_dims_resources(child_objects: ET.Element) -> tuple[list[dict], list[dict]]:
    dims = []
    for d in child_objects.findall(md("Dimension")):
        props = d.find(md("Properties"))
        if props is None:
            continue
        name = get_text(props, md("Name"))
        synonym = get_synonym(props)
        type_node = props.find(md("Type"))
        type_str = convert_type_node(type_node) if type_node is not None else "String"
        required = get_fill_checking(props)
        dims.append({"name": name, "synonym": synonym, "type": type_str, "required": required})

    resources = []
    for r in child_objects.findall(md("Resource")):
        props = r.find(md("Properties"))
        if props is None:
            continue
        name = get_text(props, md("Name"))
        synonym = get_synonym(props)
        type_node = props.find(md("Type"))
        type_str = convert_type_node(type_node) if type_node is not None else "String"
        required = get_fill_checking(props)
        resources.append({"name": name, "synonym": synonym, "type": type_str, "required": required})

    return dims, resources


# ── Form UUID extraction ──────────────────────────────────────────────────────

def get_form_uuid(dump_dir: Path, section: str, obj_name: str, form_name: str) -> str:
    """Try to get UUID from Forms/FormName.xml inside the object directory."""
    form_xml = dump_dir / SECTION_DIR[section] / obj_name / "Forms" / f"{form_name}.xml"
    root = parse_xml(form_xml)
    if root is None:
        return ""
    # Find the Form element and its uuid attribute
    for child in root:
        uuid = child.get("uuid", "")
        if uuid:
            return uuid
    return ""


def extract_forms(child_objects: ET.Element, dump_dir: Path,
                  section: str, obj_name: str) -> list[dict]:
    forms = []
    for f in child_objects.findall(md("Form")):
        name = (f.text or "").strip()
        if not name:
            continue
        uuid = get_form_uuid(dump_dir, section, obj_name, name)
        # Try to get synonym from form XML
        synonym = name  # fallback
        form_xml = dump_dir / SECTION_DIR[section] / obj_name / "Forms" / f"{name}.xml"
        root = parse_xml(form_xml)
        if root is not None:
            for child in root:
                props = child.find(md("Properties"))
                if props is not None:
                    s = get_synonym(props)
                    if s:
                        synonym = s
        forms.append({"name": name, "synonym": synonym, "uuid": uuid})
    return forms


# ── Registrar extraction ──────────────────────────────────────────────────────

def extract_registrars(props: ET.Element) -> list[str]:
    """Extract registrar document references."""
    registrars = []
    reg_list = props.find(md("RegisterRecords"))
    if reg_list is not None:
        for item in reg_list:
            text = (item.text or "").strip()
            if text:
                registrars.append(text)
    return registrars


# ── InfoRegister extras ───────────────────────────────────────────────────────

def get_recording_mode(props: ET.Element) -> str:
    mode = props.find(md("WriteMode"))
    if mode is not None and mode.text:
        text = mode.text.strip()
        if text == "RecorderSubordinate":
            return "recorder"
        return "independent"
    # Check via ChildObjects registrars presence
    return "independent"


def get_periodicity(props: ET.Element) -> str:
    p = props.find(md("Periodicity"))
    if p is not None and p.text:
        text = p.text.strip()
        mapping = {
            "Nonperiodical": "none",
            "RecorderPosition": "none",
            "Second": "second",
            "Day": "day",
            "Month": "month",
            "Quarter": "quarter",
            "Year": "year",
        }
        return mapping.get(text, "none")
    return "none"


def get_register_type(props: ET.Element) -> str:
    rt = props.find(md("RegisterType"))
    if rt is not None and rt.text:
        text = rt.text.strip()
        return "balances" if text == "Residuals" else "turnovers"
    return "balances"


# ── DSL output ────────────────────────────────────────────────────────────────

D = DELIMITER

def w(lines: list[str], line: str) -> None:
    lines.append(line)

def write_field_list(lines: list[str], label: str, fields: list[dict]) -> None:
    w(lines, f"{label}:")
    for f in fields:
        w(lines, f"{f['name']}{D}{f['synonym']}{D}{f['type']}{D}{f['required']}")

def write_attrs_with_ref(lines: list[str], attrs: list[dict]) -> None:
    """Write attrs: section (empty) then # reference block of existing attrs."""
    w(lines, "attrs:")
    if attrs:
        w(lines, "# existing attrs — copy to extended_attrs: to extend their type:")
        w(lines, "# Name§AttrUUID§BaseType§<your_new_type>")
        for a in attrs:
            w(lines, f"# {a['name']}{D}{a['uuid']}{D}{a['type']}{D}<new_type>")


# ── Main object processing ────────────────────────────────────────────────────

def process_object(dump_dir: Path, section: str, obj_name: str,
                   obj_filter: set[str] | None, lines: list[str]) -> None:
    if obj_filter and obj_name not in obj_filter:
        return

    xml_path = dump_dir / SECTION_DIR[section] / f"{obj_name}.xml"
    root = parse_xml(xml_path)
    if root is None:
        return

    # Find the main object element (first child of root)
    obj_el = None
    for child in root:
        if "}" in child.tag:
            obj_el = child
            break
    if obj_el is None:
        return

    obj_uuid = obj_el.get("uuid", "-")
    props = obj_el.find(md("Properties"))
    if props is None:
        return

    synonym = get_synonym(props)
    child_objects = obj_el.find(md("ChildObjects"))

    # ── Subsystems ──
    if section == "Subsystems":
        # Check ObjectBelonging
        ob = props.find(md("ObjectBelonging"))
        is_borrowed = ob is not None and ob.text and ob.text.strip() == "Adopted"
        ext_uuid = ""
        if is_borrowed:
            ec = props.find(md("ExtendedConfigurationObject"))
            ext_uuid = (ec.text or "").strip() if ec is not None else ""
        w(lines, f"@{obj_name}{D}{synonym}{D}{'borrowed' if is_borrowed else 'new'}{D}{ext_uuid or obj_uuid}")
        w(lines, "content:")
        if child_objects is not None:
            content = props.find(md("Content"))
            if content is not None:
                for item in content:
                    text = (item.text or "").strip()
                    if text:
                        w(lines, text)
        w(lines, "")
        return

    # ── CommonModules ──
    if section == "CommonModules":
        flags = []
        flag_map = {
            "Global": "global", "ClientManagedApplication": "client",
            "Server": "server", "ExternalConnection": "externalConnection",
            "ServerCall": "call", "Privileged": "privileged",
        }
        for prop_name, flag in flag_map.items():
            el = props.find(md(prop_name))
            if el is not None and el.text and el.text.strip().lower() == "true":
                flags.append(flag)
        flags_str = ",".join(flags) if flags else "server"
        w(lines, f"{obj_name}{D}{synonym}{D}borrowed{D}{obj_uuid}{D}{flags_str}")
        return

    # ── Registers ──
    if section == "InformationRegisters":
        recording_mode = get_recording_mode(props)
        periodicity = get_periodicity(props)
        w(lines, f"@{obj_name}{D}{synonym}{D}borrowed{D}{obj_uuid}{D}{recording_mode}{D}{periodicity}")
        if child_objects is not None:
            # Registrars
            registrars = []
            for reg in child_objects.findall(md("ChangeHistory")) or []:
                pass  # try different approach
        # Registrars come from props or child_objects
        reg_el = props.find(md("RegisterRecords"))
        if reg_el is not None:
            w(lines, "registrars:")
            for item in reg_el:
                text = (item.text or "").strip()
                if text:
                    w(lines, text)
        else:
            # Check via existence of registrars in dump
            w(lines, "registrars:")
        if child_objects is not None:
            dims, resources = extract_dims_resources(child_objects)
            write_field_list(lines, "dims", dims)
            write_field_list(lines, "resources", resources)
            attrs = extract_attrs(child_objects)
            write_attrs_with_ref(lines, attrs)
        w(lines, "")
        return

    if section == "AccumulationRegisters":
        reg_type = get_register_type(props)
        w(lines, f"@{obj_name}{D}{synonym}{D}borrowed{D}{obj_uuid}{D}{reg_type}")
        reg_el = props.find(md("RegisterRecords"))
        if reg_el is not None:
            w(lines, "registrars:")
            for item in reg_el:
                text = (item.text or "").strip()
                if text:
                    w(lines, text)
        else:
            w(lines, "registrars:")
        if child_objects is not None:
            dims, resources = extract_dims_resources(child_objects)
            write_field_list(lines, "dims", dims)
            write_field_list(lines, "resources", resources)
            attrs = extract_attrs(child_objects)
            write_attrs_with_ref(lines, attrs)
        w(lines, "")
        return

    # ── Catalogs, Documents, Reports, DataProcessors ──
    w(lines, f"@{obj_name}{D}{synonym}{D}borrowed{D}{obj_uuid}")

    if child_objects is not None:
        attrs = extract_attrs(child_objects)
        # attrs: section is empty (for new attrs); reference block follows
        write_attrs_with_ref(lines, attrs)

        # Tabular sections
        tabs = extract_tabular_sections(child_objects)
        if tabs:
            w(lines, "tabs:")
            for ts in tabs:
                w(lines, f"{ts['name']}{D}{ts['synonym']}{D}borrowed")
                for a in ts["attrs"]:
                    w(lines, f"  {a['name']}{D}{a['synonym']}{D}{a['type']}{D}{a['required']}")

        # Forms
        forms = extract_forms(child_objects, dump_dir, section, obj_name)
        if forms:
            w(lines, "forms:")
            for f in forms:
                if f["uuid"]:
                    w(lines, f"{f['name']}{D}{f['synonym']}{D}borrowed{D}{f['uuid']}")
                else:
                    w(lines, f"# {f['name']}{D}{f['synonym']}{D}borrowed{D}<uuid_not_found>")
        else:
            w(lines, "forms:")

    w(lines, "")


# ── Top-level objects from Configuration.xml ──────────────────────────────────

def get_config_objects(dump_dir: Path) -> dict[str, list[str]]:
    config_xml = dump_dir / "Configuration.xml"
    root = parse_xml(config_xml)
    result: dict[str, list[str]] = {s: [] for s in SECTIONS}
    if root is None:
        return result

    cfg_el = None
    for child in root:
        if "Configuration" in child.tag:
            cfg_el = child
            break
    if cfg_el is None:
        return result

    child_objects = cfg_el.find(md("ChildObjects"))
    if child_objects is None:
        return result

    reverse_tag = {v: k for k, v in SECTION_TAG.items()}
    for child in child_objects:
        tag = child.tag.split("}")[-1]
        section = reverse_tag.get(tag)
        if section and child.text:
            result[section].append(child.text.strip())

    return result


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate reference DSL from a 1C configuration dump."
    )
    parser.add_argument("dump_dir", type=Path, help="Path to config dump directory")
    parser.add_argument("--output", "-o", type=Path, default=None,
                        help="Output DSL file (default: stdout)")
    parser.add_argument("--filter", "-f", default="",
                        help="Comma-separated list of object names to include")
    parser.add_argument("--sections", "-s", default="",
                        help="Comma-separated sections to include (default: all)")
    args = parser.parse_args()

    dump_dir: Path = args.dump_dir
    obj_filter = {n.strip() for n in args.filter.split(",") if n.strip()} or None
    section_filter = {s.strip() for s in args.sections.split(",") if s.strip()} or set(SECTIONS)

    config_objects = get_config_objects(dump_dir)

    lines: list[str] = []
    w(lines, "#schema§1")
    w(lines, "#extension§<ExtensionName>§<ExtensionSynonym>§<Prefix_>")
    w(lines, "")
    w(lines, "# This file is a REFERENCE of base config objects with their UUIDs.")
    w(lines, "# Copy relevant objects into your extension.structure.1cdsl.")
    w(lines, "# Lines starting with # are comments.")
    w(lines, "")

    for section in SECTIONS:
        if section not in section_filter:
            continue
        obj_names = config_objects.get(section, [])
        if not obj_names:
            continue

        # Check if any pass the filter
        relevant = [n for n in obj_names if obj_filter is None or n in obj_filter]
        if not relevant:
            continue

        w(lines, f"[{section}]")
        for obj_name in relevant:
            process_object(dump_dir, section, obj_name, obj_filter, lines)

    output = "\n".join(lines) + "\n"

    if args.output:
        args.output.write_text(output, encoding="utf-8-sig")
        print(f"Written to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
