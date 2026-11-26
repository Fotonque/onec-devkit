#!/usr/bin/env python3
"""
build_form_xml.py — компилятор DSL-описания управляемых форм 1С в Form.xml

Использование:
    python build_form_xml.py <dsl_file> <output_dir>

    <dsl_file>   — путь к .1cform файлу с описанием формы
    <output_dir> — путь куда записать Form.xml (напр. Catalogs/Автомобили/Forms/ФормаЭлемента/Ext)

DSL-формат описан в skills/form-compile/SKILL.md
"""

from __future__ import annotations

import argparse
import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from xml.dom import minidom
import xml.etree.ElementTree as ET

# ─── Константы ────────────────────────────────────────────────────────────────

FORM_NS   = "http://v8.1c.ru/8.3/xcf/logform"
V8_NS     = "http://v8.1c.ru/8.1/data/core"
XR_NS     = "http://v8.1c.ru/8.3/xcf/readable"
XS_NS     = "http://www.w3.org/2001/XMLSchema"
XSI_NS    = "http://www.w3.org/2001/XMLSchema-instance"
CFG_NS    = "http://v8.1c.ru/8.1/data/enterprise/current-config"
DCSCOR_NS = "http://v8.1c.ru/8.1/data-composition-system/core"
DCSSCH_NS = "http://v8.1c.ru/8.1/data-composition-system/schema"
DCSSET_NS = "http://v8.1c.ru/8.1/data-composition-system/settings"

ALL_NS = {
    "": FORM_NS,
    "app":    "http://v8.1c.ru/8.2/managed-application/core",
    "cfg":    CFG_NS,
    "dcscor": DCSCOR_NS,
    "dcssch": DCSSCH_NS,
    "dcsset": DCSSET_NS,
    "ent":    "http://v8.1c.ru/8.1/data/enterprise",
    "lf":     "http://v8.1c.ru/8.2/managed-application/logform",
    "style":  "http://v8.1c.ru/8.1/data/ui/style",
    "sys":    "http://v8.1c.ru/8.1/data/ui/fonts/system",
    "v8":     V8_NS,
    "v8ui":   "http://v8.1c.ru/8.1/data/ui",
    "web":    "http://v8.1c.ru/8.1/data/ui/colors/web",
    "win":    "http://v8.1c.ru/8.1/data/ui/colors/windows",
    "xr":     XR_NS,
    "xs":     XS_NS,
    "xsi":    XSI_NS,
}

# Приоритетные реквизиты — в левой колонке, в этом порядке
PRIORITY_ATTRS = ["Организация", "Подразделение", "Контрагент", "ДоговорКонтрагента", "Договор"]

# ─── Модели данных ─────────────────────────────────────────────────────────────

@dataclass
class AttrDef:
    name: str           # имя реквизита объекта
    data_path: str      # DataPath для InputField (напр. Объект.Контрагент)

@dataclass
class TabColDef:
    name: str           # имя колонки таб.части
    data_path: str      # DataPath

@dataclass
class TabDef:
    name: str           # имя таб.части
    synonym: str        # синоним (заголовок вкладки)
    columns: list[TabColDef] = field(default_factory=list)

@dataclass
class FormSpec:
    form_type: str          # catalog/document object/list/choice, data_processor_form, report_form
    object_name: str        # напр. "Автомобили" или "ЗаказНаряд"
    # для форм объекта:
    attrs: list[AttrDef] = field(default_factory=list)
    tabs: list[TabDef] = field(default_factory=list)
    # для форм списка/выбора:
    list_columns: list[AttrDef] = field(default_factory=list)
    # ручная фиксация колонок формы объекта:
    left_attrs: list[str] = field(default_factory=list)
    right_attrs: list[str] = field(default_factory=list)

# ─── ID-генератор ──────────────────────────────────────────────────────────────

class IdGen:
    def __init__(self):
        self._counter = 1

    def next(self) -> str:
        val = str(self._counter)
        self._counter += 1
        return val

    def reserve(self, count=1) -> list[str]:
        result = [str(self._counter + i) for i in range(count)]
        self._counter += count
        return result

# ─── XML-хелперы ───────────────────────────────────────────────────────────────

def mk_title(parent: ET.Element, text: str, lang: str = ""):
    """Создаёт <Title><v8:item><v8:lang/><v8:content>text</v8:content></v8:item></Title>"""
    title = ET.SubElement(parent, "Title")
    item = ET.SubElement(title, f"{{{V8_NS}}}item")
    lang_el = ET.SubElement(item, f"{{{V8_NS}}}lang")
    lang_el.text = lang
    content = ET.SubElement(item, f"{{{V8_NS}}}content")
    content.text = text

def mk_title_bilingual(parent: ET.Element, ru: str, en: str):
    """Двуязычный заголовок ru/en (для BSP-групп)."""
    title = ET.SubElement(parent, "Title")
    for lang, text in [("ru", ru), ("en", en)]:
        item = ET.SubElement(title, f"{{{V8_NS}}}item")
        lang_el = ET.SubElement(item, f"{{{V8_NS}}}lang")
        lang_el.text = lang
        content = ET.SubElement(item, f"{{{V8_NS}}}content")
        content.text = text

def mk_tooltip(parent: ET.Element, text: str, lang: str = ""):
    tooltip = ET.SubElement(parent, "ToolTip")
    item = ET.SubElement(tooltip, f"{{{V8_NS}}}item")
    lang_el = ET.SubElement(item, f"{{{V8_NS}}}lang")
    lang_el.text = lang
    content = ET.SubElement(item, f"{{{V8_NS}}}content")
    content.text = text

def mk_ext_tooltip(parent: ET.Element, name: str, id_: str) -> ET.Element:
    et = ET.SubElement(parent, "ExtendedTooltip", name=name, id=id_)
    return et

def nil_element(parent: ET.Element, tag: str):
    ET.SubElement(parent, tag, {f"{{{XSI_NS}}}nil": "true"})

# ─── Блоки командной панели (BSP) ─────────────────────────────────────────────

