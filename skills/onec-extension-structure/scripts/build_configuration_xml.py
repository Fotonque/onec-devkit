#!/usr/bin/env python3
"""Build 1C extension Configuration.xml from compact extension.structure.1cdsl."""

from __future__ import annotations

import argparse
import hashlib
import re
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
import sys
import os
# Import BSL module generator (same directory)
sys.path.insert(0, os.path.dirname(__file__))
from build_bsl_modules import (
    PrintFormInfo,
    patch_form_module,
    patch_object_module,
    patch_manager_module,
    patch_recordset_module,
    patch_common_module,
)


DELIMITER = "§"
MD_NS = "http://v8.1c.ru/8.3/MDClasses"
NS = {
    "app": "http://v8.1c.ru/8.2/managed-application/core",
    "cfg": "http://v8.1c.ru/8.1/data/enterprise/current-config",
    "cmi": "http://v8.1c.ru/8.2/managed-application/cmi",
    "ent": "http://v8.1c.ru/8.1/data/enterprise",
    "lf": "http://v8.1c.ru/8.2/managed-application/logform",
    "style": "http://v8.1c.ru/8.1/data/ui/style",
    "sys": "http://v8.1c.ru/8.1/data/ui/fonts/system",
    "v8": "http://v8.1c.ru/8.1/data/core",
    "v8ui": "http://v8.1c.ru/8.1/data/ui",
    "web": "http://v8.1c.ru/8.1/data/ui/colors/web",
    "win": "http://v8.1c.ru/8.1/data/ui/colors/windows",
    "xen": "http://v8.1c.ru/8.3/xcf/enums",
    "xpr": "http://v8.1c.ru/8.3/xcf/predef",
    "xr": "http://v8.1c.ru/8.3/xcf/readable",
    "xs": "http://www.w3.org/2001/XMLSchema",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}
CONTAINED_OBJECT_CLASS_IDS = [
    "9cd510cd-abfc-11d4-9434-004095e12fc7",
    "9fcd25a0-4822-11d4-9414-008048da11f9",
    "e3687481-0a87-462c-a166-9f34594f9bba",
    "9de14907-ec23-4a07-96f0-85521cb6b53b",
    "51f2d5d8-ea4d-4064-8892-82951750031e",
    "e68182ea-4237-4383-967f-90c1e3370bc7",
    "fb282519-d103-4dd3-bc12-cb271d631dfc",
]
SECTION_TO_CHILD_TAG = {
    "Subsystems": "Subsystem",
    "CommonModules": "CommonModule",
    "Enums": "Enum",
    "Catalogs": "Catalog",
    "Documents": "Document",
    "Reports": "Report",
    "DataProcessors": "DataProcessor",
    "InformationRegisters": "InformationRegister",
    "AccumulationRegisters": "AccumulationRegister",
}
SECTION_ORDER = list(SECTION_TO_CHILD_TAG)
SECTION_TO_DIR = {
    "Subsystems": "Subsystems",
    "CommonModules": "CommonModules",
    "Enums": "Enums",
    "Catalogs": "Catalogs",
    "Documents": "Documents",
    "Reports": "Reports",
    "DataProcessors": "DataProcessors",
    "InformationRegisters": "InformationRegisters",
    "AccumulationRegisters": "AccumulationRegisters",
}
DUMPINFO_NS = "http://v8.1c.ru/8.3/xcf/dumpinfo"

HTTP_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}


@dataclass
class FieldSpec:
    name: str
    synonym: str
    type_name: str
    required: bool


@dataclass
class ExtendedAttrSpec:
    """Borrowed attribute from base config with extended type."""
    name: str
    extended_uuid: str   # UUID of the attribute in base config
    base_type: str       # Original type from base config (for CheckValue)
    extend_type: str     # Type we're adding (for ExtendValue)


@dataclass
class ConstantSpec:
    name: str
    synonym: str
    type_name: str


@dataclass
class DefinedTypeSpec:
    name: str
    synonym: str
    type_name: str   # comma-separated type list, same notation as attrs


@dataclass
class ScheduledJobSpec:
    name: str
    synonym: str


@dataclass
class CommonTemplateSpec:
    name: str
    synonym: str
    template_kind: str   # SpreadsheetDocument | DataCompositionSchema | etc.


@dataclass
class HttpRouteSpec:
    """One HTTP method on one URL template."""
    url_template: str
    method: str
    handler: str


@dataclass
class HttpServiceSpec:
    name: str
    synonym: str
    root_url: str
    extended_uuid: str = "-"
    routes: list[HttpRouteSpec] = field(default_factory=list)


@dataclass
class EnumValueSpec:
    name: str
    synonym: str


@dataclass
class PrintFormSpec:
    presentation: str
    identifier: str = ""
    layout_name: str = ""


@dataclass
class TabularSectionSpec:
    name: str
    synonym: str
    origin: str
    attributes: list[FieldSpec] = field(default_factory=list)


@dataclass
class FormSpec:
    name: str
    synonym: str
    origin: str
    extended_uuid: str = ""  # UUID of base form (required for borrowed forms)


@dataclass
class LayoutSpec:
    name: str
    synonym: str
    kind: str
    origin: str


@dataclass
class MetadataObject:
    section: str
    name: str
    synonym: str = ""
    origin: str = ""
    extended_uuid: str = ""
    flags: set[str] = field(default_factory=set)
    attrs: list[FieldSpec] = field(default_factory=list)
    dims: list[FieldSpec] = field(default_factory=list)
    resources: list[FieldSpec] = field(default_factory=list)
    tabular_sections: list[TabularSectionSpec] = field(default_factory=list)
    forms: list[FormSpec] = field(default_factory=list)
    layouts: list[LayoutSpec] = field(default_factory=list)
    registrars: list[str] = field(default_factory=list)
    recording_mode: str = ""
    periodicity: str = ""
    register_type: str = ""
    register_records: list[str] = field(default_factory=list)
    extended_attrs: list[ExtendedAttrSpec] = field(default_factory=list)
    content_refs: list[str] = field(default_factory=list)
    bsp: list[str] = field(default_factory=list)
    print_forms: list["PrintFormSpec"] = field(default_factory=list)
    values: list[EnumValueSpec] = field(default_factory=list)


@dataclass
class ExtensionStructure:
    schema_version: str = "1"
    name: str = ""
    synonym: str = ""
    prefix: str = ""
    objects: dict[str, list[MetadataObject]] = field(
        default_factory=lambda: {section: [] for section in SECTION_ORDER}
    )
    constants: list[ConstantSpec] = field(default_factory=list)
    defined_types: list[DefinedTypeSpec] = field(default_factory=list)
    scheduled_jobs: list[ScheduledJobSpec] = field(default_factory=list)
    common_templates: list[CommonTemplateSpec] = field(default_factory=list)
    http_services: list[HttpServiceSpec] = field(default_factory=list)


def qname(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


def md(name: str) -> str:
    return f"{{{MD_NS}}}{name}"


def stable_uuid(*parts: str) -> str:
    """Generate deterministic UUID v4-format from parts.
    1C requires UUID version 4 (random) format — version 5 causes hangs.
    We keep determinism by using uuid5 internally but patching the version bits to 4.
    """
    u = uuid.uuid5(uuid.NAMESPACE_URL, "onec-extension:" + ":".join(parts))
    b = bytearray(u.bytes)
    b[6] = (b[6] & 0x0F) | 0x40  # version 4
    b[8] = (b[8] & 0x3F) | 0x80  # variant 1
    return str(uuid.UUID(bytes=bytes(b)))


def split_fields(line: str, expected: int | None = None) -> list[str]:
    fields = [part.strip() for part in line.split(DELIMITER)]
    if expected is not None and len(fields) != expected:
        raise ValueError(f"Expected {expected} fields, got {len(fields)} in line: {line}")
    if any(DELIMITER in field for field in fields):
        raise ValueError(f"Delimiter is not allowed inside values: {line}")
    return fields


def parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise ValueError(f"Expected true/false, got: {value}")


def parse_field(line: str) -> FieldSpec:
    name, synonym, type_name, required = split_fields(line, 4)
    return FieldSpec(name, synonym, type_name, parse_bool(required))


def parse_origin_fields(
    fields: list[str],
    *,
    section: str,
    line_no: int,
    extra_count: int = 0,
) -> tuple[str, str, str, str, list[str]]:
    min_count = 3 + extra_count
    new_count = 4 + extra_count
    if len(fields) == min_count:
        name, synonym, origin = fields[:3]
        extended_uuid = ""
        extra = fields[3:]
    elif len(fields) == new_count:
        name, synonym, origin, extended_uuid = fields[:4]
        extra = fields[4:]
    else:
        raise ValueError(
            f"Line {line_no}: {section} header needs {min_count} old fields "
            f"or {new_count} fields with extended UUID"
        )
    if origin == "borrowed" and not extended_uuid:
        extended_uuid = "auto"
    if origin == "new" and not extended_uuid:
        extended_uuid = "-"
    return name, synonym, origin, extended_uuid, extra


def parse_structure(path: Path, *, base_config: Path | None = None) -> ExtensionStructure:
    structure = ExtensionStructure()
    current_section: str | None = None
    current_object: MetadataObject | None = None
    current_subsection: str | None = None
    current_tabular_section: TabularSectionSpec | None = None
    current_http_service: HttpServiceSpec | None = None

    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        is_indented = raw_line.startswith((" ", "\t"))
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("#schema"):
            _, structure.schema_version = split_fields(line, 2)
            continue

        if line.startswith("#extension"):
            _, structure.name, structure.synonym, structure.prefix = split_fields(line, 4)
            continue

        if line.startswith("#"):
            continue

        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1]
            current_object = None
            current_subsection = None
            current_tabular_section = None
            if current_section not in SECTION_TO_CHILD_TAG:
                continue
            structure.objects.setdefault(current_section, [])
            continue

        # Handle simple flat sections
        if current_section == "Constants":
            parts = split_fields(line, 3)
            structure.constants.append(ConstantSpec(parts[0], parts[1], parts[2]))
            continue
        if current_section == "DefinedTypes":
            parts = split_fields(line, 3)
            structure.defined_types.append(DefinedTypeSpec(parts[0], parts[1], parts[2]))
            continue
        if current_section == "ScheduledJobs":
            parts = split_fields(line, 2)
            structure.scheduled_jobs.append(ScheduledJobSpec(parts[0], parts[1]))
            continue
        if current_section == "CommonTemplates":
            parts = split_fields(line, 3)
            structure.common_templates.append(CommonTemplateSpec(parts[0], parts[1], parts[2]))
            continue

        if current_section == "HttpServices":
            if line.startswith("@"):
                header = line[1:]
                parts = split_fields(header)
                if len(parts) < 3:
                    raise ValueError(f"Line {line_no}: HttpService needs at least Name§Synonym§RootURL")
                name, synonym, root_url = parts[0], parts[1], parts[2]
                extended_uuid = parts[3] if len(parts) > 3 else "-"
                current_http_service = HttpServiceSpec(name, synonym, root_url, extended_uuid)
                structure.http_services.append(current_http_service)
                current_subsection = None
            elif line.endswith(":"):
                current_subsection = line[:-1]
            elif current_subsection == "routes" and current_http_service is not None:
                parts = split_fields(line, 3)
                url_tmpl, method, handler = parts
                method = method.upper()
                if method not in HTTP_METHODS:
                    raise ValueError(f"Line {line_no}: unknown HTTP method '{method}'")
                current_http_service.routes.append(HttpRouteSpec(url_tmpl, method, handler))
            continue

        if current_section not in SECTION_TO_CHILD_TAG:
            continue

        if line.endswith(":"):
            current_subsection = line[:-1]
            current_tabular_section = None
            continue

        if current_section == "CommonModules":
            fields = split_fields(line)
            name, synonym, origin, extended_uuid, extra = parse_origin_fields(
                fields,
                section=current_section,
                line_no=line_no,
                extra_count=1,
            )
            _flags = extra[0]
            current_object = MetadataObject(
                current_section,
                name,
                synonym,
                origin,
                extended_uuid,
                flags={flag.strip() for flag in _flags.split(",") if flag.strip()},
            )
            structure.objects[current_section].append(current_object)
            continue

        if line.startswith("@"):
            header = line[1:]
            fields = split_fields(header)
            if current_section == "InformationRegisters":
                name, synonym, origin, extended_uuid, extra = parse_origin_fields(
                    fields,
                    section=current_section,
                    line_no=line_no,
                    extra_count=2,
                )
                if len(extra) != 2:
                    raise ValueError(f"Line {line_no}: information register needs recordingMode and periodicity")
            elif current_section == "AccumulationRegisters":
                name, synonym, origin, extended_uuid, extra = parse_origin_fields(
                    fields,
                    section=current_section,
                    line_no=line_no,
                    extra_count=1,
                )
                if len(extra) != 1:
                    raise ValueError(f"Line {line_no}: accumulation register needs registerType")
            elif current_section == "Subsystems":
                name, synonym, origin, extended_uuid, extra = parse_origin_fields(
                    fields,
                    section=current_section,
                    line_no=line_no,
                )
            else:
                name, synonym, origin, extended_uuid, extra = parse_origin_fields(
                    fields,
                    section=current_section,
                    line_no=line_no,
                )
                if extra:
                    raise ValueError(f"Line {line_no}: unexpected extra fields")
            current_object = MetadataObject(current_section, name, synonym, origin, extended_uuid)
            if current_section == "InformationRegisters":
                current_object.recording_mode = extra[0]
                current_object.periodicity = extra[1]
            if current_section == "AccumulationRegisters":
                current_object.register_type = extra[0]
            structure.objects[current_section].append(current_object)
            current_subsection = None
            current_tabular_section = None
            continue

        if current_object is None:
            raise ValueError(f"Line {line_no}: data line outside metadata object: {line}")

        if current_subsection == "registrars":
            current_object.registrars.append(line)
            continue

        if current_subsection == "content":
            current_object.content_refs.append(line)
            continue

        if current_subsection == "extended_attrs":
            # Format: Name§ExtendedConfigUUID§BaseType§ExtendType
            parts = split_fields(line, 4)
            current_object.extended_attrs.append(
                ExtendedAttrSpec(parts[0], parts[1], parts[2], parts[3])
            )
            continue

        if current_subsection == "bsp":
            current_object.bsp.append(line)
            continue

        if current_subsection == "print_forms":
            parts = split_fields(line)
            if len(parts) == 1:
                current_object.print_forms.append(PrintFormSpec(parts[0]))
            elif len(parts) == 2:
                current_object.print_forms.append(PrintFormSpec(parts[0], parts[1]))
            else:
                raise ValueError(f"Line {line_no}: print form needs 1 or 2 fields")
            continue

        if current_subsection == "values" and current_section == "Enums":
            name, synonym = split_fields(line, 2)
            current_object.values.append(EnumValueSpec(name, synonym))
            continue

        if current_subsection in {"attrs", "dims", "resources"}:
            field_spec = parse_field(line)
            if current_subsection == "attrs":
                current_object.attrs.append(field_spec)
            elif current_subsection == "dims":
                current_object.dims.append(field_spec)
            else:
                current_object.resources.append(field_spec)
            continue

        if current_subsection == "tabs":
            if is_indented:
                if current_tabular_section is None:
                    raise ValueError(f"Line {line_no}: tabular section field without section")
                current_tabular_section.attributes.append(parse_field(line))
            else:
                name, synonym, origin = split_fields(line, 3)
                current_tabular_section = TabularSectionSpec(name, synonym, origin)
                current_object.tabular_sections.append(current_tabular_section)
            continue

        if current_subsection == "forms":
            fields = split_fields(line)
            if len(fields) == 3:
                name, synonym, origin = fields
                extended_uuid = ""
            elif len(fields) == 4:
                name, synonym, origin, extended_uuid = fields
            else:
                raise ValueError(f"Line {line_no}: form needs 3 or 4 fields")
            current_object.forms.append(FormSpec(name, synonym, origin, extended_uuid))
            continue

        if current_subsection == "layouts":
            name, synonym, kind, origin = split_fields(line, 4)
            current_object.layouts.append(LayoutSpec(name, synonym, kind, origin))
            continue

    if not structure.name:
        raise ValueError("Missing #extension header")

    normalize_bsp_structure(structure, base_config)
    resolve_borrowed_object_uuids(structure, base_config)
    attach_register_records_to_documents(structure)
    return structure


