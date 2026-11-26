#!/usr/bin/env python3
"""
build_bsl_modules.py — генераторы BSL-модулей с маркерной синхронизацией BSP.

Принцип работы:
- BSP-блоки оборачиваются маркерами:
    // СтандартныеПодсистемы.ИмяПодсистемы
    ...
    // Конец СтандартныеПодсистемы.ИмяПодсистемы
- При обновлении существующего файла:
  - добавляются блоки для новых подсистем
  - удаляются блоки убранных подсистем
  - пользовательский код вне маркеров не трогается
- При создании нового файла генерируются все нужные блоки сразу.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

TAB = "\t"
BOM = "﻿"

MARKER_START = "// СтандартныеПодсистемы.{}"
MARKER_END = "// Конец СтандартныеПодсистемы.{}"

# ─── Вспомогательные типы ──────────────────────────────────────────────────────

@dataclass
class PrintFormInfo:
    presentation: str
    identifier: str
    layout_name: str


# ─── BslPatcher ───────────────────────────────────────────────────────────────

class BslPatcher:
    """Маркерный движок для управления BSP-блоками в BSL-модуле."""

    def __init__(self, content: str = ""):
        text = content.lstrip(BOM)
        self.lines: list[str] = text.splitlines()

    # ── Поиск ──────────────────────────────────────────────────────────────────

    def has_bsp_block(self, subsystem: str) -> bool:
        marker = MARKER_START.format(subsystem)
        return any(marker in line for line in self.lines)

    def _bsp_ranges(self, subsystem: str) -> list[tuple[int, int]]:
        """Возвращает список пар (start_idx, end_idx) для всех блоков подсистемы."""
        start_m = MARKER_START.format(subsystem)
        end_m = MARKER_END.format(subsystem)
        ranges: list[tuple[int, int]] = []
        start_idx: int | None = None
        for i, line in enumerate(self.lines):
            if start_m in line:
                start_idx = i
            elif end_m in line and start_idx is not None:
                ranges.append((start_idx, i))
                start_idx = None
        return ranges

    def _proc_range(self, name: str) -> tuple[int, int] | None:
        """Находит диапазон строк процедуры/функции по имени (включая строку директивы &...)."""
        start_idx: int | None = None
        for i, line in enumerate(self.lines):
            stripped = line.strip()
            if start_idx is None:
                if re.match(
                    r'(?:Процедура|Функция)\s+' + re.escape(name) + r'\s*[\(\(]',
                    stripped, re.IGNORECASE
                ):
                    # Смотрим, есть ли &Директива на предыдущей строке
                    actual_start = i
                    if i > 0 and re.match(r'&\w+', self.lines[i - 1].strip()):
                        actual_start = i - 1
                    start_idx = actual_start
            else:
                if re.match(r'КонецПроцедуры|КонецФункции', stripped, re.IGNORECASE):
                    return (start_idx, i)
        return None

    def has_proc(self, name: str) -> bool:
        return self._proc_range(name) is not None

    # ── Удаление ───────────────────────────────────────────────────────────────

    def remove_bsp_blocks(self, subsystem: str) -> None:
        """Удалить все BSP-блоки подсистемы вместе с окружающими пустыми строками."""
        for start, end in reversed(self._bsp_ranges(subsystem)):
            # расширяем вверх по пустым строкам
            actual_start = start
            while actual_start > 0 and not self.lines[actual_start - 1].strip():
                actual_start -= 1
            # расширяем вниз
            actual_end = end
            while actual_end < len(self.lines) - 1 and not self.lines[actual_end + 1].strip():
                actual_end += 1
            self.lines = self.lines[:actual_start] + self.lines[actual_end + 1:]

    # ── Вставка inline-блока внутри существующей процедуры ────────────────────

    def insert_inline_bsp_block(
        self,
        proc_name: str,
        subsystem: str,
        block_lines: list[str],
    ) -> bool:
        """Вставить BSP-блок в начало тела существующей процедуры.
        Возвращает True при успехе, False если процедура не найдена."""
        rng = self._proc_range(proc_name)
        if rng is None:
            return False
        start, _end = rng
        # ищем строку с объявлением процедуры
        insert_after = start
        for i in range(start, _end):
            if re.match(r'(?:Процедура|Функция)', self.lines[i].strip(), re.IGNORECASE):
                insert_after = i
                break

        indent = TAB
        block = [
            f"{indent}{MARKER_START.format(subsystem)}",
            *[f"{indent}{l}" if l.strip() else "" for l in block_lines],
            f"{indent}{MARKER_END.format(subsystem)}",
        ]
        self.lines = (
            self.lines[:insert_after + 1]
            + block
            + self.lines[insert_after + 1:]
        )
        return True

    # ── Добавление standalone-блока в конец файла ─────────────────────────────

    def add_standalone_bsp_block(
        self,
        subsystem: str,
        proc_lines: list[str],
    ) -> None:
        """Добавить standalone BSP-блок (обёртку вокруг новых процедур) в конец."""
        self._trim_trailing_empty()
        block: list[str] = [
            "",
            MARKER_START.format(subsystem),
            "",
            *proc_lines,
            "",
            MARKER_END.format(subsystem),
        ]
        self.lines.extend(block)

    # ── Добавление новой процедуры в конец (если не существует) ──────────────

    def add_proc_if_missing(self, proc_name: str, proc_lines: list[str]) -> None:
        if not self.has_proc(proc_name):
            self._trim_trailing_empty()
            self.lines.extend(["", *proc_lines])

    # ── Служебное ──────────────────────────────────────────────────────────────

    def _trim_trailing_empty(self) -> None:
        while self.lines and not self.lines[-1].strip():
            self.lines.pop()

    def to_bsl(self) -> str:
        return BOM + "\n".join(self.lines) + "\n"


# ─── Вспомогательные функции ──────────────────────────────────────────────────

def _write_if_changed(path: Path, content: str) -> bool:
    """Записать файл только если содержимое изменилось. Возвращает True при записи."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if existing == content:
            return False
    path.write_text(content, encoding="utf-8")
    return True