def build_cmdbar_catalog_object(cb: ET.Element, ids: IdGen):
    """Командная панель формы элемента справочника."""
    ET.SubElement(cb, "Autofill").text = "false"
    ci = ET.SubElement(cb, "ChildItems")

    # Записать и закрыть
    btn = ET.SubElement(ci, "Button", name="ФормаЗаписатьИЗакрыть", id=ids.next())
    ET.SubElement(btn, "Type").text = "CommandBarButton"
    ET.SubElement(btn, "DefaultButton").text = "true"
    ET.SubElement(btn, "CommandName").text = "Form.StandardCommand.WriteAndClose"
    mk_ext_tooltip(btn, "ФормаЗаписатьИЗакрытьРасширеннаяПодсказка", ids.next())

    # Записать (картинка)
    btn2 = ET.SubElement(ci, "Button", name="ФормаЗаписать", id=ids.next())
    ET.SubElement(btn2, "Type").text = "CommandBarButton"
    ET.SubElement(btn2, "Representation").text = "Picture"
    ET.SubElement(btn2, "CommandName").text = "Form.StandardCommand.Write"
    mk_ext_tooltip(btn2, "ФормаЗаписатьРасширеннаяПодсказка", ids.next())

    _add_bsp_cmdbar_catalog(ci, ids)


def build_cmdbar_document_object(cb: ET.Element, ids: IdGen):
    """Командная панель формы документа."""
    ET.SubElement(cb, "Autofill").text = "false"
    ci = ET.SubElement(cb, "ChildItems")

    # Провести и закрыть
    btn = ET.SubElement(ci, "Button", name="ФормаПровестиИЗакрыть", id=ids.next())
    ET.SubElement(btn, "Type").text = "CommandBarButton"
    ET.SubElement(btn, "DefaultButton").text = "true"
    ET.SubElement(btn, "CommandName").text = "Form.StandardCommand.PostAndClose"
    mk_ext_tooltip(btn, "ФормаПровестиИЗакрытьРасширеннаяПодсказка", ids.next())

    # Записать (картинка)
    btn2 = ET.SubElement(ci, "Button", name="ФормаЗаписать", id=ids.next())
    ET.SubElement(btn2, "Type").text = "CommandBarButton"
    ET.SubElement(btn2, "Representation").text = "Picture"
    ET.SubElement(btn2, "CommandName").text = "Form.StandardCommand.Write"
    mk_ext_tooltip(btn2, "ФормаЗаписатьРасширеннаяПодсказка", ids.next())

    # Провести (картинка)
    btn3 = ET.SubElement(ci, "Button", name="ФормаПровести", id=ids.next())
    ET.SubElement(btn3, "Type").text = "CommandBarButton"
    ET.SubElement(btn3, "Representation").text = "Picture"
    ET.SubElement(btn3, "CommandName").text = "Form.StandardCommand.Post"
    mk_ext_tooltip(btn3, "ФормаПровестиРасширеннаяПодсказка", ids.next())

    _add_bsp_cmdbar_document(ci, ids)


def _add_bsp_cmdbar_catalog(ci: ET.Element, ids: IdGen):
    """Стандартные BSP-группы для справочника."""
    # Создать на основании
    popup = ET.SubElement(ci, "Popup", name="ПодменюСоздатьНаОсновании", id=ids.next())
    mk_title_bilingual(popup, "Создать на основании", "Generate")
    ET.SubElement(popup, "Representation").text = "Picture"
    mk_ext_tooltip(popup, "ПодменюСоздатьНаОснованииРасширеннаяПодсказка", ids.next())
    pci = ET.SubElement(popup, "ChildItems")
    for name_ru, name_en in [
        ("Создать на основании (Важное)", "Generate (Important)"),
        ("Создать на основании (Обычное)", "Generate (Standard)"),
        ("Создать на основании (См. также)", "Generate (See also)"),
    ]:
        suffix = name_ru.split("(")[1].rstrip(")")
        bg_name = "ПодменюСоздатьНаОсновании" + {"Важное": "Важное", "Обычное": "Обычное", "См. также": "СмТакже"}.get(suffix.strip(), suffix.strip().replace(" ", ""))
        bg = ET.SubElement(pci, "ButtonGroup", name=bg_name, id=ids.next())
        mk_title_bilingual(bg, name_ru, name_en)
        mk_ext_tooltip(bg, bg_name + "РасширеннаяПодсказка", ids.next())

    # Печать
    popup2 = ET.SubElement(ci, "Popup", name="ПодменюПечать", id=ids.next())
    mk_title_bilingual(popup2, "Печать", "Print")
    tt2 = ET.SubElement(popup2, "ToolTip")
    _v8item(tt2, "ru", "Команды печати")
    _v8item(tt2, "en", "Print commands")
    pic2 = ET.SubElement(popup2, "Picture")
    ET.SubElement(pic2, f"{{{XR_NS}}}Ref").text = "StdPicture.Print"
    ET.SubElement(pic2, f"{{{XR_NS}}}LoadTransparent").text = "true"
    mk_ext_tooltip(popup2, "ПодменюПечатьРасширеннаяПодсказка", ids.next())

    # Глобальные команды формы
    bg_global = ET.SubElement(ci, "ButtonGroup", name="ФормаГлобальныеКоманды", id=ids.next())
    mk_title_bilingual(bg_global, "Форма глобальные команды", "Global commands form")
    ET.SubElement(bg_global, "CommandSource").text = "Form"
    mk_ext_tooltip(bg_global, "ФормаГлобальныеКомандыРасширеннаяПодсказка", ids.next())

    # Отчёты
    _add_reports_popup(ci, ids, "ПодменюОтчеты", "Отчеты", "Reports", "PictureAndText")