def normalize_bsp_structure(structure, base_config):
    """Apply bsp/print_forms to metadata before XML generation."""
    from build_bsl_modules import PrintFormInfo
    import re

    def _pascal(text):
        return re.sub(r"[^\w]", " ", text).title().replace(" ", "")

    for section in ("Catalogs", "Documents"):
        for obj in structure.objects.get(section, []):
            obj.bsp = list(dict.fromkeys(obj.bsp))
            if obj.print_forms and "Печать" not in obj.bsp:
                obj.bsp.append("Печать")
            for pf in obj.print_forms:
                if not pf.identifier:
                    pf.identifier = f"{structure.prefix}{_pascal(pf.presentation)}"
                if not pf.layout_name:
                    pf.layout_name = pf.identifier


def resolve_borrowed_object_uuids(structure: ExtensionStructure, base_config: Path | None) -> None:
    lookup: dict[tuple[str, str], str] | None = None
    for section in SECTION_ORDER:
        for obj in structure.objects.get(section, []):
            if obj.origin != "borrowed":
                continue
            if obj.extended_uuid and obj.extended_uuid != "auto":
                if obj.extended_uuid == "-":
                    raise ValueError(
                        f"Borrowed object {SECTION_TO_CHILD_TAG[section]}.{obj.name} "
                        "must specify extended UUID, not '-'"
                    )
                validate_uuid(obj.extended_uuid, f"{SECTION_TO_CHILD_TAG[section]}.{obj.name}")
                continue
            if base_config is None:
                raise ValueError(
                    f"Borrowed object {SECTION_TO_CHILD_TAG[section]}.{obj.name} "
                    "must specify extended UUID or use --base-config to resolve auto"
                )
            if lookup is None:
                lookup = build_base_config_uuid_lookup(base_config)
            key = (SECTION_TO_CHILD_TAG[section], obj.name)
            try:
                obj.extended_uuid = lookup[key]
            except KeyError as exc:
                raise ValueError(
                    f"Cannot resolve borrowed object UUID in base config: {key[0]}.{key[1]}"
                ) from exc


def validate_uuid(value: str, label: str) -> None:
    try:
        uuid.UUID(value)
    except ValueError as exc:
        raise ValueError(f"Invalid UUID for {label}: {value}") from exc


def build_base_config_uuid_lookup(base_config: Path) -> dict[tuple[str, str], str]:
    lookup: dict[tuple[str, str], str] = {}
    for section, object_tag in SECTION_TO_CHILD_TAG.items():
        section_dir = base_config / SECTION_TO_DIR[section]
        if not section_dir.exists():
            continue
        for xml_path in section_dir.glob("*.xml"):
            try:
                root = ET.parse(xml_path).getroot()
            except ET.ParseError:
                continue
            object_node = root.find(f"md:{object_tag}", {"md": MD_NS})
            if object_node is None:
                continue
            uuid_value = object_node.attrib.get("uuid")
            name_node = object_node.find("md:Properties/md:Name", {"md": MD_NS})
            name = name_node.text if name_node is not None and name_node.text else xml_path.stem
            if uuid_value:
                lookup[(object_tag, name)] = uuid_value
    return lookup




def build_base_config_internal_info_lookup(base_config: Path) -> dict[tuple[str, str], list[tuple[str, str, str]]]:
    """Returns {(section, obj_name): [(type_name, category, TypeId, ValueId), ...]}"""
    lookup: dict[tuple[str, str], list[tuple[str, str, str, str]]] = {}
    for section, object_tag in SECTION_TO_CHILD_TAG.items():
        section_dir = base_config / SECTION_TO_DIR[section]
        if not section_dir.exists():
            continue
        for xml_path in section_dir.glob("*.xml"):
            try:
                root = ET.parse(xml_path).getroot()
            except ET.ParseError:
                continue
            object_node = root.find(f"md:{object_tag}", {"md": MD_NS})
            if object_node is None:
                continue
            name_node = object_node.find("md:Properties/md:Name", {"md": MD_NS})
            if name_node is None or not name_node.text:
                continue
            name = name_node.text
            internal_info = object_node.find("md:InternalInfo", {"md": MD_NS})
            if internal_info is None:
                continue
            entries = []
            xr_ns = NS["xr"]
            for gt in internal_info.findall(f"{{{xr_ns}}}GeneratedType"):
                type_name = gt.get("name", "")
                category = gt.get("category", "")
                type_id_node = gt.find(f"{{{xr_ns}}}TypeId")
                value_id_node = gt.find(f"{{{xr_ns}}}ValueId")
                type_id = type_id_node.text if type_id_node is not None else stable_uuid(section, name, type_name, "TypeId")
                value_id = value_id_node.text if value_id_node is not None else stable_uuid(section, name, type_name, "ValueId")
                entries.append((type_name, category, type_id, value_id))
            if entries:
                lookup[(section, name)] = entries
    return lookup


def attach_register_records_to_documents(structure: ExtensionStructure) -> None:
    documents = {obj.name: obj for obj in structure.objects.get("Documents", [])}
    register_sections = ["InformationRegisters", "AccumulationRegisters"]
    for section in register_sections:
        object_type = SECTION_TO_CHILD_TAG[section]
        for register in structure.objects.get(section, []):
            register_ref = f"{object_type}.{register.name}"
            for registrar in register.registrars:
                if not registrar.startswith("DocumentRef."):
                    continue
                document_name = registrar.split(".", 1)[1]
                document = documents.get(document_name)
                if document and register_ref not in document.register_records:
                    document.register_records.append(register_ref)


def add_text(parent: ET.Element, tag: str, text: str | None = None) -> ET.Element:
    node = ET.SubElement(parent, md(tag))
    if text is not None:
        node.text = text
    return node


def add_xr_text(parent: ET.Element, tag: str, text: str | None = None) -> ET.Element:
    node = ET.SubElement(parent, qname("xr", tag))
    if text is not None:
        node.text = text
    return node


def add_synonym(parent: ET.Element, text: str) -> None:
    synonym = ET.SubElement(parent, md("Synonym"))
    if text:
        item = ET.SubElement(synonym, qname("v8", "item"))
        ET.SubElement(item, qname("v8", "lang")).text = "ru"
        ET.SubElement(item, qname("v8", "content")).text = text


def add_nil(parent: ET.Element, tag: str) -> ET.Element:
    node = ET.SubElement(parent, md(tag))
    node.set(qname("xsi", "nil"), "true")
    return node


def add_xr_nil(parent: ET.Element, tag: str) -> ET.Element:
    node = ET.SubElement(parent, qname("xr", tag))
    node.set(qname("xsi", "nil"), "true")
    return node


def add_basic_properties(parent: ET.Element, name: str, synonym: str) -> None:
    add_text(parent, "Name", name)
    add_synonym(parent, synonym)
    add_text(parent, "Comment")


def add_standard_attribute(parent: ET.Element, name: str, *, fill_checking: str = "DontCheck") -> None:
    attr = ET.SubElement(parent, qname("xr", "StandardAttribute"))
    attr.set("name", name)
    add_xr_text(attr, "LinkByType")
    add_xr_text(attr, "FillChecking", fill_checking)
    add_xr_text(attr, "MultiLine", "false")
    add_xr_text(attr, "FillFromFillingValue", "false")
    add_xr_text(attr, "CreateOnInput", "Auto")
    add_xr_text(attr, "TypeReductionMode", "TransformValues")
    add_xr_nil(attr, "MaxValue")
    add_xr_text(attr, "ToolTip")
    add_xr_text(attr, "ExtendedEdit", "false")
    add_xr_text(attr, "Format")
    add_xr_text(attr, "ChoiceForm")
    add_xr_text(attr, "QuickChoice", "Auto")
    add_xr_text(attr, "ChoiceHistoryOnInput", "Auto")
    add_xr_text(attr, "EditFormat")
    add_xr_text(attr, "PasswordMode", "false")
    add_xr_text(attr, "DataHistory", "Use")
    add_xr_text(attr, "MarkNegatives", "false")
    add_xr_nil(attr, "MinValue")
    add_xr_text(attr, "Synonym")
    add_xr_text(attr, "Comment")
    add_xr_text(attr, "FullTextSearch", "Use")
    add_xr_text(attr, "ChoiceParameterLinks")
    add_xr_nil(attr, "FillValue")
    add_xr_text(attr, "Mask")
    add_xr_text(attr, "ChoiceParameters")


def add_register_standard_attributes(parent: ET.Element) -> None:
    standard_attrs = ET.SubElement(parent, md("StandardAttributes"))
    add_standard_attribute(standard_attrs, "Active")
    add_standard_attribute(standard_attrs, "LineNumber")
    add_standard_attribute(standard_attrs, "Recorder")
    add_standard_attribute(standard_attrs, "Period", fill_checking="ShowError")