def _read_or_empty(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


# ─── Типы форм ────────────────────────────────────────────────────────────────

def _form_context(section: str, form_name: str) -> str:
    """
    Определяет контекст формы для генерации BSP-кода.
    Возвращает: 'object' | 'list' | 'choice' | 'processor'
    """
    name_lower = form_name.lower()
    if any(x in name_lower for x in ("списк", "list")):
        return "list"
    if any(x in name_lower for x in ("выбор", "choice")):
        return "choice"
    if section in ("DataProcessors", "Reports"):
        return "processor"
    return "object"


# ─── BSP-блоки: ПодключаемыеКоманды ──────────────────────────────────────────

def _apply_bsp_connectable_commands(
    p: BslPatcher,
    context: str,  # 'object' | 'list' | 'processor'
) -> None:
    """Применить BSP-блоки ПодключаемыеКоманды к модулю формы."""
    sub = "ПодключаемыеКоманды"
    if p.has_bsp_block(sub):
        return  # уже есть — не трогаем

    # Inline-блоки в стандартных обработчиках
    p.insert_inline_bsp_block(
        "ПриСозданииНаСервере", sub,
        ["ПодключаемыеКоманды.ПриСозданииНаСервере(ЭтотОбъект);"],
    )

    if context == "object":
        p.insert_inline_bsp_block(
            "ПриОткрытии", sub,
            ["ПодключаемыеКомандыКлиент.НачатьОбновлениеКоманд(ЭтотОбъект);"],
        )
        p.insert_inline_bsp_block(
            "ПриЧтенииНаСервере", sub,
            ["ПодключаемыеКомандыКлиентСервер.ОбновитьКоманды(ЭтотОбъект, Объект);"],
        )
        p.insert_inline_bsp_block(
            "ПослеЗаписи", sub,
            [
                'Если ОбщегоНазначенияКлиент.ПодсистемаСуществует("СтандартныеПодсистемы.ПодключаемыеКоманды") Тогда',
                TAB + 'МодульПодключаемыеКомандыКлиент = ОбщегоНазначенияКлиент.ОбщийМодуль("ПодключаемыеКомандыКлиент");',
                TAB + "МодульПодключаемыеКомандыКлиент.ПослеЗаписи(ЭтотОбъект, Объект, ПараметрыЗаписи);",
                "КонецЕсли;",
            ],
        )
        exec_target = "Объект"

    elif context == "list":
        p.insert_inline_bsp_block(
            "СписокПриАктивизацииСтроки", sub,
            ["ПодключаемыеКомандыКлиент.НачатьОбновлениеКоманд(ЭтотОбъект);"],
        )
        exec_target = "Элементы.Список"

    else:  # processor / report
        p.insert_inline_bsp_block(
            "ПриОткрытии", sub,
            ["ПодключаемыеКомандыКлиент.НачатьОбновлениеКоманд(ЭтотОбъект);"],
        )
        exec_target = "ЭтотОбъект"

    # Standalone-блок с сервисными процедурами
    p.add_standalone_bsp_block(sub, [
        "&НаСервере",
        "Процедура ВыполнитьКомандуНаСервере(ПараметрыВыполнения)",
        f"{TAB}ПодключаемыеКоманды.ВыполнитьКоманду(ЭтотОбъект, ПараметрыВыполнения, {exec_target});",
        "КонецПроцедуры",
        "",
        "&НаКлиентеНаСервереБезКонтекста",
        "Процедура Подключаемый_ПродолжитьВыполнениеКомандыНаСервере(ПараметрыВыполнения, ДополнительныеПараметры) Экспорт",
        f"{TAB}ВыполнитьКомандуНаСервере(ПараметрыВыполнения);",
        "КонецПроцедуры",
    ])


def _remove_bsp_connectable_commands(p: BslPatcher) -> None:
    p.remove_bsp_blocks("ПодключаемыеКоманды")


# ─── BSP-блоки: Печать (менеджер) ─────────────────────────────────────────────

def _apply_bsp_print_manager(
    p: BslPatcher,
    print_forms: list[PrintFormInfo],
) -> None:
    """Применить BSP-блоки Печать к модулю менеджера."""
    sub = "Печать"
    if p.has_bsp_block(sub):
        return

    # ДобавитьКомандыПечати
    add_lines: list[str] = [
        "Процедура ДобавитьКомандыПечати(КомандыПечати, Параметры, СтандартнаяОбработка) Экспорт",
    ]
    for pf in print_forms:
        add_lines.append(
            f'{TAB}УправлениеПечатью.ДобавитьКоманду(КомандыПечати, НСтр("ru=\'{pf.presentation}\'"), "{pf.identifier}", Истина);'
        )
    add_lines.append("КонецПроцедуры")

    # Процедура Печать
    print_lines: list[str] = [
        "Процедура Печать(МассивОбъектов, КоллекцияПечатныхФорм, ОбъектыПечати, ПараметрыВывода) Экспорт",
    ]
    for pf in print_forms:
        print_lines += [
            f"{TAB}// TODO: реализовать печатную форму «{pf.presentation}»",
            f'{TAB}// ТабДокумент = УправлениеПечатью.СоздатьТабличныйДокументДляПечати(КоллекцияПечатныхФорм, "{pf.identifier}");',
            f'{TAB}// Макет = ПолучитьМакет("{pf.layout_name}");',
            f'{TAB}// ...заполнить ТабДокумент...',
            f'{TAB}// УправлениеПечатью.УстановитьТабличныйДокументДляПечати(КоллекцияПечатныхФорм, "{pf.identifier}", ТабДокумент);',
            "",
        ]
    print_lines.append("КонецПроцедуры")

    p.add_standalone_bsp_block(sub, add_lines + [""] + print_lines)


def _remove_bsp_print_manager(p: BslPatcher) -> None:
    p.remove_bsp_blocks("Печать")


# ─── BSP-блоки: ИнтеграцияС1СДокументооборотом (объектный модуль документа) ──

def _apply_bsp_doc_flow(p: BslPatcher) -> None:
    sub = "ИнтеграцияС1СДокументооборотом"
    if p.has_bsp_block(sub):
        return
    p.insert_inline_bsp_block(
        "ПередЗаписью", sub,
        ["ИнтеграцияС1СДокументооборотомСобытия.ПередЗаписью(ЭтотОбъект, Отказ);"],
    )
    p.insert_inline_bsp_block(
        "ПриЗаписи", sub,
        ["ИнтеграцияС1СДокументооборотомСобытия.ПриЗаписи(ЭтотОбъект, Отказ);"],
    )


def _remove_bsp_doc_flow(p: BslPatcher) -> None:
    p.remove_bsp_blocks("ИнтеграцияС1СДокументооборотом")


# ─── Генератор: модуль формы ───────────────────────────────────────────────────

def _base_form_module(context: str) -> str:
    """Создать базовый модуль формы с пустыми стандартными обработчиками."""
    lines: list[str] = [BOM]

    if context == "object":
        procs = [
            ("&НаСервере", "ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)"),
            ("&НаКлиенте", "ПриОткрытии(Отказ)"),
            ("&НаСервере", "ПриЧтенииНаСервере(ТекущийОбъект)"),
            ("&НаКлиенте", "ПослеЗаписи(ПараметрыЗаписи)"),
        ]
    elif context == "list":
        procs = [
            ("&НаСервере", "ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)"),
            ("&НаКлиенте", "СписокПриАктивизацииСтроки(Элемент)"),
        ]
    elif context == "processor":
        procs = [
            ("&НаСервере", "ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)"),
            ("&НаКлиенте", "ПриОткрытии(Отказ)"),
        ]
    else:
        return BOM + "\n"

    for directive, signature in procs:
        lines += [
            "",
            directive,
            f"Процедура {signature}",
            TAB,
            "КонецПроцедуры",
        ]

    lines.append("")
    return "\n".join(lines)


def patch_form_module(
    path: Path,
    section: str,
    form_name: str,
    bsp_list: list[str],
    print_forms: list[PrintFormInfo],
) -> None:
    """Создать или обновить модуль формы с нужными BSP-блоками."""
    context = _form_context(section, form_name)
    if context == "choice":
        # Форма выбора — пустой модуль
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(BOM + "\n", encoding="utf-8")
        return

    existing = _read_or_empty(path)
    if not existing.strip().lstrip(BOM):
        existing = _base_form_module(context)

    p = BslPatcher(existing)

    # ПодключаемыеКоманды
    if "ПодключаемыеКоманды" in bsp_list:
        _apply_bsp_connectable_commands(p, context)
    else:
        if p.has_bsp_block("ПодключаемыеКоманды"):
            _remove_bsp_connectable_commands(p)

    _write_if_changed(path, p.to_bsl())


# ─── Генератор: объектный модуль ──────────────────────────────────────────────

def _base_object_module_catalog() -> str:
    lines = [BOM, ""]
    procs = [
        ("", "ОбработкаПроверкиЗаполнения(Отказ, ПроверяемыеРеквизиты)"),
    ]
    for directive, sig in procs:
        if directive:
            lines.append(directive)
        lines += [f"Процедура {sig}", TAB, "КонецПроцедуры", ""]
    return "\n".join(lines)


def _base_object_module_document() -> str:
    lines = [BOM, ""]
    procs = [
        ("", "ПередЗаписью(Отказ, РежимЗаписи, РежимПроведения)"),
        ("", "ПриЗаписи(Отказ, РежимЗаписи, РежимПроведения)"),
        ("", "ОбработкаПроведения(Отказ, РежимПроведения)"),
        ("", "ОбработкаУдаленияПроведения(Отказ)"),
        ("", "ОбработкаПроверкиЗаполнения(Отказ, ПроверяемыеРеквизиты)"),
    ]
    for _d, sig in procs:
        lines += [f"Процедура {sig}", TAB, "КонецПроцедуры", ""]
    return "\n".join(lines)


def patch_object_module(
    path: Path,
    section: str,
    bsp_list: list[str],
) -> None:
    """Создать или обновить ObjectModule.bsl."""
    existing = _read_or_empty(path)
    if not existing.strip().lstrip(BOM):
        if section == "Documents":
            existing = _base_object_module_document()
        elif section == "Catalogs":
            existing = _base_object_module_catalog()
        else:
            existing = BOM + "\n"

    p = BslPatcher(existing)

    # ИнтеграцияС1СДокументооборотом — только для документов
    if section == "Documents":
        if "ИнтеграцияС1СДокументооборотом" in bsp_list:
            _apply_bsp_doc_flow(p)
        else:
            if p.has_bsp_block("ИнтеграцияС1СДокументооборотом"):
                _remove_bsp_doc_flow(p)

    _write_if_changed(path, p.to_bsl())


# ─── Генератор: модуль менеджера ──────────────────────────────────────────────

def patch_manager_module(
    path: Path,
    bsp_list: list[str],
    print_forms: list[PrintFormInfo],
) -> None:
    """Создать или обновить ManagerModule.bsl."""
    existing = _read_or_empty(path)
    if not existing.strip().lstrip(BOM):
        existing = BOM + "\n"

    p = BslPatcher(existing)

    # Печать
    effective_bsp = list(bsp_list)
    if print_forms and "Печать" not in effective_bsp:
        effective_bsp.append("Печать")

    if "Печать" in effective_bsp:
        _apply_bsp_print_manager(p, print_forms)
    else:
        if p.has_bsp_block("Печать"):
            _remove_bsp_print_manager(p)

    _write_if_changed(path, p.to_bsl())


# ─── Генератор: модуль набора записей ─────────────────────────────────────────

def patch_recordset_module(path: Path) -> None:
    """Создать модуль набора записей (пустой стаб) если не существует."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(BOM + "\n", encoding="utf-8")


# ─── Генератор: общий модуль ──────────────────────────────────────────────────

def patch_common_module(path: Path) -> None:
    """Создать общий модуль (пустой) если не существует."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(BOM + "\n", encoding="utf-8")