def _add_bsp_cmdbar_document(ci: ET.Element, ids: IdGen):
    """Стандартные BSP-группы для документа."""
    # Создать на основании
    popup = ET.SubElement(ci, "Popup", name="ПодменюСоздатьНаОсновании", id=ids.next())
    mk_title_bilingual(popup, "Создать на основании", "Generate")
    ET.SubElement(popup, "Representation").text = "Picture"
    mk_ext_tooltip(popup, "ПодменюСоздатьНаОснованииРасширеннаяПодсказка", ids.next())
    pci = ET.SubElement(popup, "ChildItems")
    for name_ru, name_en, bg_name in [
        ("Создать на основании (Важное)", "Generate (Important)", "ПодменюСоздатьНаОснованииВажное"),
        ("Создать на основании (Обычное)", "Generate (Standard)", "ПодменюСоздатьНаОснованииОбычное"),
        ("Создать на основании (См. также)", "Generate (See also)", "ПодменюСоздатьНаОснованииСмТакже"),
    ]:
        bg = ET.SubElement(pci, "ButtonGroup", name=bg_name, id=ids.next())
        mk_title_bilingual(bg, name_ru, name_en)
        mk_ext_tooltip(bg, bg_name + "РасширеннаяПодсказка", ids.next())

    # ЭДО
    popup_edo = ET.SubElement(ci, "Popup", name="ПодменюЭДО", id=ids.next())
    mk_title_bilingual(popup_edo, "ЭДО", "EDI")
    tt_edo = ET.SubElement(popup_edo, "ToolTip")
    _v8item(tt_edo, "ru", "Команды электронного документооборота")
    _v8item(tt_edo, "en", "Data interchange commands")
    mk_ext_tooltip(popup_edo, "ПодменюЭДОРасширеннаяПодсказка", ids.next())

    # Печать
    popup_print = ET.SubElement(ci, "Popup", name="ПодменюПечать", id=ids.next())
    mk_title_bilingual(popup_print, "Печать", "Print")
    tt_print = ET.SubElement(popup_print, "ToolTip")
    _v8item(tt_print, "ru", "Команды печати")
    _v8item(tt_print, "en", "Print commands")
    pic = ET.SubElement(popup_print, "Picture")
    ET.SubElement(pic, f"{{{XR_NS}}}Ref").text = "StdPicture.Print"
    ET.SubElement(pic, f"{{{XR_NS}}}LoadTransparent").text = "true"
    mk_ext_tooltip(popup_print, "ПодменюПечатьРасширеннаяПодсказка", ids.next())

    # Команды формы
    bg_form = ET.SubElement(ci, "ButtonGroup", name="ФормаГруппаКомандыФормы", id=ids.next())
    mk_title_bilingual(bg_form, "Команды формы", "Form commands")
    ET.SubElement(bg_form, "CommandSource").text = "Form"
    mk_ext_tooltip(bg_form, "ФормаГруппаКомандыФормыРасширеннаяПодсказка", ids.next())

    # Отчёты
    _add_reports_popup(ci, ids, "ПодменюОтчеты", "Отчеты", "Reports", "PictureAndText")


def _add_bsp_cmdbar_list(ci: ET.Element, ids: IdGen, is_document: bool = False):
    """BSP-группы для командной панели таблицы-списка."""
    # Создать на основании
    popup = ET.SubElement(ci, "Popup", name="ПодменюСоздатьНаОсновании", id=ids.next())
    mk_title_bilingual(popup, "Создать на основании", "Generate")
    ET.SubElement(popup, "Representation").text = "Picture"
    mk_ext_tooltip(popup, "ПодменюСоздатьНаОснованииРасширеннаяПодсказка", ids.next())
    pci = ET.SubElement(popup, "ChildItems")
    for name_ru, name_en, bg_name in [
        ("Создать на основании (Важное)", "Generate (Important)", "ПодменюСоздатьНаОснованииВажное"),
        ("Создать на основании (Обычное)", "Generate (Standard)", "ПодменюСоздатьНаОснованииОбычное"),
        ("Создать на основании (См. также)", "Generate (See also)", "ПодменюСоздатьНаОснованииСмТакже"),
    ]:
        bg = ET.SubElement(pci, "ButtonGroup", name=bg_name, id=ids.next())
        mk_title_bilingual(bg, name_ru, name_en)
        mk_ext_tooltip(bg, bg_name + "РасширеннаяПодсказка", ids.next())

    if is_document:
        popup_edo = ET.SubElement(ci, "Popup", name="ПодменюЭДО", id=ids.next())
        mk_title_bilingual(popup_edo, "ЭДО", "EDI")
        tt_edo = ET.SubElement(popup_edo, "ToolTip")
        _v8item(tt_edo, "ru", "Команды электронного документооборота")
        _v8item(tt_edo, "en", "Data interchange commands")
        mk_ext_tooltip(popup_edo, "ПодменюЭДОРасширеннаяПодсказка", ids.next())

    # Печать
    popup_print = ET.SubElement(ci, "Popup", name="ПодменюПечать", id=ids.next())
    mk_title_bilingual(popup_print, "Печать", "Print")
    tt_print = ET.SubElement(popup_print, "ToolTip")
    _v8item(tt_print, "ru", "Команды печати")
    _v8item(tt_print, "en", "Print commands")
    pic = ET.SubElement(popup_print, "Picture")
    ET.SubElement(pic, f"{{{XR_NS}}}Ref").text = "StdPicture.Print"
    ET.SubElement(pic, f"{{{XR_NS}}}LoadTransparent").text = "true"
    mk_ext_tooltip(popup_print, "ПодменюПечатьРасширеннаяПодсказка", ids.next())

    # Отчёты
    _add_reports_popup(ci, ids, "ПодменюОтчеты", "Отчеты", "Reports", "Picture")


def _add_reports_popup(parent: ET.Element, ids: IdGen,
                       name: str, ru: str, en: str, representation: str):
    popup = ET.SubElement(parent, "Popup", name=name, id=ids.next())
    mk_title_bilingual(popup, ru, en)
    ET.SubElement(popup, "Representation").text = representation
    mk_ext_tooltip(popup, name + "РасширеннаяПодсказка", ids.next())
    ci = ET.SubElement(popup, "ChildItems")
    for suffix_ru, suffix_en, bg_suffix in [
        ("Важное", "Important reports submenu", "Важное"),
        ("Обычное", "Standard reports submenu", "Обычное"),
        ("СмТакже", "See also reports submenu", "СмТакже"),
    ]:
        bg_name = name + suffix_ru if suffix_ru != "СмТакже" else name + "СмТакже"
        bg = ET.SubElement(ci, "ButtonGroup", name=bg_name, id=ids.next())
        mk_title_bilingual(bg, f"Подменю отчеты {suffix_ru.lower()}", suffix_en)
        mk_ext_tooltip(bg, bg_name + "РасширеннаяПодсказка", ids.next())