def add_generated_type(parent: ET.Element, object_key: str, type_name: str, category: str) -> None:
    generated = ET.SubElement(parent, qname("xr", "GeneratedType"))
    generated.set("name", type_name)
    generated.set("category", category)
    ET.SubElement(generated, qname("xr", "TypeId")).text = stable_uuid(object_key, type_name, "TypeId")
    ET.SubElement(generated, qname("xr", "ValueId")).text = stable_uuid(object_key, type_name, "ValueId")


def generated_type_names(section: str, object_name: str) -> list[tuple[str, str]]:
    if section == "Enums":
        prefix = "Enum"
        categories = ["Ref", "Manager", "List"]
        return [(f"{prefix}{category}.{object_name}", category) for category in categories]
    if section == "Catalogs":
        prefix = "Catalog"
        categories = ["Object", "Ref", "Selection", "List", "Manager"]
        return [(f"{prefix}{category}.{object_name}", category) for category in categories]
    if section == "Documents":
        prefix = "Document"
        categories = ["Object", "Ref", "Selection", "List", "Manager"]
        return [(f"{prefix}{category}.{object_name}", category) for category in categories]
    if section == "InformationRegisters":
        prefix = "InformationRegister"
        categories = ["Record", "Manager", "Selection", "List", "RecordSet", "RecordKey", "RecordManager"]
        return [(f"{prefix}{category}.{object_name}", category) for category in categories]
    if section == "AccumulationRegisters":
        prefix = "AccumulationRegister"
        categories = ["Record", "Manager", "Selection", "List", "RecordSet", "RecordKey"]
        return [(f"{prefix}{category}.{object_name}", category) for category in categories]
    if section == "Reports":
        return [(f"ReportObject.{object_name}", "Object"), (f"ReportManager.{object_name}", "Manager")]
    if section == "DataProcessors":
        return [(f"DataProcessorObject.{object_name}", "Object"), (f"DataProcessorManager.{object_name}", "Manager")]
    return []


def add_internal_info(parent: ET.Element, obj: MetadataObject, *, type_overrides: list[tuple[str, str, str, str]] | None = None) -> None:
    internal = ET.SubElement(parent, md("InternalInfo"))
    if type_overrides is not None:
        for type_name, category, type_id, value_id in type_overrides:
            generated = ET.SubElement(internal, qname("xr", "GeneratedType"))
            generated.set("name", type_name)
            generated.set("category", category)
            ET.SubElement(generated, qname("xr", "TypeId")).text = type_id
            ET.SubElement(generated, qname("xr", "ValueId")).text = value_id
    else:
        for type_name, category in generated_type_names(obj.section, obj.name):
            add_generated_type(internal, f"{obj.section}.{obj.name}", type_name, category)


def convert_type_token(token: str) -> tuple[str, dict[str, str]]:
    token = token.strip()
    string_match = re.fullmatch(r"String\((\d+)\)", token)
    if string_match:
        return "xs:string", {"string_length": string_match.group(1)}
    number_match = re.fullmatch(r"Number\((\d+),(\d+)\)", token)
    if number_match:
        return "xs:decimal", {"digits": number_match.group(1), "fraction": number_match.group(2)}
    if token == "Boolean":
        return "xs:boolean", {}
    if token == "Date":
        return "xs:dateTime", {"date_fractions": "DateTime"}
    if token == "ValueStorage":
        return "v8:ValueStorage", {}
    if token.startswith("DefinedType."):
        return f"cfg:{token}", {"type_set": "true"}
    if "." in token:
        return f"cfg:{token}", {}
    return token, {}


def split_type_tokens(type_name: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    depth = 0
    for char in type_name:
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        if char == "," and depth == 0:
            token = "".join(current).strip()
            if token:
                tokens.append(token)
            current = []
            continue
        current.append(char)
    token = "".join(current).strip()
    if token:
        tokens.append(token)
    return tokens


def add_type_description(parent: ET.Element, type_name: str) -> None:
    type_node = ET.SubElement(parent, md("Type"))
    qualifiers: dict[str, str] = {}
    for token in split_type_tokens(type_name):
        converted, token_qualifiers = convert_type_token(token)
        qualifiers.update(token_qualifiers)
        if token_qualifiers.get("type_set") == "true":
            ET.SubElement(type_node, qname("v8", "TypeSet")).text = converted
        else:
            ET.SubElement(type_node, qname("v8", "Type")).text = converted
    if "string_length" in qualifiers:
        string_qualifiers = ET.SubElement(type_node, qname("v8", "StringQualifiers"))
        ET.SubElement(string_qualifiers, qname("v8", "Length")).text = qualifiers["string_length"]
        ET.SubElement(string_qualifiers, qname("v8", "AllowedLength")).text = "Variable"
    if "digits" in qualifiers:
        number_qualifiers = ET.SubElement(type_node, qname("v8", "NumberQualifiers"))
        ET.SubElement(number_qualifiers, qname("v8", "Digits")).text = qualifiers["digits"]
        ET.SubElement(number_qualifiers, qname("v8", "FractionDigits")).text = qualifiers["fraction"]
        ET.SubElement(number_qualifiers, qname("v8", "AllowedSign")).text = "Any"
    if "date_fractions" in qualifiers:
        date_qualifiers = ET.SubElement(type_node, qname("v8", "DateQualifiers"))
        ET.SubElement(date_qualifiers, qname("v8", "DateFractions")).text = qualifiers["date_fractions"]


def add_field_object(
    parent: ET.Element,
    obj: MetadataObject,
    field_spec: FieldSpec,
    tag: str = "Attribute",
    *,
    stored_object: bool = True,
    uuid_parts: tuple[str, ...] | None = None,
) -> None:
    is_register = obj.section in {"InformationRegisters", "AccumulationRegisters"}
    if uuid_parts is None:
        uuid_parts = (obj.section, obj.name, tag, field_spec.name)
    field_node = ET.SubElement(
        parent,
        md(tag),
        {"uuid": stable_uuid(*uuid_parts)},
    )
    properties = ET.SubElement(field_node, md("Properties"))
    add_basic_properties(properties, field_spec.name, field_spec.synonym)
    add_type_description(properties, field_spec.type_name)
    add_text(properties, "PasswordMode", "false")
    add_text(properties, "Format")
    add_text(properties, "EditFormat")
    add_text(properties, "ToolTip")
    add_text(properties, "MarkNegatives", "false")
    add_text(properties, "Mask")
    add_text(properties, "MultiLine", "false")
    add_text(properties, "ExtendedEdit", "false")
    add_nil(properties, "MinValue")
    add_nil(properties, "MaxValue")
    add_text(properties, "FillChecking", "ShowError" if field_spec.required else "DontCheck")
    add_text(properties, "ChoiceFoldersAndItems", "Items")
    add_text(properties, "ChoiceParameterLinks")
    add_text(properties, "ChoiceParameters")
    add_text(properties, "QuickChoice", "Auto")
    add_text(properties, "CreateOnInput", "Auto")
    add_text(properties, "ChoiceForm")
    add_text(properties, "LinkByType")
    add_text(properties, "ChoiceHistoryOnInput", "Auto")
    if stored_object and not is_register:
        add_text(properties, "Indexing", "DontIndex")
        add_text(properties, "FullTextSearch", "Use")
        add_text(properties, "DataHistory", "Use")
    if tag == "Dimension" and not is_register:
        add_text(properties, "Master", "true")
        add_text(properties, "MainFilter", "true")
        add_text(properties, "DenyIncompleteValues", "true" if field_spec.required else "false")


def add_tabular_section(parent: ET.Element, obj: MetadataObject, table: TabularSectionSpec) -> None:
    table_node = ET.SubElement(
        parent,
        md("TabularSection"),
        {"uuid": stable_uuid(obj.section, obj.name, "TabularSection", table.name)},
    )
    internal = ET.SubElement(table_node, md("InternalInfo"))
    object_type = SECTION_TO_CHILD_TAG[obj.section]
    add_generated_type(
        internal,
        f"{obj.section}.{obj.name}.TabularSection.{table.name}",
        f"{object_type}TabularSection.{obj.name}.{table.name}",
        "TabularSection",
    )
    add_generated_type(
        internal,
        f"{obj.section}.{obj.name}.TabularSectionRow.{table.name}",
        f"{object_type}TabularSectionRow.{obj.name}.{table.name}",
        "TabularSectionRow",
    )
    properties = ET.SubElement(table_node, md("Properties"))
    add_basic_properties(properties, table.name, table.synonym)
    add_text(properties, "ToolTip")
    add_text(properties, "FillChecking", "DontCheck")
    child_objects = ET.SubElement(table_node, md("ChildObjects"))
    for field_spec in table.attributes:
        add_field_object(
            child_objects,
            obj,
            field_spec,
            stored_object=obj.section not in {"Reports", "DataProcessors", "Documents"},
            uuid_parts=(obj.section, obj.name, "TabularSection", table.name, "Attribute", field_spec.name),
        )


def add_form_object(parent: ET.Element, obj: MetadataObject, form: FormSpec) -> None:
    # In extension XML, forms in ChildObjects are just name references (not full objects).
    # The actual form metadata lives in the separate Forms/ФормаЭлемента.xml file.
    add_text(parent, "Form", form.name)


def add_template_object(parent: ET.Element, obj: MetadataObject, layout: LayoutSpec) -> None:
    template = ET.SubElement(
        parent,
        md("Template"),
        {"uuid": stable_uuid(obj.section, obj.name, "Template", layout.name)},
    )
    properties = ET.SubElement(template, md("Properties"))
    add_basic_properties(properties, layout.name, layout.synonym)
    add_text(properties, "TemplateType", layout.kind)


def build_configuration_xml(
    structure: ExtensionStructure,
    extra_roles: list[str] | None = None,
    *,
    format_version: str,
    purpose: str,
    compatibility_mode: str,
    default_run_mode: str,
    script_variant: str,
    interface_compatibility_mode: str,
    include_language: bool,
) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)

    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    config_uuid = stable_uuid(structure.name, "Configuration")
    configuration = ET.SubElement(root, md("Configuration"), {"uuid": config_uuid})

    internal_info = ET.SubElement(configuration, md("InternalInfo"))
    for index, class_id in enumerate(CONTAINED_OBJECT_CLASS_IDS):
        contained = ET.SubElement(internal_info, qname("xr", "ContainedObject"))
        ET.SubElement(contained, qname("xr", "ClassId")).text = class_id
        ET.SubElement(contained, qname("xr", "ObjectId")).text = stable_uuid(
            structure.name, "ContainedObject", str(index), class_id
        )

    properties = ET.SubElement(configuration, md("Properties"))
    add_text(properties, "ObjectBelonging", "Adopted")
    add_text(properties, "Name", structure.name)
    add_synonym(properties, structure.synonym)
    add_text(properties, "Comment")
    add_text(properties, "ConfigurationExtensionPurpose", purpose)
    add_text(properties, "KeepMappingToExtendedConfigurationObjectsByIDs", "true")
    add_text(properties, "NamePrefix", structure.prefix)
    add_text(properties, "ConfigurationExtensionCompatibilityMode", compatibility_mode)
    if default_run_mode:
        add_text(properties, "DefaultRunMode", default_run_mode)
    use_purposes = ET.SubElement(properties, md("UsePurposes"))
    value = ET.SubElement(use_purposes, qname("v8", "Value"))
    value.set(qname("xsi", "type"), "app:ApplicationUsePurpose")
    value.text = "PlatformApplication"
    add_text(properties, "ScriptVariant", script_variant)
    default_roles = ET.SubElement(properties, md("DefaultRoles"))
    if structure.prefix:
        role_name = f"{structure.prefix}ОсновнаяРоль"
        role_item = ET.SubElement(default_roles, qname("xr", "Item"))
        role_item.set(qname("xsi", "type"), "xr:MDObjectRef")
        role_item.text = f"Role.{role_name}"
    add_text(properties, "Vendor")
    add_text(properties, "Version")
    if include_language:
        add_text(properties, "DefaultLanguage", "Language.Русский")
    add_text(properties, "BriefInformation")
    add_text(properties, "DetailedInformation")
    add_text(properties, "Copyright")
    add_text(properties, "VendorInformationAddress")
    add_text(properties, "ConfigurationInformationAddress")
    if interface_compatibility_mode:
        add_text(properties, "InterfaceCompatibilityMode", interface_compatibility_mode)

    child_objects = ET.SubElement(configuration, md("ChildObjects"))
    if include_language:
        add_text(child_objects, "Language", "Русский")
    for obj in structure.objects.get("Subsystems", []):
        add_text(child_objects, "Subsystem", obj.name)
    if structure.prefix:
        add_text(child_objects, "Role", f"{structure.prefix}ОсновнаяРоль")
    for role_name in (extra_roles or []):
        add_text(child_objects, "Role", role_name)
    for tmpl in structure.common_templates:
        add_text(child_objects, "CommonTemplate", tmpl.name)
    # CommonModules: DSL-declared first, then auto-generated scheduled-jobs module
    for obj in structure.objects.get("CommonModules", []):
        add_text(child_objects, "CommonModule", obj.name)
    if structure.scheduled_jobs:
        sj_module = f"{structure.prefix}РегламентныеЗадания"
        add_text(child_objects, "CommonModule", sj_module)
    for sj in structure.scheduled_jobs:
        add_text(child_objects, "ScheduledJob", sj.name)
    for c in structure.constants:
        add_text(child_objects, "FunctionalOption", c.name)
    for dt in structure.defined_types:
        add_text(child_objects, "DefinedType", dt.name)
    for c in structure.constants:
        add_text(child_objects, "Constant", c.name)
    for section in SECTION_ORDER:
        if section in ("Subsystems", "CommonModules"):
            continue
        child_tag = SECTION_TO_CHILD_TAG[section]
        for obj in structure.objects.get(section, []):
            add_text(child_objects, child_tag, obj.name)
    # Auto-add Пользователи catalog if any new Document exists and not already declared
    if _needs_users_catalog(structure):
        add_text(child_objects, "Catalog", "Пользователи")
    for svc in structure.http_services:
        add_text(child_objects, "HTTPService", svc.name)

    return ET.ElementTree(root)