def _v8item(parent: ET.Element, lang: str, text: str):
    item = ET.SubElement(parent, f"{{{V8_NS}}}item")
    lang_el = ET.SubElement(item, f"{{{V8_NS}}}lang")
    lang_el.text = lang
    content = ET.SubElement(item, f"{{{V8_NS}}}content")
    content.text = text

# ─── Элементы формы ───────────────────────────────────────────────────────────

def add_input_field(parent: ET.Element, ids: IdGen,
                    name: str, data_path: str,
                    extra_attrs: dict | None = None) -> ET.Element:
    """Добавляет InputField в parent."""
    field_el = ET.SubElement(parent, "InputField", name=name, id=ids.next())
    ET.SubElement(field_el, "DataPath").text = data_path
    if extra_attrs:
        for k, v in extra_attrs.items():
            ET.SubElement(field_el, k).text = v
    ET.SubElement(field_el, "ExtendedEditMultipleValues").text = "true"
    cm = ET.SubElement(field_el, "ContextMenu", name=name + "КонтекстноеМеню", id=ids.next())
    mk_ext_tooltip(field_el, name + "РасширеннаяПодсказка", ids.next())
    return field_el

def add_label_field(parent: ET.Element, ids: IdGen,
                    name: str, data_path: str,
                    user_visible: bool = True,
                    edit_mode: str | None = None) -> ET.Element:
    field_el = ET.SubElement(parent, "LabelField", name=name, id=ids.next())
    ET.SubElement(field_el, "DataPath").text = data_path
    if edit_mode:
        ET.SubElement(field_el, "EditMode").text = edit_mode
    if not user_visible:
        uv = ET.SubElement(field_el, "UserVisible")
        ET.SubElement(uv, f"{{{XR_NS}}}Common").text = "false"
    cm = ET.SubElement(field_el, "ContextMenu", name=name + "КонтекстноеМеню", id=ids.next())
    mk_ext_tooltip(field_el, name + "РасширеннаяПодсказка", ids.next())
    return field_el


def add_table(parent: ET.Element, ids: IdGen,
              tab_name: str, data_path: str,
              columns: list[TabColDef],
              is_tab_section: bool = True) -> ET.Element:
    """Добавляет таблицу таб.части с колонками."""
    tbl = ET.SubElement(parent, "Table", name=tab_name, id=ids.next())
    ET.SubElement(tbl, "AutoInsertNewRow").text = "true"
    ET.SubElement(tbl, "EnableStartDrag").text = "true"
    ET.SubElement(tbl, "EnableDrag").text = "true"
    ET.SubElement(tbl, "DataPath").text = data_path
    nil_element(tbl, "RowFilter")
    ET.SubElement(tbl, "ContextMenu", name=tab_name + "КонтекстноеМеню", id=ids.next())
    ET.SubElement(tbl, "AutoCommandBar", name=tab_name + "КоманднаяПанель", id=ids.next())
    mk_ext_tooltip(tbl, tab_name + "РасширеннаяПодсказка", ids.next())

    # Search/View additions
    for kind, suffix, type_str in [
        ("SearchStringAddition", "СтрокаПоиска", "SearchStringRepresentation"),
        ("ViewStatusAddition",   "СостояниеПросмотра", "ViewStatusRepresentation"),
        ("SearchControlAddition", "УправлениеПоиском", "SearchControl"),
    ]:
        add_el = ET.SubElement(tbl, kind, name=tab_name + suffix, id=ids.next())
        src = ET.SubElement(add_el, "AdditionSource")
        ET.SubElement(src, "Item").text = tab_name
        ET.SubElement(src, "Type").text = type_str
        ET.SubElement(add_el, "ContextMenu", name=tab_name + suffix + "КонтекстноеМеню", id=ids.next())
        mk_ext_tooltip(add_el, tab_name + suffix + "РасширеннаяПодсказка", ids.next())

    # Колонки
    ci = ET.SubElement(tbl, "ChildItems")
    # Номер строки
    ln_name = tab_name + "НомерСтроки"
    ln = ET.SubElement(ci, "LabelField", name=ln_name, id=ids.next())
    ET.SubElement(ln, "DataPath").text = data_path + ".LineNumber"
    ET.SubElement(ln, "EditMode").text = "EnterOnInput"
    ET.SubElement(ln, "ContextMenu", name=ln_name + "КонтекстноеМеню", id=ids.next())
    mk_ext_tooltip(ln, ln_name + "РасширеннаяПодсказка", ids.next())

    for col in columns:
        col_el_name = tab_name + col.name
        col_el = ET.SubElement(ci, "InputField", name=col_el_name, id=ids.next())
        ET.SubElement(col_el, "DataPath").text = col.data_path
        ET.SubElement(col_el, "EditMode").text = "EnterOnInput"
        ET.SubElement(col_el, "ExtendedEditMultipleValues").text = "true"
        ET.SubElement(col_el, "ContextMenu", name=col_el_name + "КонтекстноеМеню", id=ids.next())
        mk_ext_tooltip(col_el, col_el_name + "РасширеннаяПодсказка", ids.next())

    return tbl


# ─── Распределение реквизитов по колонкам ─────────────────────────────────────