def add_default_form_properties(properties: ET.Element, obj: MetadataObject) -> None:
    object_type = SECTION_TO_CHILD_TAG[obj.section]
    form_names = {form.name for form in obj.forms}

    def form_ref(name: str) -> str | None:
        return f"{object_type}.{obj.name}.Form.{name}" if name in form_names else None

    if obj.section == "Catalogs":
        add_text(properties, "DefaultObjectForm", form_ref("ФормаЭлемента"))
        add_text(properties, "DefaultFolderForm")
        add_text(properties, "DefaultListForm", form_ref("ФормаСписка"))
        add_text(properties, "DefaultChoiceForm", form_ref("ФормаВыбора"))
        add_text(properties, "DefaultFolderChoiceForm")
    elif obj.section == "Documents":
        add_text(properties, "DefaultObjectForm", form_ref("ФормаДокумента"))
        add_text(properties, "DefaultListForm", form_ref("ФормаСписка"))
        add_text(properties, "DefaultChoiceForm")
    else:
        default_form = obj.forms[0].name if obj.forms else ""
        add_text(properties, "DefaultForm", form_ref(default_form) if default_form else None)
        add_text(properties, "AuxiliaryForm")


def add_common_module_properties(properties: ET.Element, obj: MetadataObject) -> None:
    add_basic_properties(properties, obj.name, obj.synonym)
    add_text(properties, "Global", str("global" in obj.flags).lower())
    add_text(properties, "ClientManagedApplication", str("client" in obj.flags).lower())
    add_text(properties, "Server", str("server" in obj.flags).lower())
    add_text(properties, "ExternalConnection", str("externalConnection" in obj.flags).lower())
    add_text(properties, "ClientOrdinaryApplication", "false")
    add_text(properties, "ServerCall", str("call" in obj.flags).lower())
    add_text(properties, "Privileged", str("privileged" in obj.flags).lower())
    add_text(properties, "ReturnValuesReuse", "DontUse")


def add_own_object_properties(properties: ET.Element, obj: MetadataObject) -> None:
    if obj.section == "CommonModules":
        add_common_module_properties(properties, obj)
        return

    add_basic_properties(properties, obj.name, obj.synonym)

    if obj.section == "Enums":
        add_text(properties, "UseStandardCommands", "false")
        add_text(properties, "Characteristics")
        add_text(properties, "QuickChoice", "true")
        add_text(properties, "ChoiceMode", "BothWays")
        add_text(properties, "DefaultListForm")
        add_text(properties, "DefaultChoiceForm")
        add_text(properties, "AuxiliaryListForm")
        add_text(properties, "AuxiliaryChoiceForm")
        add_text(properties, "ListPresentation")
        add_text(properties, "ExtendedListPresentation")
        add_text(properties, "Explanation")
        add_text(properties, "ChoiceHistoryOnInput", "Auto")
    elif obj.section == "Catalogs":
        add_text(properties, "Hierarchical", "false")
        add_text(properties, "CodeLength", "9")
        add_text(properties, "DescriptionLength", "25")
        add_text(properties, "CodeType", "String")
        add_text(properties, "CodeAllowedLength", "Variable")
        add_text(properties, "CheckUnique", "true")
        add_default_form_properties(properties, obj)
        add_text(properties, "UseStandardCommands", "true")
        add_text(properties, "IncludeHelpInContents", "false")
        add_text(properties, "FullTextSearch", "Use")
        add_text(properties, "DataLockControlMode", "Managed")
        add_text(properties, "DataHistory", "Use")
    elif obj.section == "Documents":
        add_text(properties, "Numerator")
        add_text(properties, "NumberType", "String")
        add_text(properties, "NumberLength", "9")
        add_text(properties, "NumberAllowedLength", "Variable")
        add_text(properties, "CheckUnique", "true")
        add_text(properties, "Autonumbering", "true")
        add_text(properties, "Posting", "Allow")
        add_default_form_properties(properties, obj)
        add_text(properties, "UseStandardCommands", "true")
        add_text(properties, "IncludeHelpInContents", "false")
        add_text(properties, "FullTextSearch", "Use")
        add_text(properties, "DataLockControlMode", "Managed")
        add_text(properties, "DataHistory", "Use")
        if obj.register_records:
            records = ET.SubElement(properties, md("RegisterRecords"))
            for register_ref in obj.register_records:
                item = ET.SubElement(records, qname("xr", "Item"))
                item.set(qname("xsi", "type"), "xr:MDObjectRef")
                item.text = register_ref
    elif obj.section == "Reports":
        add_text(properties, "UseStandardCommands", "true")
        add_default_form_properties(properties, obj)
        schema = next((layout for layout in obj.layouts if layout.kind == "DataCompositionSchema"), None)
        add_text(
            properties,
            "MainDataCompositionSchema",
            f"Report.{obj.name}.Template.{schema.name}" if schema else None,
        )
        add_text(properties, "DefaultSettingsForm")
        add_text(properties, "AuxiliarySettingsForm")
        add_text(properties, "DefaultVariantForm")
        add_text(properties, "VariantsStorage")
        add_text(properties, "SettingsStorage")
        add_text(properties, "IncludeHelpInContents", "false")
        add_text(properties, "ExtendedPresentation")
        add_text(properties, "Explanation")
    elif obj.section == "DataProcessors":
        add_text(properties, "UseStandardCommands", "false")
        add_default_form_properties(properties, obj)
        add_text(properties, "IncludeHelpInContents", "true")
        add_text(properties, "ExtendedPresentation")
        add_text(properties, "Explanation")
    elif obj.section == "InformationRegisters":
        periodicity_map = {
            "none": "Nonperiodical",
            "second": "Second",
            "day": "Day",
            "month": "Month",
            "quarter": "Quarter",
            "year": "Year",
        }
        write_mode = "RecorderSubordinate" if obj.recording_mode == "recorder" else "Independent"
        add_text(properties, "UseStandardCommands", "true")
        add_text(properties, "EditType", "InDialog")
        add_text(properties, "DefaultRecordForm")
        add_text(properties, "DefaultListForm")
        add_text(properties, "AuxiliaryRecordForm")
        add_text(properties, "AuxiliaryListForm")
        add_text(properties, "InformationRegisterPeriodicity", periodicity_map.get(obj.periodicity, "Nonperiodical"))
        add_text(properties, "WriteMode", write_mode)
        add_text(properties, "MainFilterOnPeriod", "true" if obj.periodicity != "none" else "false")
        add_text(properties, "IncludeHelpInContents", "false")
        add_text(properties, "DataLockControlMode", "Managed")
        add_text(properties, "FullTextSearch", "DontUse")
        add_text(properties, "EnableTotalsSliceFirst", "false")
        add_text(properties, "EnableTotalsSliceLast", "false")
        add_text(properties, "ListPresentation")
        add_text(properties, "ExtendedListPresentation")
        add_text(properties, "Explanation")
    elif obj.section == "AccumulationRegisters":
        register_type = "Turnovers" if obj.register_type == "turnovers" else "Balances"
        add_text(properties, "UseStandardCommands", "true")
        add_text(properties, "DefaultListForm")
        add_text(properties, "AuxiliaryListForm")
        add_text(properties, "RegisterType", register_type)
        add_text(properties, "IncludeHelpInContents", "false")
        add_text(properties, "DataLockControlMode", "Managed")
        add_text(properties, "FullTextSearch", "DontUse")
        add_text(properties, "EnableTotalsSplitting", "true")
        add_text(properties, "ListPresentation")
        add_text(properties, "ExtendedListPresentation")
        add_text(properties, "Explanation")


AUTO_DOC_ATTRS = [
    # (name, synonym, type_name, required)
    ("Комментарий", "Комментарий", "String", False),
    ("Автор", "Автор", "CatalogRef.Пользователи", True),
]
USERS_CATALOG_UUID = "cb8e38ea-375d-4355-b70d-c8a3867c06f6"


def add_borrowed_object_properties(properties: ET.Element, obj: MetadataObject) -> None:
    add_text(properties, "ObjectBelonging", "Adopted")
    add_text(properties, "Name", obj.name)
    add_text(properties, "Comment")
    add_text(properties, "ExtendedConfigurationObject", obj.extended_uuid)


def add_extended_attr_object(parent: ET.Element, obj: MetadataObject, ext_attr: ExtendedAttrSpec) -> None:
    """Generate XML for a borrowed attribute with extended type (xr:ExtendedProperty)."""
    attr_node = ET.SubElement(parent, md("Attribute"), {"uuid": stable_uuid(obj.section, obj.name, "ExtendedAttr", ext_attr.name)})
    internal_info = ET.SubElement(attr_node, md("InternalInfo"))
    prop_state = ET.SubElement(internal_info, qname("xr", "PropertyState"))
    ET.SubElement(prop_state, qname("xr", "Property")).text = "Type"
    ET.SubElement(prop_state, qname("xr", "State")).text = "MultiState"

    properties = ET.SubElement(attr_node, md("Properties"))
    add_text(properties, "ObjectBelonging", "Adopted")
    add_text(properties, "Name", ext_attr.name)
    add_text(properties, "Comment")
    add_text(properties, "ExtendedConfigurationObject", ext_attr.extended_uuid)

    # Type with xsi:type="xr:ExtendedProperty"
    type_node = ET.SubElement(properties, md("Type"))
    type_node.set(qname("xsi", "type"), "xr:ExtendedProperty")

    # CheckValue — original type from base config
    check_value = ET.SubElement(type_node, qname("xr", "CheckValue"))
    check_value.set(qname("xsi", "type"), "v8:TypeDescription")
    _add_type_tokens(check_value, ext_attr.base_type)

    # ExtendValue — the type(s) we're adding
    extend_value = ET.SubElement(type_node, qname("xr", "ExtendValue"))
    extend_value.set(qname("xsi", "type"), "v8:TypeDescription")
    _add_type_tokens(extend_value, ext_attr.extend_type)


def _add_type_tokens(parent: ET.Element, type_name: str) -> None:
    """Add v8:Type elements (and qualifiers) to a type description parent."""
    v8_ns = NS["v8"]
    qualifiers: dict[str, str] = {}
    for token in split_type_tokens(type_name):
        converted, token_qualifiers = convert_type_token(token)
        qualifiers.update(token_qualifiers)
        if token_qualifiers.get("type_set") == "true":
            ET.SubElement(parent, f"{{{v8_ns}}}TypeSet").text = converted
        else:
            ET.SubElement(parent, f"{{{v8_ns}}}Type").text = converted
    if "string_length" in qualifiers:
        sq = ET.SubElement(parent, f"{{{v8_ns}}}StringQualifiers")
        ET.SubElement(sq, f"{{{v8_ns}}}Length").text = qualifiers["string_length"]
        ET.SubElement(sq, f"{{{v8_ns}}}AllowedLength").text = "Variable"
    if "digits" in qualifiers:
        nq = ET.SubElement(parent, f"{{{v8_ns}}}NumberQualifiers")
        ET.SubElement(nq, f"{{{v8_ns}}}Digits").text = qualifiers["digits"]
        ET.SubElement(nq, f"{{{v8_ns}}}FractionDigits").text = qualifiers["fraction"]
        ET.SubElement(nq, f"{{{v8_ns}}}AllowedSign").text = "Any"
    if "date_fractions" in qualifiers:
        dq = ET.SubElement(parent, f"{{{v8_ns}}}DateQualifiers")
        ET.SubElement(dq, f"{{{v8_ns}}}DateFractions").text = qualifiers["date_fractions"]


def add_child_objects(parent: ET.Element, obj: MetadataObject) -> None:
    child_objects = ET.SubElement(parent, md("ChildObjects"))
    if obj.section == "Enums":
        for value in obj.values:
            value_node = ET.SubElement(
                child_objects,
                md("EnumValue"),
                {"uuid": stable_uuid(obj.section, obj.name, "EnumValue", value.name)},
            )
            properties = ET.SubElement(value_node, md("Properties"))
            add_basic_properties(properties, value.name, value.synonym)
        return

    # Documents in extensions don't support FillFromFillingValue/FillValue on attributes
    stored_object = obj.section not in {"Reports", "DataProcessors", "Documents"}

    if obj.section in {"InformationRegisters", "AccumulationRegisters"}:
        for field_spec in obj.dims:
            add_field_object(child_objects, obj, field_spec, "Dimension", stored_object=True)
        for field_spec in obj.resources:
            add_field_object(child_objects, obj, field_spec, "Resource", stored_object=True)
        for field_spec in obj.attrs:
            add_field_object(child_objects, obj, field_spec, "Attribute", stored_object=True)
    else:
        for field_spec in obj.attrs:
            add_field_object(child_objects, obj, field_spec, "Attribute", stored_object=stored_object)
    for ext_attr in obj.extended_attrs:
        add_extended_attr_object(child_objects, obj, ext_attr)
    for table in obj.tabular_sections:
        add_tabular_section(child_objects, obj, table)
    for form in obj.forms:
        add_form_object(child_objects, obj, form)


def build_subsystem_xml(obj: MetadataObject, *, format_version: str) -> ET.ElementTree:
    """Generate XML for a Subsystem (borrowed or new)."""
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)

    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    subsystem_node = ET.SubElement(root, md("Subsystem"), {"uuid": stable_uuid("Subsystems", obj.name)})

    if obj.origin == "borrowed":
        internal_info = ET.SubElement(subsystem_node, md("InternalInfo"))
        prop_state = ET.SubElement(internal_info, qname("xr", "PropertyState"))
        prop_el = ET.SubElement(prop_state, qname("xr", "Property"))
        prop_el.text = "CommandInterface"
        state_el = ET.SubElement(prop_state, qname("xr", "State"))
        state_el.text = "Extended"

    properties = ET.SubElement(subsystem_node, md("Properties"))

    if obj.origin == "borrowed":
        add_text(properties, "ObjectBelonging", "Adopted")
        add_text(properties, "Name", obj.name)
        add_text(properties, "Comment")
        add_text(properties, "ExtendedConfigurationObject", obj.extended_uuid)
    else:
        add_text(properties, "Name", obj.name)
        add_synonym(properties, obj.synonym)
        add_text(properties, "Comment")
        add_text(properties, "IncludeHelpInContents", "true")
        add_text(properties, "IncludeInCommandInterface", "true")
        add_text(properties, "UseOneCommand", "false")
        add_text(properties, "Explanation")
        add_text(properties, "Picture")

    if obj.content_refs:
        content_el = ET.SubElement(properties, md("Content"))
        for ref in obj.content_refs:
            item = ET.SubElement(content_el, qname("xr", "Item"))
            item.set(qname("xsi", "type"), "xr:MDObjectRef")
            item.text = ref

    ET.SubElement(subsystem_node, md("ChildObjects"))
    return ET.ElementTree(root)


def build_metadata_object_xml(obj: MetadataObject, *, format_version: str, internal_info_lookup: dict | None = None) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)

    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    object_tag = SECTION_TO_CHILD_TAG[obj.section]
    object_node = ET.SubElement(
        root,
        md(object_tag),
        {"uuid": stable_uuid(obj.section, obj.name)},
    )

    if obj.section != "CommonModules":
        # Always use stable_uuid for TypeIds - base config TypeIds are already registered
        # by the platform and would conflict if reused in the extension
        add_internal_info(object_node, obj)

    properties = ET.SubElement(object_node, md("Properties"))
    if obj.origin == "borrowed":
        add_borrowed_object_properties(properties, obj)
    else:
        add_own_object_properties(properties, obj)

    if obj.section != "CommonModules":
        add_child_objects(object_node, obj)

    return ET.ElementTree(root)


def indent_xml(tree: ET.ElementTree) -> None:
    ET.indent(tree, space="\t", level=0)