def split_attrs_two_columns(
    attrs: list[AttrDef],
    *,
    left_reserved: int = 0,
) -> tuple[list[AttrDef], list[AttrDef]]:
    """
    Делит реквизиты на две колонки.
    Приоритетные (Организация, Подразделение и т.д.) идут в левую колонку первыми,
    но только если есть другие реквизиты помимо них.
    Остальные распределяются равномерно.
    """
    priority_names = {a.lower() for a in PRIORITY_ATTRS}
    prio = [a for a in attrs if a.name in PRIORITY_ATTRS]
    # Сортируем по порядку из PRIORITY_ATTRS
    prio.sort(key=lambda a: PRIORITY_ATTRS.index(a.name) if a.name in PRIORITY_ATTRS else 999)
    others = [a for a in attrs if a.name not in PRIORITY_ATTRS]

    if not others:
        # Только приоритетные — распределяем по общему правилу
        target_left_total = (len(attrs) + left_reserved + 1) // 2
        mid = max(0, target_left_total - left_reserved)
        return attrs[:mid], attrs[mid:]

    # Приоритетные в левой, остальные пополам
    # Сначала определяем сколько "слотов" в правой колонке
    # Пробуем сделать примерно равные колонки
    total = len(attrs) + left_reserved
    target_right = total // 2
    target_left_total = total - target_right
    target_left_extra = target_left_total - left_reserved - len(prio)
    if target_left_extra < 0:
        target_left_extra = 0

    left_extras = others[:target_left_extra]
    right = others[target_left_extra:]
    left = prio + left_extras
    return left, right


def apply_column_overrides(
    attrs: list[AttrDef],
    left_names: list[str],
    right_names: list[str],
    *,
    left_reserved: int = 0,
) -> tuple[list[AttrDef], list[AttrDef]]:
    if not left_names and not right_names:
        return split_attrs_two_columns(attrs, left_reserved=left_reserved)

    by_name = {attr.name: attr for attr in attrs}
    used: set[str] = set()

    def pick(names: list[str]) -> list[AttrDef]:
        result: list[AttrDef] = []
        for name in names:
            attr = by_name.get(name)
            if attr is not None and name not in used:
                result.append(attr)
                used.add(name)
        return result

    left = pick(left_names)
    right = pick(right_names)
    remaining = [attr for attr in attrs if attr.name not in used]
    auto_left, auto_right = split_attrs_two_columns(remaining, left_reserved=left_reserved + len(left))
    return left + auto_left, right + auto_right


# ─── Построение формы объекта ─────────────────────────────────────────────────

def build_object_main_page(page: ET.Element, ids: IdGen,
                           spec: FormSpec,
                           is_document: bool,
                           is_catalog: bool,
                           prefix: str = "Объект"):
    """
    Строит страницу 'Основное' формы объекта (справочника или документа).
    Для документа добавляет Комментарий и Автор после ГруппаШапка.
    """
    # ГруппаШапка
    grp_hat = ET.SubElement(page, "UsualGroup", name="ГруппаШапка", id=ids.next())
    mk_title(grp_hat, "Группа шапка")
    mk_tooltip(grp_hat, "Группа шапка")
    ET.SubElement(grp_hat, "Group").text = "AlwaysHorizontal"
    ET.SubElement(grp_hat, "ShowTitle").text = "false"
    ET.SubElement(grp_hat, "ThroughAlign").text = "Use"
    mk_ext_tooltip(grp_hat, "ГруппаШапкаРасширеннаяПодсказка", ids.next())
    hat_ci = ET.SubElement(grp_hat, "ChildItems")

    # Левая колонка
    grp_left = ET.SubElement(hat_ci, "UsualGroup", name="ГруппаШапкаЛево", id=ids.next())
    mk_title(grp_left, "Группа шапка лево")
    mk_tooltip(grp_left, "Группа шапка лево")
    ET.SubElement(grp_left, "Group").text = "Vertical"
    ET.SubElement(grp_left, "ShowTitle").text = "false"
    ET.SubElement(grp_left, "ThroughAlign").text = "Use"
    mk_ext_tooltip(grp_left, "ГруппаШапкаЛевоРасширеннаяПодсказка", ids.next())
    left_ci = ET.SubElement(grp_left, "ChildItems")

    if is_catalog or is_document:
        # ГруппаСтандартныеРеквизиты (Наименование+Код или Номер+Дата)
        std_grp_name = "ГруппаНомерДата" if is_document else "ГруппаСтандартныеРеквизиты"
        grp_std = ET.SubElement(left_ci, "UsualGroup", name=std_grp_name, id=ids.next())
        mk_title(grp_std, std_grp_name.replace("Группа", "Группа ").lower())
        mk_tooltip(grp_std, std_grp_name.replace("Группа", "Группа ").lower())
        ET.SubElement(grp_std, "Group").text = "AlwaysHorizontal"
        ET.SubElement(grp_std, "ShowTitle").text = "false"
        ET.SubElement(grp_std, "ThroughAlign").text = "Use"
        mk_ext_tooltip(grp_std, std_grp_name + "РасширеннаяПодсказка", ids.next())
        std_ci = ET.SubElement(grp_std, "ChildItems")

        if is_document:
            add_input_field(std_ci, ids, "Номер", f"{prefix}.Number")
            date_field = ET.SubElement(std_ci, "InputField", name="Дата", id=ids.next())
            ET.SubElement(date_field, "DataPath").text = f"{prefix}.Date"
            # Заголовок "от" для поля Дата
            mk_title(date_field, "от")
            ET.SubElement(date_field, "ExtendedEditMultipleValues").text = "true"
            ET.SubElement(date_field, "ContextMenu", name="ДатаКонтекстноеМеню", id=ids.next())
            mk_ext_tooltip(date_field, "ДатаРасширеннаяПодсказка", ids.next())
        else:
            add_input_field(std_ci, ids, "Наименование", f"{prefix}.Description")
            add_input_field(std_ci, ids, "Код", f"{prefix}.Code")

    # Распределяем реквизиты по двум колонкам. Стандартная группа в левой колонке
    # считается отдельным занятым элементом.
    std_group_reserved = 1 if (is_catalog or is_document) else 0
    left_attrs, right_attrs = apply_column_overrides(
        spec.attrs,
        spec.left_attrs,
        spec.right_attrs,
        left_reserved=std_group_reserved,
    )

    # Правая колонка
    grp_right = ET.SubElement(hat_ci, "UsualGroup", name="ГруппаШапкаПраво", id=ids.next())
    mk_title(grp_right, "Группа шапка право")
    mk_tooltip(grp_right, "Группа шапка право")
    ET.SubElement(grp_right, "Group").text = "Vertical"
    ET.SubElement(grp_right, "ShowTitle").text = "false"
    ET.SubElement(grp_right, "ThroughAlign").text = "Use"
    mk_ext_tooltip(grp_right, "ГруппаШапкаПравоРасширеннаяПодсказка", ids.next())
    right_ci = ET.SubElement(grp_right, "ChildItems")

    # Добавляем реквизиты в левую и правую
    for attr in left_attrs:
        add_input_field(left_ci, ids, attr.name, attr.data_path)
    for attr in right_attrs:
        add_input_field(right_ci, ids, attr.name, attr.data_path)

    # Для документа — Комментарий и Автор после ГруппаШапка
    if is_document:
        # Комментарий — многострочный, растягивается
        kom = ET.SubElement(page, "InputField", name="Комментарий", id=ids.next())
        ET.SubElement(kom, "DataPath").text = f"{prefix}.Комментарий"
        ET.SubElement(kom, "AutoMaxWidth").text = "false"
        ET.SubElement(kom, "HorizontalStretch").text = "true"
        ET.SubElement(kom, "MultiLine").text = "true"
        ET.SubElement(kom, "ExtendedEditMultipleValues").text = "true"
        ET.SubElement(kom, "ContextMenu", name="КомментарийКонтекстноеМеню", id=ids.next())
        mk_ext_tooltip(kom, "КомментарийРасширеннаяПодсказка", ids.next())

        # Автор
        add_input_field(page, ids, "Автор", f"{prefix}.Автор", {"ReadOnly": "true"})


def build_tab_page(tabs_ci: ET.Element, ids: IdGen, tab: TabDef, prefix: str = "Объект"):
    """Строит страницу вкладки с таблицей."""
    page_name = "ГруппаСтраница" + tab.name
    page = ET.SubElement(tabs_ci, "Page", name=page_name, id=ids.next())
    mk_title(page, tab.synonym or tab.name)
    mk_tooltip(page, tab.synonym or tab.name)
    mk_ext_tooltip(page, page_name + "РасширеннаяПодсказка", ids.next())
    page_ci = ET.SubElement(page, "ChildItems")

    data_path = f"{prefix}.{tab.name}"
    add_table(page_ci, ids, tab.name, data_path, tab.columns)
    return page


# ─── Построение формы объекта (полная) ────────────────────────────────────────

def _register_all_ns():
    for prefix, uri in ALL_NS.items():
        ET.register_namespace(prefix, uri)


def _make_root() -> ET.Element:
    """Создаёт корневой элемент Form с правильными NS через ET-механизм."""
    _register_all_ns()
    root = ET.Element(f"{{{FORM_NS}}}Form")
    root.set("version", "2.20")
    return root


def build_object_form_xml(spec: FormSpec) -> ET.Element:
    """Строит полный Form.xml для формы объекта (справочник или документ)."""
    ids = IdGen()

    form_kind_to_obj_kind = {
        "catalog_object": "Catalog",
        "document_object": "Document",
        "data_processor_form": "DataProcessor",
        "report_form": "Report",
    }
    is_catalog = spec.form_type == "catalog_object"
    is_document = spec.form_type == "document_object"
    obj_kind = form_kind_to_obj_kind.get(spec.form_type, "Catalog")

    root = _make_root()

    ET.SubElement(root, "WindowOpeningMode").text = "LockOwnerWindow"

    if is_document:
        ET.SubElement(root, "AutoTime").text = "CurrentOrLast"
        ET.SubElement(root, "UsePostingMode").text = "Auto"
        ET.SubElement(root, "RepostOnWrite").text = "true"

    # UseForFoldersAndItems только для справочника
    if is_catalog:
        ET.SubElement(root, "UseForFoldersAndItems").text = "Items"

    # Командная панель (id=-1)
    cb = ET.SubElement(root, "AutoCommandBar", name="ФормаКоманднаяПанель", id="-1")
    if is_catalog:
        build_cmdbar_catalog_object(cb, ids)
    elif is_document:
        build_cmdbar_document_object(cb, ids)
    else:
        ET.SubElement(cb, "Autofill").text = "false"

    # ChildItems — ГруппаСтраницы
    root_ci = ET.SubElement(root, "ChildItems")
    pages = ET.SubElement(root_ci, "Pages", name="ГруппаСтраницы", id=ids.next())
    mk_title(pages, "Группа страницы")
    mk_tooltip(pages, "Группа страницы")
    mk_ext_tooltip(pages, "ГруппаСтраницыРасширеннаяПодсказка", ids.next())
    tabs_ci = ET.SubElement(pages, "ChildItems")

    # Страница Основное
    main_page = ET.SubElement(tabs_ci, "Page", name="ГруппаСтраницаОсновное", id=ids.next())
    mk_title(main_page, "Основное")
    mk_tooltip(main_page, "Основное")
    mk_ext_tooltip(main_page, "ГруппаСтраницаОсновноеРасширеннаяПодсказка", ids.next())
    main_ci = ET.SubElement(main_page, "ChildItems")

    build_object_main_page(main_ci, ids, spec, is_document, is_catalog)

    # Страницы таб.частей
    for tab in spec.tabs:
        build_tab_page(tabs_ci, ids, tab)

    # Атрибуты
    attrs_el = ET.SubElement(root, "Attributes")
    obj_attr = ET.SubElement(attrs_el, "Attribute", name="Объект", id="1")
    type_el = ET.SubElement(obj_attr, "Type")
    ET.SubElement(type_el, f"{{{V8_NS}}}Type").text = f"cfg:{obj_kind}Object.{spec.object_name}"
    ET.SubElement(obj_attr, "MainAttribute").text = "true"
    ET.SubElement(obj_attr, "SavedData").text = "true"

    return root


# ─── Построение формы списка ───────────────────────────────────────────────────