def write_xml(tree: ET.ElementTree, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    indent_xml(tree)
    tree.write(str(output_path), encoding="UTF-8", xml_declaration=True, short_empty_elements=True)
    force_root_namespace_declarations(output_path)
    # Normalize to UTF-8 BOM + CRLF + double-quoted declaration + no space before /> (required by 1C on Windows)
    text = output_path.read_text(encoding="UTF-8")
    text = text.replace("<?xml version=\'1.0\' encoding=\'UTF-8\'?>",
                        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>")
    text = text.replace(" />", "/>")
    text = text.replace("\n", "\r\n")
    output_path.write_bytes(b"\xef\xbb\xbf" + text.encode("UTF-8"))


def force_root_namespace_declarations(output_path: Path) -> None:
    """ElementTree omits prefixes used only in QName text/attribute values; 1C expects them."""
    text = output_path.read_text(encoding="UTF-8")
    lines = text.splitlines()
    if len(lines) < 2 or not lines[1].startswith("<MetaDataObject "):
        return

    attrs = [f'xmlns="{MD_NS}"']
    attrs.extend(f'xmlns:{prefix}="{uri}"' for prefix, uri in NS.items())
    version = lines[1].split('version="', 1)[1].split('"', 1)[0]
    lines[1] = f'<MetaDataObject {" ".join(attrs)} version="{version}">'
    output_path.write_text("\n".join(lines) + "\n", encoding="UTF-8")


def create_metadata_type_directories(
    structure: ExtensionStructure,
    extension_root: Path,
    *,
    include_language: bool,
) -> list[Path]:
    created: list[Path] = []

    if include_language:
        language_dir = extension_root / "Languages"
        language_dir.mkdir(parents=True, exist_ok=True)
        language_xml = ET.Element(md("MetaDataObject"), {"version": "2.20"})
        language = ET.SubElement(
            language_xml,
            md("Language"),
            {"uuid": stable_uuid("Language", "Русский")},
        )
        ET.SubElement(language, md("InternalInfo"))
        properties = ET.SubElement(language, md("Properties"))
        add_text(properties, "Name", "Русский")
        add_text(properties, "Comment")
        add_text(properties, "LanguageCode", "ru")
        write_xml(ET.ElementTree(language_xml), language_dir / "Русский.xml")
        created.append(language_dir)

    for section in SECTION_ORDER:
        section_dir = extension_root / SECTION_TO_DIR[section]
        section_dir.mkdir(parents=True, exist_ok=True)
        created.append(section_dir)

    return created


FORM_NS = "http://v8.1c.ru/8.3/xcf/logform"
FORM_NS_DECLS = {
    "": FORM_NS,
    "app": NS["app"],
    "cfg": NS["cfg"],
    "dcscor": "http://v8.1c.ru/8.1/data-composition-system/core",
    "dcssch": "http://v8.1c.ru/8.1/data-composition-system/schema",
    "dcsset": "http://v8.1c.ru/8.1/data-composition-system/settings",
    "ent": NS["ent"],
    "lf": NS["lf"],
    "style": NS["style"],
    "sys": NS["sys"],
    "v8": NS["v8"],
    "v8ui": NS["v8ui"],
    "web": NS["web"],
    "win": NS["win"],
    "xr": NS["xr"],
    "xs": NS["xs"],
    "xsi": NS["xsi"],
}


def _infer_form_kind(form_name: str) -> str:
    """Infer form kind from name: element/document, list, choice."""
    n = form_name.lower()
    if any(k in n for k in ["список", "списка", "list"]):
        return "list"
    if any(k in n for k in ["выбор", "выбора", "choice"]):
        return "choice"
    return "element"


def _object_type_str(obj: MetadataObject) -> str:
    return SECTION_TO_CHILD_TAG[obj.section]


def _build_form_xml_new(obj: MetadataObject, form: FormSpec, format_version: str) -> str:  # noqa: F811
    """Build Ext/Form.xml content for a new (non-borrowed) form.

    Delegates to build_form_xml module for proper full-layout generation:
    - Forms for catalogs/documents: two-column layout, command bar, tabs per TabularSection
    - List/choice forms: DynamicList table with BSP command bar groups
    """
    import importlib.util, sys as _sys
    _here = Path(__file__).parent
    _spec = importlib.util.spec_from_file_location("build_form_xml", _here / "build_form_xml.py")
    if _spec is None or _spec.loader is None:
        # fallback to minimal form if module not found
        return _build_form_xml_new_minimal(obj, form, format_version)
    _bfx = importlib.util.module_from_spec(_spec)
    # Регистрируем до exec_module — иначе dataclasses.__module__ не найдут себя
    _sys.modules.setdefault("build_form_xml", _bfx)
    _spec.loader.exec_module(_bfx)  # type: ignore[union-attr]

    kind = _infer_form_kind(form.name)
    is_catalog = obj.section == "Catalogs"
    is_document = obj.section == "Documents"
    obj_kind_str = _object_type_str(obj)  # "Catalog" | "Document" | ...

    # Determine form_type for build_form_xml
    if kind == "list":
        form_type = "catalog_list" if is_catalog else "document_list"
    elif kind == "choice":
        form_type = "catalog_choice"
    else:
        form_type = "catalog_object" if is_catalog else "document_object"

    # Build FormSpec for build_form_xml
    bfx_spec = _bfx.FormSpec(form_type=form_type, object_name=obj.name)

    if kind in ("list",):
        # Columns: standard attrs + object attrs
        if is_catalog:
            bfx_spec.list_columns = [
                _bfx.AttrDef("Наименование", "Список.Description"),
                _bfx.AttrDef("Код", "Список.Code"),
            ]
        else:
            bfx_spec.list_columns = [
                _bfx.AttrDef("Номер", "Список.Number"),
                _bfx.AttrDef("Дата", "Список.Date"),
            ]
        for attr in obj.attrs:
            # Skip Комментарий and Автор in list forms
            if attr.name in ("Комментарий", "Автор"):
                continue
            bfx_spec.list_columns.append(_bfx.AttrDef(attr.name, f"Список.{attr.name}"))
    elif kind != "choice":
        # Object form: build attrs and tabs
        for attr in obj.attrs:
            # Комментарий and Автор are handled by the form generator automatically for documents
            if is_document and attr.name in ("Комментарий", "Автор"):
                continue
            bfx_spec.attrs.append(_bfx.AttrDef(attr.name, f"Объект.{attr.name}"))
        for tab in obj.tabular_sections:
            tab_def = _bfx.TabDef(name=tab.name, synonym=tab.synonym)
            for col in tab.attributes:
                tab_def.columns.append(
                    _bfx.TabColDef(name=col.name, data_path=f"Объект.{tab.name}.{col.name}")
                )
            bfx_spec.tabs.append(tab_def)

    if kind == "choice":
        root = _bfx.build_list_form_xml(bfx_spec, is_choice=True)
    elif kind == "list":
        root = _bfx.build_list_form_xml(bfx_spec, is_choice=False)
    else:
        root = _bfx.build_object_form_xml(bfx_spec)

    xml_str = _bfx.to_xml_string(root)
    # Strip BOM (will be added by _write_xml_text) and normalize line endings
    return xml_str.lstrip("﻿")


def _build_form_xml_new_minimal(obj: MetadataObject, form: FormSpec, format_version: str) -> str:
    """Fallback: minimal empty form when build_form_xml.py is not available."""
    ET.register_namespace("", FORM_NS)
    for prefix, uri in FORM_NS_DECLS.items():
        if prefix:
            ET.register_namespace(prefix, uri)

    root = ET.Element(f"{{{FORM_NS}}}Form")
    root.set("version", format_version)
    kind = _infer_form_kind(form.name)
    obj_type = _object_type_str(obj)
    cfg_ns = NS["cfg"]
    v8_ns = NS["v8"]
    xsi_ns = NS["xsi"]

    if kind == "element":
        ET.SubElement(root, f"{{{FORM_NS}}}WindowOpeningMode").text = "LockOwnerWindow"
        ET.SubElement(root, f"{{{FORM_NS}}}UseForFoldersAndItems").text = "Items"
        bar = ET.SubElement(root, f"{{{FORM_NS}}}AutoCommandBar")
        bar.set("name", "")
        bar.set("id", "-1")
        ET.SubElement(root, f"{{{FORM_NS}}}ChildItems")
        attrs = ET.SubElement(root, f"{{{FORM_NS}}}Attributes")
        attr = ET.SubElement(attrs, f"{{{FORM_NS}}}Attribute")
        attr.set("name", "Объект")
        attr.set("id", "1")
        type_el = ET.SubElement(attr, f"{{{FORM_NS}}}Type")
        ET.SubElement(type_el, f"{{{v8_ns}}}Type").text = f"cfg:{obj_type}Object.{obj.name}"
        ET.SubElement(attr, f"{{{FORM_NS}}}MainAttribute").text = "true"
        ET.SubElement(attr, f"{{{FORM_NS}}}SavedData").text = "true"
    else:
        choice_mode = kind == "choice"
        bar = ET.SubElement(root, f"{{{FORM_NS}}}AutoCommandBar")
        bar.set("name", "")
        bar.set("id", "-1")
        if choice_mode:
            ET.SubElement(root, f"{{{FORM_NS}}}WindowOpeningMode").text = "LockOwnerWindow"
        ET.SubElement(root, f"{{{FORM_NS}}}ChildItems")
        attrs = ET.SubElement(root, f"{{{FORM_NS}}}Attributes")
        attr = ET.SubElement(attrs, f"{{{FORM_NS}}}Attribute")
        attr.set("name", "Список")
        attr.set("id", "1")
        type_el = ET.SubElement(attr, f"{{{FORM_NS}}}Type")
        ET.SubElement(type_el, f"{{{v8_ns}}}Type").text = "cfg:DynamicList"
        ET.SubElement(attr, f"{{{FORM_NS}}}MainAttribute").text = "true"
        settings = ET.SubElement(attr, f"{{{FORM_NS}}}Settings")
        settings.set(f"{{{xsi_ns}}}type", "DynamicList")
        ET.SubElement(settings, f"{{{FORM_NS}}}ManualQuery").text = "false"
        ET.SubElement(settings, f"{{{FORM_NS}}}DynamicDataRead").text = "true"
        ET.SubElement(settings, f"{{{FORM_NS}}}MainTable").text = f"{obj_type}.{obj.name}"

    tree = ET.ElementTree(root)
    ET.indent(tree, space="\t", level=0)
    import io
    buf = io.BytesIO()
    tree.write(buf, encoding="UTF-8", xml_declaration=True, short_empty_elements=True)
    text = buf.getvalue().decode("UTF-8")
    # Fix namespace declarations on root element
    lines = text.splitlines()
    if len(lines) >= 2 and lines[1].startswith("<Form "):
        decls = [f'xmlns="{FORM_NS}"']
        decls += [f'xmlns:{p}="{u}"' for p, u in FORM_NS_DECLS.items() if p]
        lines[1] = f'<Form {" ".join(decls)} version="{format_version}">'
    text = "\n".join(lines) + "\n"
    text = text.replace("<?xml version='1.0' encoding='UTF-8'?>",
                        '<?xml version="1.0" encoding="UTF-8"?>')
    text = text.replace(" />", "/>")
    return text


def _build_form_xml_borrowed(format_version: str) -> str:
    """Build minimal Ext/Form.xml for a borrowed form."""
    ET.register_namespace("", FORM_NS)
    for prefix, uri in FORM_NS_DECLS.items():
        if prefix:
            ET.register_namespace(prefix, uri)

    root = ET.Element(f"{{{FORM_NS}}}Form")
    root.set("version", format_version)
    bar = ET.SubElement(root, f"{{{FORM_NS}}}AutoCommandBar")
    bar.set("name", "")
    bar.set("id", "-1")
    ET.SubElement(root, f"{{{FORM_NS}}}ChildItems")
    ET.SubElement(root, f"{{{FORM_NS}}}Attributes")
    base = ET.SubElement(root, f"{{{FORM_NS}}}BaseForm")
    base.set("version", format_version)
    bar2 = ET.SubElement(base, f"{{{FORM_NS}}}AutoCommandBar")
    bar2.set("name", "")
    bar2.set("id", "-1")
    ET.SubElement(base, f"{{{FORM_NS}}}ChildItems")
    ET.SubElement(base, f"{{{FORM_NS}}}Attributes")

    tree = ET.ElementTree(root)
    ET.indent(tree, space="\t", level=0)
    import io
    buf = io.BytesIO()
    tree.write(buf, encoding="UTF-8", xml_declaration=True, short_empty_elements=True)
    text = buf.getvalue().decode("UTF-8")
    lines = text.splitlines()
    if len(lines) >= 2 and lines[1].startswith("<Form "):
        decls = [f'xmlns="{FORM_NS}"']
        decls += [f'xmlns:{p}="{u}"' for p, u in FORM_NS_DECLS.items() if p]
        lines[1] = f'<Form {" ".join(decls)} version="{format_version}">'
    text = "\n".join(lines) + "\n"
    text = text.replace("<?xml version='1.0' encoding='UTF-8'?>",
                        '<?xml version="1.0" encoding="UTF-8"?>')
    text = text.replace(" />", "/>")
    return text


def _write_xml_text(path: Path, content: str) -> None:
    """Write XML text with BOM + CRLF normalization."""
    content = content.replace("\n", "\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + content.encode("UTF-8"))


def _build_form_meta_xml(obj: MetadataObject, form: FormSpec, format_version: str) -> str:
    """Build Forms/ФормаЭлемента.xml (form metadata file)."""
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)

    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    form_node = ET.SubElement(root, md("Form"), {"uuid": stable_uuid(obj.section, obj.name, "Form", form.name)})

    if form.origin == "borrowed" and form.extended_uuid:
        internal_info = ET.SubElement(form_node, md("InternalInfo"))
        prop_state = ET.SubElement(internal_info, qname("xr", "PropertyState"))
        ET.SubElement(prop_state, qname("xr", "Property")).text = "Form"
        ET.SubElement(prop_state, qname("xr", "State")).text = "Extended"
        properties = ET.SubElement(form_node, md("Properties"))
        add_text(properties, "ObjectBelonging", "Adopted")
        add_text(properties, "Name", form.name)
        add_text(properties, "Comment")
        add_text(properties, "ExtendedConfigurationObject", form.extended_uuid)
        add_text(properties, "FormType", "Managed")
    else:
        properties = ET.SubElement(form_node, md("Properties"))
        add_basic_properties(properties, form.name, form.synonym)
        add_text(properties, "FormType", "Managed")
        add_text(properties, "IncludeHelpInContents", "false")
        use_purposes = ET.SubElement(properties, md("UsePurposes"))
        v = ET.SubElement(use_purposes, qname("v8", "Value"))
        v.set(qname("xsi", "type"), "app:ApplicationUsePurpose")
        v.text = "PlatformApplication"
        v2 = ET.SubElement(use_purposes, qname("v8", "Value"))
        v2.set(qname("xsi", "type"), "app:ApplicationUsePurpose")
        v2.text = "MobilePlatformApplication"

    tree = ET.ElementTree(root)
    ET.indent(tree, space="\t", level=0)
    import io as _io
    buf = _io.BytesIO()
    tree.write(buf, encoding="UTF-8", xml_declaration=True, short_empty_elements=True)
    text = buf.getvalue().decode("UTF-8")
    lines = text.splitlines()
    if len(lines) >= 2:
        attrs = [f'xmlns="{MD_NS}"']
        attrs.extend(f'xmlns:{p}="{u}"' for p, u in NS.items())
        version = lines[1].split('version="', 1)[1].split('"', 1)[0]
        lines[1] = f'<MetaDataObject {" ".join(attrs)} version="{version}">'
    text = "\n".join(lines) + "\n"
    text = text.replace("<?xml version='1.0' encoding='UTF-8'?>",
                        '<?xml version="1.0" encoding="UTF-8"?>')
    text = text.replace(" />", "/>")
    return text


def write_form_files(
    obj: MetadataObject,
    section_dir: Path,
    *,
    format_version: str,
) -> list[Path]:
    """Generate form files for all forms declared on an object."""
    written: list[Path] = []
    if not obj.forms:
        return written

    obj_dir = section_dir / obj.name
    for form in obj.forms:
        forms_dir = obj_dir / "Forms"
        forms_dir.mkdir(parents=True, exist_ok=True)

        # 1. Forms/ФормаЭлемента.xml — form metadata file
        meta_path = forms_dir / f"{form.name}.xml"
        _write_xml_text(meta_path, _build_form_meta_xml(obj, form, format_version))
        written.append(meta_path)

        # 2. Forms/ФормаЭлемента/Ext/Form.xml — form layout
        ext_dir = forms_dir / form.name / "Ext"
        ext_dir.mkdir(parents=True, exist_ok=True)
        form_xml_path = ext_dir / "Form.xml"
        if form.origin == "borrowed" and form.extended_uuid:
            content = _build_form_xml_borrowed(format_version)
        else:
            content = _build_form_xml_new(obj, form, format_version)
        _write_xml_text(form_xml_path, content)
        written.append(form_xml_path)

        # 3. Forms/.../Ext/Form/Module.bsl — BSP-aware module
        module_dir = ext_dir / "Form"
        module_dir.mkdir(parents=True, exist_ok=True)
        module_path = module_dir / "Module.bsl"
        pf_infos = [
            PrintFormInfo(pf.presentation, pf.identifier, pf.layout_name)
            for pf in obj.print_forms
        ]
        patch_form_module(module_path, obj.section, form.name, obj.bsp, pf_infos)
        written.append(module_path)

    return written


def write_metadata_object_xml_files(
    structure: ExtensionStructure,
    extension_root: Path,
    *,
    format_version: str,
    internal_info_lookup: dict | None = None,
) -> list[Path]:
    written: list[Path] = []
    for section in SECTION_ORDER:
        section_dir = extension_root / SECTION_TO_DIR[section]
        section_dir.mkdir(parents=True, exist_ok=True)
        for obj in structure.objects.get(section, []):
            output_path = section_dir / f"{obj.name}.xml"
            if section == "Subsystems":
                tree = build_subsystem_xml(obj, format_version=format_version)
            else:
                # Auto-inject Комментарий and Автор for new Documents
                if section == "Documents" and obj.origin == "new":
                    _inject_doc_auto_attrs(obj)
                tree = build_metadata_object_xml(obj, format_version=format_version, internal_info_lookup=internal_info_lookup)
            write_xml(tree, output_path)
            written.append(output_path)
            if section == "CommonModules":
                module_path = section_dir / obj.name / "Ext" / "Module.bsl"
                patch_common_module(module_path)
                written.append(module_path)
            elif section in ("Catalogs", "Documents") and obj.origin == "new":
                # ObjectModule.bsl
                obj_module_path = section_dir / obj.name / "Ext" / "ObjectModule.bsl"
                pf_infos = [
                    PrintFormInfo(pf.presentation, pf.identifier, pf.layout_name)
                    for pf in obj.print_forms
                ]
                patch_object_module(obj_module_path, section, obj.bsp)
                written.append(obj_module_path)
                # ManagerModule.bsl
                mgr_module_path = section_dir / obj.name / "Ext" / "ManagerModule.bsl"
                patch_manager_module(mgr_module_path, obj.bsp, pf_infos)
                written.append(mgr_module_path)
            elif section in ("InformationRegisters", "AccumulationRegisters") and obj.origin == "new":
                # RecordSetModule.bsl
                rs_path = section_dir / obj.name / "Ext" / "RecordSetModule.bsl"
                patch_recordset_module(rs_path)
                written.append(rs_path)
            form_files = write_form_files(obj, section_dir, format_version=format_version)
            written.extend(form_files)
    return written


def metadata_ref_for_object(obj: MetadataObject) -> str:
    return f"{SECTION_TO_CHILD_TAG[obj.section]}.{obj.name}"


def child_metadata_entries(obj: MetadataObject) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    base = metadata_ref_for_object(obj)
    if obj.section == "CommonModules":
        return entries
    if obj.section == "Enums":
        for value in obj.values:
            entries.append((
                f"{base}.EnumValue.{value.name}",
                stable_uuid(obj.section, obj.name, "EnumValue", value.name),
            ))
        return entries
    if obj.section in {"InformationRegisters", "AccumulationRegisters"}:
        for field_spec in obj.dims:
            entries.append((f"{base}.Dimension.{field_spec.name}", stable_uuid(obj.section, obj.name, "Dimension", field_spec.name)))
        for field_spec in obj.resources:
            entries.append((f"{base}.Resource.{field_spec.name}", stable_uuid(obj.section, obj.name, "Resource", field_spec.name)))
        for field_spec in obj.attrs:
            entries.append((f"{base}.Attribute.{field_spec.name}", stable_uuid(obj.section, obj.name, "Attribute", field_spec.name)))
    else:
        for field_spec in obj.attrs:
            entries.append((f"{base}.Attribute.{field_spec.name}", stable_uuid(obj.section, obj.name, "Attribute", field_spec.name)))
    for table in obj.tabular_sections:
        table_id = stable_uuid(obj.section, obj.name, "TabularSection", table.name)
        entries.append((f"{base}.TabularSection.{table.name}", table_id))
        for field_spec in table.attributes:
            entries.append((
                f"{base}.TabularSection.{table.name}.Attribute.{field_spec.name}",
                stable_uuid(obj.section, obj.name, "TabularSection", table.name, "Attribute", field_spec.name),
            ))
    return entries


def file_sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def write_role_xml(structure: ExtensionStructure, extension_root: Path, *, format_version: str) -> Path | None:
    if not structure.prefix:
        return None
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    role_name = f"{structure.prefix}ОсновнаяРоль"
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    role_node = ET.SubElement(root, md("Role"), {"uuid": stable_uuid("Role", role_name)})
    properties = ET.SubElement(role_node, md("Properties"))
    add_text(properties, "Name", role_name)
    add_synonym(properties, "")
    add_text(properties, "Comment")
    tree = ET.ElementTree(root)
    output_path = extension_root / "Roles" / f"{role_name}.xml"
    write_xml(tree, output_path)
    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build 1C extension Configuration.xml")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base-config", type=Path)
    parser.add_argument("--format-version", default="2.20")
    parser.add_argument("--purpose", default="Customization", choices=["Patch", "Customization", "AddOn"])
    parser.add_argument("--compatibility-mode", default="Version8_3_27")
    parser.add_argument("--default-run-mode", default="ManagedApplication")
    parser.add_argument("--script-variant", default="Russian", choices=["Russian", "English"])
    parser.add_argument("--interface-compatibility-mode", default="TaxiEnableVersion8_2")
    parser.add_argument("--include-language", action="store_true")
    parser.add_argument("--no-type-dirs", action="store_true")
    parser.add_argument("--no-object-xml", action="store_true")
    parser.add_argument("--dump-info", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    structure = parse_structure(args.input, base_config=args.base_config)
    internal_info_lookup = build_base_config_internal_info_lookup(args.base_config) if args.base_config else None
    output_path = args.output
    if output_path.suffix.lower() != ".xml":
        output_path = output_path / "Configuration.xml"
    extension_root = output_path.parent

    auto_role_names = compute_auto_role_names(structure)
    tree = build_configuration_xml(
        structure,
        extra_roles=auto_role_names,
        format_version=args.format_version,
        purpose=args.purpose,
        compatibility_mode=args.compatibility_mode,
        default_run_mode=args.default_run_mode,
        script_variant=args.script_variant,
        interface_compatibility_mode=args.interface_compatibility_mode,
        include_language=args.include_language,
    )
    write_xml(tree, output_path)
    if not args.no_type_dirs:
        create_metadata_type_directories(structure, extension_root, include_language=args.include_language)
    if not args.no_object_xml:
        written = write_metadata_object_xml_files(
            structure, extension_root,
            format_version=args.format_version,
            internal_info_lookup=internal_info_lookup,
        )
        print(f"Generated {len(written)} metadata object files")
    write_role_xml(structure, extension_root, format_version=args.format_version)
    written_roles = write_auto_roles(structure, extension_root, format_version=args.format_version)
    write_extra_metadata(structure, extension_root, format_version=args.format_version)
    written_svc = write_http_service_files(structure, extension_root, format_version=args.format_version)
    if written_svc:
        print(f"Generated {len(written_svc)} HTTP service files")
    print(f"Generated {output_path}")

def _needs_users_catalog(structure: ExtensionStructure) -> bool:
    """True if extension has new Documents but Пользователи not already declared."""
    has_new_doc = any(
        obj.origin == "new"
        for obj in structure.objects.get("Documents", [])
    )
    if not has_new_doc:
        return False
    existing_catalogs = {obj.name for obj in structure.objects.get("Catalogs", [])}
    return "Пользователи" not in existing_catalogs


def _inject_doc_auto_attrs(obj: MetadataObject) -> None:
    """Inject Комментарий and Автор attrs into a new Document if not already present."""
    existing = {a.name for a in obj.attrs}
    for name, synonym, type_name, required in AUTO_DOC_ATTRS:
        if name not in existing:
            obj.attrs.append(FieldSpec(name, synonym, type_name, required))



# ─── Auto-role generation ─────────────────────────────────────────────────────

ROLES_NS = "http://v8.1c.ru/8.2/roles"

CATALOG_STD_ATTRS = [
    "PredefinedDataName", "Predefined", "Ref", "DeletionMark",
    "IsFolder", "Owner", "Parent", "Description", "Code",
]

CONFIGURATION_RIGHTS = [
    "ThinClient", "WebClient", "MobileClient",
    "MainWindowModeNormal", "MainWindowModeWorkplace",
    "MainWindowModeEmbeddedWorkplace", "MainWindowModeFullscreenWorkplace",
    "MainWindowModeKiosk", "AnalyticsSystemClient", "SaveUserData", "Output",
]


def _rights_block(obj_name: str, rights: list[tuple[str, bool]]) -> list[str]:
    lines = ["\t<object>", f"\t\t<name>{obj_name}</name>"]
    for name, value in rights:
        lines += ["\t\t<right>", f"\t\t\t<name>{name}</name>",
                  f"\t\t\t<value>{'true' if value else 'false'}</value>", "\t\t</right>"]
    lines.append("\t</object>")
    return lines


def _config_block(ext_name: str) -> list[str]:
    return _rights_block(
        f"Configuration.{ext_name}",
        [(r, True) for r in CONFIGURATION_RIGHTS],
    )


def _build_rights_xml(ext_name: str, blocks: list[list[str]]) -> str:
    """blocks: ordered object blocks including config block at desired position."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<Rights xmlns="{ROLES_NS}" xmlns:xs="http://www.w3.org/2001/XMLSchema"'
        f' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        f' xsi:type="Rights" version="2.20">',
        "\t<setForNewObjects>false</setForNewObjects>",
        "\t<setForAttributesByDefault>true</setForAttributesByDefault>",
        "\t<independentRightsOfChildObjects>false</independentRightsOfChildObjects>",
    ]
    for block in blocks:
        lines.extend(block)
    lines += ["</Rights>", ""]
    return "\r\n".join(lines)


def _write_role(role_name: str, extension_root: Path, *, format_version: str,
                rights_xml: str) -> None:
    """Write role metadata XML + Ext/Rights.xml."""
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    role_node = ET.SubElement(root, md("Role"), {"uuid": stable_uuid("Role", role_name)})
    props = ET.SubElement(role_node, md("Properties"))
    add_text(props, "Name", role_name)
    add_synonym(props, "")
    add_text(props, "Comment")
    write_xml(ET.ElementTree(root), extension_root / "Roles" / f"{role_name}.xml")

    ext_dir = extension_root / "Roles" / role_name / "Ext"
    ext_dir.mkdir(parents=True, exist_ok=True)
    (ext_dir / "Rights.xml").write_bytes(b"\xef\xbb\xbf" + rights_xml.encode("UTF-8"))


def _auto_role_name(prefix: str, obj: MetadataObject, flavour: str) -> str:
    if obj.section in ("Reports", "DataProcessors"):
        return f"{prefix}Использование{obj.name}"
    if obj.section == "Subsystems":
        return f"{prefix}ПросмотрПодсистемы{obj.name}"
    if flavour == "read":
        return f"{prefix}Чтение{obj.name}"
    return f"{prefix}ДобавлениеИзменение{obj.name}"


def _catalog_read_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"Catalog.{obj.name}"
    main = _rights_block(ref, [("Read", True), ("View", True), ("InputByString", True)])
    std = [_rights_block(f"{ref}.StandardAttribute.{a}", [("Edit", False)])
           for a in CATALOG_STD_ATTRS]
    attr_blocks = [_rights_block(f"{ref}.Attribute.{a.name}", [("Edit", False)])
                   for a in obj.attrs]
    return _build_rights_xml(ext_name, [main] + std + [_config_block(ext_name)] + attr_blocks)


def _catalog_write_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"Catalog.{obj.name}"
    rights = [
        ("Read", True), ("Insert", True), ("Update", True),
        ("View", True), ("InteractiveInsert", True), ("Edit", True),
        ("InteractiveSetDeletionMark", True), ("InteractiveClearDeletionMark", True),
        ("InputByString", True),
    ]
    return _build_rights_xml(ext_name, [_rights_block(ref, rights), _config_block(ext_name)])


def _document_read_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"Document.{obj.name}"
    rights = [("Read", True), ("View", True), ("InputByString", True)]
    return _build_rights_xml(ext_name, [_config_block(ext_name), _rights_block(ref, rights)])


def _document_write_xml(ext_name: str, obj: MetadataObject,
                        accum_registers: list[str]) -> str:
    ref = f"Document.{obj.name}"
    doc_rights = [
        ("Read", True), ("Insert", True), ("Update", True),
        ("Posting", True), ("UndoPosting", True), ("View", True),
        ("InteractiveInsert", True), ("Edit", True),
        ("InteractiveSetDeletionMark", True), ("InteractiveClearDeletionMark", True),
        ("InteractivePosting", True), ("InteractivePostingRegular", True),
        ("InteractiveUndoPosting", True), ("InteractiveChangeOfPosted", True),
        ("InputByString", True),
    ]
    reg_rights = [("Read", True), ("Update", True), ("View", True), ("Edit", True)]
    blocks = [_config_block(ext_name), _rights_block(ref, doc_rights)]
    for reg in accum_registers:
        blocks.append(_rights_block(f"AccumulationRegister.{reg}", reg_rights))
    return _build_rights_xml(ext_name, blocks)


def _inforeg_read_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"InformationRegister.{obj.name}"
    return _build_rights_xml(
        ext_name,
        [_rights_block(ref, [("Read", True), ("View", True)]), _config_block(ext_name)],
    )


def _inforeg_write_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"InformationRegister.{obj.name}"
    # recorder: no Insert (records created by registrar); independent: full write
    if obj.recording_mode == "recorder":
        rights = [("Read", True), ("Update", True), ("View", True), ("Edit", True)]
    else:
        rights = [("Read", True), ("Insert", True), ("Update", True),
                  ("View", True), ("Edit", True)]
    return _build_rights_xml(ext_name, [_rights_block(ref, rights), _config_block(ext_name)])


def _accumreg_read_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"AccumulationRegister.{obj.name}"
    rights = [("Read", True), ("Update", True), ("View", True), ("Edit", True)]
    return _build_rights_xml(
        ext_name,
        [_config_block(ext_name), _rights_block(ref, rights)],
    )


def _report_dp_xml(ext_name: str, obj: MetadataObject) -> str:
    type_tag = "Report" if obj.section == "Reports" else "DataProcessor"
    ref = f"{type_tag}.{obj.name}"
    return _build_rights_xml(
        ext_name,
        [_rights_block(ref, [("Use", True), ("View", True)]), _config_block(ext_name)],
    )


def _subsystem_view_xml(ext_name: str, obj: MetadataObject) -> str:
    ref = f"Subsystem.{obj.name}"
    return _build_rights_xml(
        ext_name,
        [_config_block(ext_name), _rights_block(ref, [("View", True)])],
    )


def _find_accum_registrars(structure: ExtensionStructure, doc_name: str) -> list[str]:
    """Return names of new AccumulationRegisters that list this document as registrar."""
    result = []
    for obj in structure.objects.get("AccumulationRegisters", []):
        if obj.origin == "new" and f"DocumentRef.{doc_name}" in obj.registrars:
            result.append(obj.name)
    return result


def compute_auto_role_names(structure: ExtensionStructure) -> list[str]:
    prefix = structure.prefix
    names: list[str] = []
    for section in SECTION_ORDER:
        for obj in structure.objects.get(section, []):
            if obj.origin != "new":
                continue
            if section in ("CommonModules", "Enums"):
                continue
            if section == "Subsystems":
                names.append(_auto_role_name(prefix, obj, "view"))
                continue
            if section in ("Reports", "DataProcessors"):
                names.append(_auto_role_name(prefix, obj, "use"))
                continue
            # Read role for all
            names.append(_auto_role_name(prefix, obj, "read"))
            # Write role: not for AccumulationRegisters
            if section != "AccumulationRegisters":
                names.append(_auto_role_name(prefix, obj, "write"))
    return names


def write_auto_roles(
    structure: ExtensionStructure,
    extension_root: Path,
    *,
    format_version: str,
) -> list[str]:
    prefix = structure.prefix
    ext_name = structure.name
    role_names: list[str] = []

    for section in SECTION_ORDER:
        for obj in structure.objects.get(section, []):
            if obj.origin != "new":
                continue
            if section in ("CommonModules", "Enums"):
                continue

            if section == "Subsystems":
                rname = _auto_role_name(prefix, obj, "view")
                _write_role(rname, extension_root, format_version=format_version,
                            rights_xml=_subsystem_view_xml(ext_name, obj))
                role_names.append(rname)
                continue

            if section in ("Reports", "DataProcessors"):
                rname = _auto_role_name(prefix, obj, "use")
                _write_role(rname, extension_root, format_version=format_version,
                            rights_xml=_report_dp_xml(ext_name, obj))
                role_names.append(rname)
                continue

            # Read role
            rname_read = _auto_role_name(prefix, obj, "read")
            if section == "Catalogs":
                rx = _catalog_read_xml(ext_name, obj)
            elif section == "Documents":
                rx = _document_read_xml(ext_name, obj)
            elif section == "InformationRegisters":
                rx = _inforeg_read_xml(ext_name, obj)
            else:  # AccumulationRegisters
                rx = _accumreg_read_xml(ext_name, obj)
            _write_role(rname_read, extension_root, format_version=format_version,
                        rights_xml=rx)
            role_names.append(rname_read)

            if section == "AccumulationRegisters":
                continue  # no write role for accumulation registers

            # Write role
            rname_write = _auto_role_name(prefix, obj, "write")
            if section == "Catalogs":
                rx = _catalog_write_xml(ext_name, obj)
            elif section == "Documents":
                accum = _find_accum_registrars(structure, obj.name)
                rx = _document_write_xml(ext_name, obj, accum)
            else:  # InformationRegisters
                rx = _inforeg_write_xml(ext_name, obj)
            _write_role(rname_write, extension_root, format_version=format_version,
                        rights_xml=rx)
            role_names.append(rname_write)

    return role_names


# ─── Constants, DefinedTypes, ScheduledJobs, CommonTemplates ──────────────────

def build_constant_xml(spec: ConstantSpec, *, format_version: str) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("Constant"), {"uuid": stable_uuid("Constant", spec.name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", spec.name)
    add_synonym(props, spec.synonym)
    add_text(props, "Comment")
    add_type_description(props, spec.type_name)
    add_text(props, "PasswordMode", "false")
    add_text(props, "Format")
    add_text(props, "EditFormat")
    add_text(props, "ToolTip")
    add_text(props, "MarkNegatives", "false")
    add_text(props, "Mask")
    add_text(props, "MultiLine", "false")
    add_text(props, "ExtendedEdit", "false")
    return ET.ElementTree(root)


def build_functional_option_xml(spec: ConstantSpec, *, format_version: str) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("FunctionalOption"),
                         {"uuid": stable_uuid("FunctionalOption", spec.name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", spec.name)
    add_synonym(props, spec.synonym)
    add_text(props, "Comment")
    add_text(props, "Location", f"Constant.{spec.name}")
    return ET.ElementTree(root)


def build_defined_type_xml(spec: DefinedTypeSpec, *, format_version: str) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("DefinedType"),
                         {"uuid": stable_uuid("DefinedType", spec.name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", spec.name)
    add_synonym(props, spec.synonym)
    add_text(props, "Comment")
    add_type_description(props, spec.type_name)
    return ET.ElementTree(root)


def build_scheduled_job_xml(spec: ScheduledJobSpec, prefix: str,
                            *, format_version: str) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix_ns, uri in NS.items():
        ET.register_namespace(prefix_ns, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("ScheduledJob"),
                         {"uuid": stable_uuid("ScheduledJob", spec.name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", spec.name)
    add_synonym(props, spec.synonym)
    add_text(props, "Comment")
    handler_module = f"{prefix}РегламентныеЗадания"
    add_text(props, "MethodName", f"{handler_module}.{spec.name}")
    add_text(props, "Description")
    add_text(props, "Key")
    add_text(props, "Use", "false")
    add_text(props, "Predefined", "false")
    return ET.ElementTree(root)


def build_common_template_xml(spec: CommonTemplateSpec, *, format_version: str) -> ET.ElementTree:
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("CommonTemplate"),
                         {"uuid": stable_uuid("CommonTemplate", spec.name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", spec.name)
    add_synonym(props, spec.synonym)
    add_text(props, "Comment")
    add_text(props, "TemplateType", spec.template_kind)
    return ET.ElementTree(root)


def write_sj_module(prefix: str, extension_root: Path, *, format_version: str) -> None:
    """Auto-generate CommonModules/{prefix}РегламентныеЗадания.xml + empty Module.bsl."""
    module_name = f"{prefix}РегламентныеЗадания"
    ET.register_namespace("", MD_NS)
    for pref, uri in NS.items():
        ET.register_namespace(pref, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    node = ET.SubElement(root, md("CommonModule"),
                         {"uuid": stable_uuid("CommonModule", module_name)})
    props = ET.SubElement(node, md("Properties"))
    add_text(props, "Name", module_name)
    add_synonym(props, "Регламентные задания")
    add_text(props, "Comment")
    add_text(props, "Global", "false")
    add_text(props, "ClientManagedApplication", "false")
    add_text(props, "Server", "true")
    add_text(props, "ExternalConnection", "false")
    add_text(props, "ClientOrdinaryApplication", "false")
    add_text(props, "ServerCall", "false")
    add_text(props, "Privileged", "false")
    add_text(props, "ReturnValuesReuse", "DontUse")
    tree = ET.ElementTree(root)
    modules_dir = extension_root / "CommonModules"
    modules_dir.mkdir(parents=True, exist_ok=True)
    write_xml(tree, modules_dir / f"{module_name}.xml")
    bsl_path = modules_dir / module_name / "Ext" / "Module.bsl"
    bsl_path.parent.mkdir(parents=True, exist_ok=True)
    bsl_path.write_bytes(b"\xef\xbb\xbf")


def _write_users_catalog_xml(extension_root: Path, *, format_version: str) -> None:
    """Write borrowed Пользователи catalog XML."""
    ET.register_namespace("", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
    root = ET.Element(md("MetaDataObject"), {"version": format_version})
    cat = ET.SubElement(root, md("Catalog"), {"uuid": stable_uuid("Catalog", "Пользователи")})
    props = ET.SubElement(cat, md("Properties"))
    add_text(props, "ObjectBelonging", "Adopted")
    add_text(props, "Name", "Пользователи")
    add_text(props, "Comment")
    add_text(props, "ExtendedConfigurationObject", USERS_CATALOG_UUID)
    ET.SubElement(cat, md("ChildObjects"))
    tree = ET.ElementTree(root)
    d = extension_root / "Catalogs"
    d.mkdir(parents=True, exist_ok=True)
    write_xml(tree, d / "Пользователи.xml")


def build_http_service_xml(spec: HttpServiceSpec, *, format_version: str) -> ET.ElementTree:
    """Generate HttpServices/{Name}.xml for a 1C HTTP service."""
    ET.register_namespace("mdclass", MD_NS)
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)

    root = ET.Element(md("HTTPService"))

    add_text(root, "uuid", stable_uuid("httpservice", spec.name))
    add_text(root, "name", spec.name)
    add_synonym(root, spec.synonym)
    add_text(root, "comment")
    add_text(root, "rootURL", spec.root_url)
    add_text(root, "maxRequestBodySize", "0")
    add_text(root, "reuseSessions", "DontUse")

    seen: dict[str, list[HttpRouteSpec]] = {}
    for route in spec.routes:
        seen.setdefault(route.url_template, []).append(route)

    url_templates_outer = ET.SubElement(root, md("urlTemplates"))
    for tmpl_path, methods in seen.items():
        tmpl_el = ET.SubElement(url_templates_outer, md("urlTemplates"))
        add_text(tmpl_el, "uuid", stable_uuid("httpservice", spec.name, "tmpl", tmpl_path))
        add_text(tmpl_el, "template", tmpl_path)
        http_methods_outer = ET.SubElement(tmpl_el, md("httpMethods"))
        for route in methods:
            method_el = ET.SubElement(http_methods_outer, md("httpMethods"))
            add_text(method_el, "uuid", stable_uuid("httpservice", spec.name, "tmpl", tmpl_path, route.method))
            add_text(method_el, "method", route.method)
            add_text(method_el, "handler", route.handler)

    return ET.ElementTree(root)


def _build_http_service_module_bsl(spec: HttpServiceSpec) -> str:
    """Generate Module.bsl with stub handlers for each route handler."""
    bom = "\ufeff"
    lines = [bom]
    seen_handlers: set[str] = set()
    for route in spec.routes:
        if route.handler in seen_handlers:
            continue
        seen_handlers.add(route.handler)
        lines.append(f"Функция {route.handler}(Запрос) Экспорт")
        lines.append(f"\t// TODO: реализовать обработчик {route.method} {route.url_template}")
        lines.append("\tОтвет = Новый HTTPСервисОтвет(200);")
        lines.append('\tОтвет.УстановитьТелоИзСтроки("{}");')
        lines.append('\tОтвет.Заголовки.Вставить("Content-Type", "application/json; charset=utf-8");')
        lines.append("\tВозврат Ответ;")
        lines.append("КонецФункции")
        lines.append("")
    return "\n".join(lines)


def write_http_service_files(
    structure: ExtensionStructure,
    extension_root: Path,
    *,
    format_version: str,
) -> list[Path]:
    """Write HttpServices/{Name}.xml and Ext/Module.bsl for each HTTP service."""
    written: list[Path] = []
    if not structure.http_services:
        return written
    svc_dir = extension_root / "HttpServices"
    svc_dir.mkdir(parents=True, exist_ok=True)
    for spec in structure.http_services:
        xml_path = svc_dir / f"{spec.name}.xml"
        write_xml(build_http_service_xml(spec, format_version=format_version), xml_path)
        written.append(xml_path)
        module_path = svc_dir / spec.name / "Ext" / "Module.bsl"
        module_path.parent.mkdir(parents=True, exist_ok=True)
        module_path.write_text(_build_http_service_module_bsl(spec), encoding="utf-8")
        written.append(module_path)
    return written


def write_extra_metadata(structure: ExtensionStructure, extension_root: Path,
                         *, format_version: str) -> None:
    """Write Constants, FunctionalOptions, DefinedTypes, ScheduledJobs, CommonTemplates."""
    if _needs_users_catalog(structure):
        _write_users_catalog_xml(extension_root, format_version=format_version)

    for spec in structure.constants:
        d = extension_root / "Constants"
        d.mkdir(parents=True, exist_ok=True)
        write_xml(build_constant_xml(spec, format_version=format_version),
                  d / f"{spec.name}.xml")
        fo_d = extension_root / "FunctionalOptions"
        fo_d.mkdir(parents=True, exist_ok=True)
        write_xml(build_functional_option_xml(spec, format_version=format_version),
                  fo_d / f"{spec.name}.xml")

    for spec in structure.defined_types:
        d = extension_root / "DefinedTypes"
        d.mkdir(parents=True, exist_ok=True)
        write_xml(build_defined_type_xml(spec, format_version=format_version),
                  d / f"{spec.name}.xml")

    if structure.scheduled_jobs:
        write_sj_module(structure.prefix, extension_root, format_version=format_version)
    for spec in structure.scheduled_jobs:
        d = extension_root / "ScheduledJobs"
        d.mkdir(parents=True, exist_ok=True)
        write_xml(build_scheduled_job_xml(spec, structure.prefix,
                                          format_version=format_version),
                  d / f"{spec.name}.xml")

    for spec in structure.common_templates:
        d = extension_root / "CommonTemplates"
        d.mkdir(parents=True, exist_ok=True)
        write_xml(build_common_template_xml(spec, format_version=format_version),
                  d / f"{spec.name}.xml")


if __name__ == "__main__":
    main()