def build_list_form_xml(spec: FormSpec, is_choice: bool = False) -> ET.Element:
    """Строит Form.xml для формы списка или выбора."""
    ids = IdGen()

    is_catalog = spec.form_type in ("catalog_list", "catalog_choice")
    is_doc_list = spec.form_type == "document_list"
    obj_kind = "Catalog" if is_catalog else "Document"

    root = _make_root()

    ET.SubElement(root, "WindowOpeningMode").text = "LockOwnerWindow"

    # Командная панель формы (пустая, автозаполнение off)
    form_cb = ET.SubElement(root, "AutoCommandBar", name="ФормаКоманднаяПанель", id="-1")
    ET.SubElement(form_cb, "Autofill").text = "false"
    # Форма списка и форма выбора строятся одинаково: таблица Список + DynamicList.
    root_ci = ET.SubElement(root, "ChildItems")

    # Таблица Список
    tbl = ET.SubElement(root_ci, "Table", name="Список", id=ids.next())
    ET.SubElement(tbl, "UseAlternationRowColor").text = "true"
    ET.SubElement(tbl, "EnableStartDrag").text = "true"
    ET.SubElement(tbl, "DataPath").text = "Список"
    ET.SubElement(tbl, "RowPictureDataPath").text = "Список.DefaultPicture"
    ET.SubElement(tbl, "AutoRefresh").text = "false"
    ET.SubElement(tbl, "AutoRefreshPeriod").text = "60"

    period = ET.SubElement(tbl, "Period")
    ET.SubElement(period, f"{{{V8_NS}}}variant", {f"{{{XSI_NS}}}type": "v8:StandardPeriodVariant"}).text = "Custom"
    ET.SubElement(period, f"{{{V8_NS}}}startDate").text = "0001-01-01T00:00:00"
    ET.SubElement(period, f"{{{V8_NS}}}endDate").text = "0001-01-01T00:00:00"

    is_catalog_list = spec.form_type in ("catalog_list", "catalog_choice")
    if is_catalog_list:
        ET.SubElement(tbl, "ChoiceFoldersAndItems").text = "Items"
    ET.SubElement(tbl, "RestoreCurrentRow").text = "false"
    nil_element(tbl, "TopLevelParent")
    if is_catalog_list:
        ET.SubElement(tbl, "ShowRoot").text = "true"
        ET.SubElement(tbl, "AllowRootChoice").text = "false"
    ET.SubElement(tbl, "UpdateOnDataChange").text = "Auto"
    ET.SubElement(tbl, "AllowGettingCurrentRowURL").text = "true"

    ET.SubElement(tbl, "ContextMenu", name="СписокКонтекстноеМеню", id=ids.next())

    # Командная панель таблицы с BSP-группами
    tbl_cb = ET.SubElement(tbl, "AutoCommandBar", name="СписокКоманднаяПанель", id=ids.next())
    tbl_cb_ci = ET.SubElement(tbl_cb, "ChildItems")
    _add_bsp_cmdbar_list(tbl_cb_ci, ids, is_document=is_doc_list)

    mk_ext_tooltip(tbl, "СписокРасширеннаяПодсказка", ids.next())

    # Search/View additions
    for kind, suffix, type_str in [
        ("SearchStringAddition", "СтрокаПоиска", "SearchStringRepresentation"),
        ("ViewStatusAddition",   "СостояниеПросмотра", "ViewStatusRepresentation"),
        ("SearchControlAddition", "УправлениеПоиском", "SearchControl"),
    ]:
        add_el = ET.SubElement(tbl, kind, name="Список" + suffix, id=ids.next())
        src = ET.SubElement(add_el, "AdditionSource")
        ET.SubElement(src, "Item").text = "Список"
        ET.SubElement(src, "Type").text = type_str
        ET.SubElement(add_el, "ContextMenu", name="Список" + suffix + "КонтекстноеМеню", id=ids.next())
        mk_ext_tooltip(add_el, "Список" + suffix + "РасширеннаяПодсказка", ids.next())

    # Колонки списка
    tbl_ci = ET.SubElement(tbl, "ChildItems")
    for col in spec.list_columns:
        add_label_field(tbl_ci, ids, col.name, col.data_path)

    # Ссылка (скрытая)
    add_label_field(tbl_ci, ids, "Ссылка", "Список.Ref", user_visible=False)

    # Атрибут Список (DynamicList)
    attrs_el = ET.SubElement(root, "Attributes")
    attr = ET.SubElement(attrs_el, "Attribute", name="Список", id="1")
    mk_title(attr, "Список")
    type_el = ET.SubElement(attr, "Type")
    ET.SubElement(type_el, f"{{{V8_NS}}}Type").text = "cfg:DynamicList"
    ET.SubElement(attr, "MainAttribute").text = "true"

    settings = ET.SubElement(attr, "Settings", {f"{{{XSI_NS}}}type": "DynamicList"})
    ET.SubElement(settings, "ManualQuery").text = "false"
    ET.SubElement(settings, "DynamicDataRead").text = "true"
    ET.SubElement(settings, "MainTable").text = f"{obj_kind}.{spec.object_name}"

    list_settings = ET.SubElement(settings, "ListSettings")
    uid = lambda: str(uuid.uuid4())
    for tag, view_mode in [
        ("filter", "Normal"), ("order", "Normal"),
        ("conditionalAppearance", "Normal"),
    ]:
        el = ET.SubElement(list_settings, f"{{{ALL_NS['dcsset']}}}{tag}")
        ET.SubElement(el, f"{{{ALL_NS['dcsset']}}}viewMode").text = view_mode
        ET.SubElement(el, f"{{{ALL_NS['dcsset']}}}userSettingID").text = uid()
    # itemsViewMode/itemsUserSettingID — только для справочников (иерархия папок/элементов)
    if spec.form_type in ("catalog_list", "catalog_choice"):
        items_mode = ET.SubElement(list_settings, f"{{{ALL_NS['dcsset']}}}itemsViewMode")
        items_mode.text = "Normal"
        ET.SubElement(list_settings, f"{{{ALL_NS['dcsset']}}}itemsUserSettingID").text = uid()

    return root


# ─── DSL-парсер ───────────────────────────────────────────────────────────────

def parse_dsl(text: str) -> FormSpec:
    """
    Парсит .1cform DSL и возвращает FormSpec.

    Формат DSL описан в SKILL.md.
    Минимальный пример:

        form_type: catalog_object
        object: Автомобили
        attrs:
          ГосНомер: Объект.ГосНомер
          Марка: Объект.Марка
        tabs:
          ТестоваяТабЧасть | Тестовая таб часть:
            ТестовыйРеквизит1: Объект.ТестоваяТабЧасть.ТестовыйРеквизит1
            ТестовыйРеквизит2: Объект.ТестоваяТабЧасть.ТестовыйРеквизит2
    """
    lines = text.splitlines()
    spec = FormSpec(form_type="", object_name="")

    mode = None  # "attrs" | "tab_cols" | "list_cols" | "columns"
    current_tab: TabDef | None = None

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        # Директивы верхнего уровня
        if line.startswith("form_type:"):
            spec.form_type = line.split(":", 1)[1].strip()
            continue
        if line.startswith("object:"):
            spec.object_name = line.split(":", 1)[1].strip()
            continue

        # Секции
        if line == "attrs:":
            mode = "attrs"
            continue
        if line == "tabs:":
            mode = "tabs"
            current_tab = None
            continue
        if line == "list_cols:":
            mode = "list_cols"
            continue
        if line == "columns:":
            mode = "columns"
            continue

        # Строка таба: "ИмяТаба | Синоним:". Допускаем отступы для читаемости DSL.
        if mode in ("tabs", "tab_cols") and "|" in line and line.endswith(":"):
            parts = line.rstrip(":").split("|")
            tab_name = parts[0].strip()
            tab_syn  = parts[1].strip() if len(parts) > 1 else tab_name
            current_tab = TabDef(name=tab_name, synonym=tab_syn)
            spec.tabs.append(current_tab)
            mode = "tab_cols"
            continue

        # Строки реквизитов
        if mode == "attrs" and ":" in line:
            k, v = line.split(":", 1)
            spec.attrs.append(AttrDef(name=k.strip(), data_path=v.strip()))
            continue

        if mode == "tab_cols" and current_tab and ":" in line:
            k, v = line.split(":", 1)
            current_tab.columns.append(TabColDef(name=k.strip(), data_path=v.strip()))
            continue

        if mode == "list_cols" and ":" in line:
            k, v = line.split(":", 1)
            spec.list_columns.append(AttrDef(name=k.strip(), data_path=v.strip()))
            continue

        if mode == "columns" and ":" in line:
            k, v = line.split(":", 1)
            names = [name.strip() for name in v.split(",") if name.strip()]
            if k.strip() == "left":
                spec.left_attrs = names
            elif k.strip() == "right":
                spec.right_attrs = names
            continue

    return spec


# ─── XML → строка ─────────────────────────────────────────────────────────────

def indent_xml(elem: ET.Element, level: int = 0):
    """Добавляет отступы в ET-дерево (in-place)."""
    indent = "\n" + "\t" * level
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = indent + "\t"
        if not elem.tail or not elem.tail.strip():
            elem.tail = indent
        for child in elem:
            indent_xml(child, level + 1)
        # Последний дочерний элемент
        if not child.tail or not child.tail.strip():
            child.tail = indent
    else:
        if level and (not elem.tail or not elem.tail.strip()):
            elem.tail = indent
    if not level:
        elem.tail = "\n"


def to_xml_string(root: ET.Element) -> str:
    """Форматирует ET-дерево в отформатированный XML с BOM.
    
    ВАЖНО: Все NS-декларации из ALL_NS принудительно добавляются в корневой элемент,
    т.к. значения типа cfg:DynamicList в текстовых узлах требуют xmlns:cfg в scope.
    """
    indent_xml(root)
    raw = ET.tostring(root, encoding="unicode", xml_declaration=False)
    
    # Принудительно добавляем все NS-декларации на корневой элемент
    # ElementTree пишет только те NS что использованы в элементах/атрибутах,
    # но не учитывает QName-значения в текстовых узлах (напр. cfg:DynamicList)
    import re
    ns_decls = " ".join(
        f'xmlns:{prefix}="{uri}"' if prefix else f'xmlns="{uri}"'
        for prefix, uri in sorted(ALL_NS.items(), key=lambda x: x[0])
    )
    # Заменяем атрибуты корневого Form-элемента на полный набор NS
    def replace_root_attrs(m):
        # Оставляем version="2.20" из оригинала
        return f'<Form {ns_decls} version="2.20">'
    
    raw = re.sub(r'<Form [^>]+>', replace_root_attrs, raw, count=1)
    return "\ufeff<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + raw + "\n"
def main():
    parser = argparse.ArgumentParser(description="Компилятор DSL форм 1С → Form.xml")
    parser.add_argument("dsl_file", help="Путь к .1cform DSL-файлу")
    parser.add_argument("output_dir", help="Каталог для записи Form.xml")
    args = parser.parse_args()

    dsl_path = Path(args.dsl_file)
    if not dsl_path.exists():
        print(f"[ERROR] DSL-файл не найден: {dsl_path}", file=sys.stderr)
        sys.exit(1)

    text = dsl_path.read_text(encoding="utf-8-sig")
    spec = parse_dsl(text)

    if not spec.form_type:
        print("[ERROR] form_type не указан в DSL", file=sys.stderr)
        sys.exit(1)
    if not spec.object_name:
        print("[ERROR] object не указан в DSL", file=sys.stderr)
        sys.exit(1)

    # Выбираем построитель
    if spec.form_type in ("catalog_object", "document_object", "data_processor_form", "report_form"):
        root = build_object_form_xml(spec)
    elif spec.form_type == "catalog_choice":
        root = build_list_form_xml(spec, is_choice=True)
    elif spec.form_type in ("catalog_list", "document_list"):
        root = build_list_form_xml(spec, is_choice=False)
    else:
        print(f"[ERROR] Неизвестный form_type: {spec.form_type}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "Form.xml"
    out_path.write_text(to_xml_string(root), encoding="utf-8")
    print(f"[OK] Form.xml записан: {out_path}")


if __name__ == "__main__":
    main()
