"""Small toolkit to write a Power BI Project (.pbip) from Python.

* Semantic model  -> TMDL files  (tables, Power Query M, relationships, DAX measures)
* Report          -> PBIR JSON   (pages and visuals)

Used by build_model.py and build_report.py in this folder.
"""
from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent

# =============================================================================
# Semantic model (TMDL)
# =============================================================================
M_TYPES = {"string": "type text", "int64": "Int64.Type", "double": "type number", "date": "type date"}


@dataclass
class Col:
    name: str
    dtype: str = "string"              # string | int64 | double | date
    summarize: str | None = None       # default: sum for numbers, none otherwise
    fmt: str | None = None
    hidden: bool = False
    sort_by: str | None = None
    category: str | None = None        # e.g. Country
    key: bool = False


@dataclass
class Table:
    name: str
    columns: list[Col]
    csv: str | None = None             # file in the data folder (defaults to <name>.csv)
    is_date_table: bool = False
    measures_tmdl: str = ""            # TMDL measure block (already indented one tab)


@dataclass
class Rel:
    from_col: str                      # many side, "table.column"
    to_col: str                        # one side
    active: bool = True
    both_directions: bool = False
    dates: bool = False


def _tag(ns: str, *parts: str) -> str:
    return str(uuid.uuid5(uuid.uuid5(uuid.NAMESPACE_URL, ns), "/".join(parts)))


def _column_tmdl(ns: str, table: str, c: Col) -> str:
    out = [f"\tcolumn {c.name}"]
    if c.dtype == "date":
        out += ["\t\tdataType: dateTime", "\t\tformatString: yyyy-mm-dd"]
    else:
        out.append(f"\t\tdataType: {c.dtype}")
        if c.fmt:
            out.append(f"\t\tformatString: {c.fmt}")
        elif c.dtype == "int64":
            out.append("\t\tformatString: 0")
    if c.key:
        out.append("\t\tisKey")
    if c.hidden:
        out.append("\t\tisHidden")
    if c.category:
        out.append(f"\t\tdataCategory: {c.category}")
    out.append(f"\t\tlineageTag: {_tag(ns, table, c.name)}")
    summ = c.summarize or ("sum" if c.dtype in ("int64", "double") else "none")
    out.append(f"\t\tsummarizeBy: {summ}")
    out.append(f"\t\tsourceColumn: {c.name}")
    if c.sort_by:
        out.append(f"\t\tsortByColumn: {c.sort_by}")
    out.append("")
    if c.dtype == "date":
        out += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    if summ == "none" and c.dtype in ("int64", "double"):
        out += ["\t\tannotation SummarizationSetBy = User", ""]
    return "\n".join(out) + "\n"


def _partition_tmdl(t: Table) -> str:
    types = ", ".join(f'{{"{c.name}", {M_TYPES[c.dtype]}}}' for c in t.columns)
    csv = t.csv or f"{t.name}.csv"
    m = [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{csv}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]
    return f"\tpartition {t.name} = m\n\t\tmode: import\n\t\tsource =\n" + "\n".join("\t\t\t\t" + l for l in m) + "\n\n"


def measures_from_script(path: Path, ns: str) -> str:
    """Read a 'createOrReplace / ref table X' TMDL script and return the measure block for the table file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip().startswith("ref table"))
    out = []
    for l in lines[start + 1:]:
        l = l[1:] if l.startswith("\t") else l
        out.append(l)
        if l.startswith("\tmeasure "):
            name = l.split("=")[0].replace("\tmeasure", "").strip().strip("'")
            out.append(f"\t\tlineageTag: {_tag(ns, 'measure', name)}")
    return "\n".join(out).rstrip() + "\n\n"


def write_model(out_dir: Path, ns: str, tables: list[Table], rels: list[Rel], data_folder: str) -> None:
    d = out_dir / "definition"
    (d / "tables").mkdir(parents=True, exist_ok=True)
    (d / "cultures").mkdir(exist_ok=True)
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1606\n\n")
    (d / "cultures" / "en-GB.tmdl").write_text("cultureInfo en-GB\n\n")
    folder = data_folder.replace('"', '""')
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
        f"\tlineageTag: {_tag(ns, 'param')}\n\n\tannotation PBI_ResultType = Text\n\n")
    order = json.dumps(["DataFolder"] + [t.name for t in tables], separators=(",", ":"))
    (d / "model.tmdl").write_text(
        "model Model\n\tculture: en-GB\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: en-GB\n\tvalueFilterBehavior: independent\n"
        "\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
        f"annotation PBI_QueryOrder = {order}\n\n"
        "annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
        'annotation PBI_ProTooling = ["DevMode"]\n\n'
        + "".join(f"ref table {t.name}\n" for t in tables) + "\nref cultureInfo en-GB\n\n")
    for t in tables:
        body = f"table {t.name}\n" + ("\tdataCategory: Time\n" if t.is_date_table else "")
        body += f"\tlineageTag: {_tag(ns, t.name)}\n\n" + t.measures_tmdl
        body += "".join(_column_tmdl(ns, t.name, c) for c in t.columns)
        body += _partition_tmdl(t) + "\tannotation PBI_ResultType = Table\n"
        (d / "tables" / f"{t.name}.tmdl").write_text(body)
    rel_txt = ""
    for r in rels:
        rel_txt += f"relationship {_tag(ns, 'rel', r.from_col, r.to_col)}\n"
        if not r.active:
            rel_txt += "\tisActive: false\n"
        if r.both_directions:
            rel_txt += "\tcrossFilteringBehavior: bothDirections\n"
        if r.dates:
            rel_txt += "\tjoinOnDateBehavior: datePartOnly\n"
        rel_txt += f"\tfromColumn: {r.from_col}\n\ttoColumn: {r.to_col}\n\n"
    (d / "relationships.tmdl").write_text(rel_txt)


# =============================================================================
# Project skeleton (.pbip, .platform, definition.pbir, report.json, themes)
# =============================================================================
def write_skeleton(root: Path, name: str, theme_file: Path) -> None:
    """Create the files Power BI Desktop needs around the generated model and pages (only if missing)."""
    rep, sm = root / f"{name}.Report", root / f"{name}.SemanticModel"

    def put(path: Path, content: str) -> None:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    put(root / f"{name}.pbip", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{name}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2))
    for folder, kind in [(rep, "Report"), (sm, "SemanticModel")]:
        put(folder / ".platform", json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": name},
            "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}}, indent=2))
    put(rep / "definition.pbir", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{name}.SemanticModel"}}}, indent=2))
    put(sm / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}}, indent=2))
    put(rep / "definition" / "version.json", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"}, indent=2))
    version = {"visual": "2.14.0", "report": "3.4.0", "page": "2.3.1"}
    put(rep / "definition" / "report.json", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "Fluent2-CY26SU10", "reportVersionAtImport": version, "type": "SharedResources"},
            "customTheme": {"name": "ReportTheme.json", "reportVersionAtImport": version, "type": "RegisteredResources"}},
        "objects": {"section": [{"properties": {"verticalAlignment": {"expr": {"Literal": {"Value": "'Top'"}}}}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "Fluent2-CY26SU10", "path": "BaseThemes/Fluent2-CY26SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "ReportTheme.json", "path": "ReportTheme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}}, indent=2))
    base = rep / "StaticResources" / "SharedResources" / "BaseThemes" / "Fluent2-CY26SU10.json"
    if not base.exists():
        base.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / "Fluent2-CY26SU10.json", base)
    custom = rep / "StaticResources" / "RegisteredResources" / "ReportTheme.json"
    custom.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(theme_file, custom)


# =============================================================================
# Report (PBIR)
# =============================================================================
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.14.0/schema.json"
PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
W, H, M, GAP = 1920, 1080, 30, 18
TOP_KPI, KPI_H, ROW1_Y, ROW_H = 118, 112, 248, 400
ROW2_Y = ROW1_Y + ROW_H + 16


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + text.replace("'", "''") + "'")


def measure(table, name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def column(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def proj(field, display=None):
    kind = "Measure" if "Measure" in field else "Column"
    ent, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


def _as_proj(item):
    return proj(*item) if isinstance(item, tuple) else proj(item)


def container(title=None, show_bg=True, show_border=True):
    o = {"title": [{"properties": {"show": lit("true"), "text": s(title), "fontSize": lit("14D"), "bold": lit("true")}}]
         if title else [{"properties": {"show": lit("false")}}],
         "subTitle": [{"properties": {"show": lit("false")}}]}
    if not show_bg:
        o["background"] = [{"properties": {"show": lit("false")}}]
    if not show_border:
        o["border"] = [{"properties": {"show": lit("false")}}]
    return o


# ---------- filters -------------------------------------------------------------
def _src(col_name):
    return {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": col_name}}


def topn_filter(name, table, col, n, by_table, by_measure):
    frm = [{"Name": "d", "Entity": table, "Type": 0}]
    by_src = "d"
    if by_table != table:
        frm.append({"Name": "f", "Entity": by_table, "Type": 0})
        by_src = "f"
    return {"name": name, "field": column(table, col), "type": "TopN", "filter": {
        "Version": 2,
        "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": {
            "Version": 2, "From": frm,
            "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": col}, "Name": "field"}],
            "OrderBy": [{"Direction": 2, "Expression": {"Measure": {
                "Expression": {"SourceRef": {"Source": by_src}}, "Property": by_measure}}}],
            "Top": n}}}, "Type": 2},
            {"Name": "d", "Entity": table, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [_src(col)], "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


def in_filter(name, table, col, values, negate=False):
    vals = [[{"Literal": {"Value": v}}] for v in values]
    cond = {"In": {"Expressions": [_src(col)], "Values": vals}}
    if negate:
        cond = {"Not": {"Expression": cond}}
    return {"name": name, "field": column(table, col), "type": "Categorical", "filter": {
        "Version": 2, "From": [{"Name": "d", "Entity": table, "Type": 0}], "Where": [{"Condition": cond}]}}


def not_blank_filter(name, table, col, is_text=False):
    """Hide blank items. Empty CSV cells load as '' in text columns and as null in number columns."""
    return in_filter(name, table, col, ["null", "''"] if is_text else ["null"], negate=True)


def min_filter(name, table, col, minimum):
    """Advanced filter: col >= minimum (whole number)."""
    return {"name": name, "field": column(table, col), "type": "Advanced", "filter": {
        "Version": 2, "From": [{"Name": "d", "Entity": table, "Type": 0}],
        "Where": [{"Condition": {"Comparison": {"ComparisonKind": 2, "Left": _src(col),
                                                "Right": {"Literal": {"Value": f"{minimum}L"}}}}}]}}


def text(v):
    return "'" + v.replace("'", "''") + "'"


# ---------- visuals ---------------------------------------------------------------
def textbox(value, size="24pt"):
    return {"visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": value, "textStyle": {"fontWeight": "bold", "fontSize": size}}]}]}}]},
            "visualContainerObjects": container(show_bg=False, show_border=False), "drillFilterOtherVisuals": True}


def card(field, display=None, label_size="30D", show_category=True, transparent=False):
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(field, display)]}}},
            "objects": {"labels": [{"properties": {"fontSize": lit(label_size)}}],
                        "categoryLabels": [{"properties": {"show": lit("true" if show_category else "false"),
                                                           "fontSize": lit("12D")}}]},
            "visualContainerObjects": container(show_bg=not transparent, show_border=not transparent),
            "drillFilterOtherVisuals": True}


def slicer(field, display):
    return {"visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(field, display)]}}},
            "objects": {"data": [{"properties": {"mode": s("Dropdown")}}],
                        "header": [{"properties": {"show": lit("true"), "fontSize": lit("11D")}}]},
            "visualContainerObjects": container(), "drillFilterOtherVisuals": True}


def chart(vtype, title, category, values, series=None, sort=None, labels=False, categorical_axis=False,
          extra_objects=None, category_role="Category", value_role="Y", extra_roles=None):
    qs = {category_role: {"projections": [_as_proj(category)]},
          value_role: {"projections": [_as_proj(v) for v in values]}}
    if series:
        qs["Series"] = {"projections": [_as_proj(series)]}
    for role, items in (extra_roles or {}).items():
        qs[role] = {"projections": [_as_proj(i) for i in items]}
    query = {"queryState": qs}
    if sort:
        query["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    objects = dict(extra_objects or {})
    if labels:
        objects["labels"] = [{"properties": {"show": lit("true"), "fontSize": lit("11D"),
                                             "labelDisplayUnits": lit("1D")}}]
    if categorical_axis:
        objects["categoryAxis"] = [{"properties": {"axisType": s("Categorical")}}]
    v = {"visualType": vtype, "query": query, "visualContainerObjects": container(title),
         "drillFilterOtherVisuals": True}
    if objects:
        v["objects"] = objects
    return v


def single_color(hex_color):
    return {"dataPoint": [{"properties": {"fill": {"solid": {"color": s(hex_color)}}},
                           "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}],
            "legend": [{"properties": {"show": lit("false")}}]}


def color_by_measure(table, name):
    return {"dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": measure(table, name)}}}},
                           "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}


def matrix(title, rows, values, sort=None):
    query = {"queryState": {"Rows": {"projections": [_as_proj(rows)]},
                            "Values": {"projections": [_as_proj(v) for v in values]}}}
    if sort:
        query["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    return {"visualType": "pivotTable",
            "query": query,
            "objects": {"values": [{"properties": {"fontSize": lit("12D")}}],
                        "columnHeaders": [{"properties": {"fontSize": lit("12D")}}],
                        "rowHeaders": [{"properties": {"fontSize": lit("12D")}}]},
            "visualContainerObjects": container(title), "drillFilterOtherVisuals": True}


def table_visual(title, values, sort=None):
    query = {"queryState": {"Values": {"projections": [_as_proj(v) for v in values]}}}
    if sort:
        query["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    return {"visualType": "tableEx", "query": query,
            "objects": {"values": [{"properties": {"fontSize": lit("12D")}}],
                        "columnHeaders": [{"properties": {"fontSize": lit("12D")}}],
                        "total": [{"properties": {"totals": lit("false")}}]},
            "visualContainerObjects": container(title), "drillFilterOtherVisuals": True}


# ---------- pages & layout -------------------------------------------------------
@dataclass
class Page:
    name: str
    display: str
    visuals: list = field(default_factory=list)

    def add(self, vname, x, y, w, h, visual, filters=None):
        v = {"$schema": VISUAL_SCHEMA, "name": vname,
             "position": {"x": round(x, 2), "y": round(y, 2), "z": len(self.visuals) * 1000,
                          "height": round(h, 2), "width": round(w, 2), "tabOrder": len(self.visuals) * 1000},
             "visual": visual}
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)

    def header(self, title, subtitle_field, slicers, prefix):
        """slicers: list of (field, display, filters_or_None)"""
        self.add(f"{prefix}Title", M, 12, 900, 56, textbox(title))
        self.add(f"{prefix}Subtitle", M, 62, 700, 44, card(subtitle_field, label_size="13D",
                                                           show_category=False, transparent=True))
        sw, sh = 230, 74
        n = len(slicers)
        for i, (fld, disp, flt) in enumerate(slicers):
            x = W - M - (n - i) * sw - (n - 1 - i) * GAP
            self.add(f"{prefix}Slicer{i + 1}", x, 18, sw, sh, slicer(fld, disp), flt)

    def kpis(self, items, prefix):
        """items: list of field or (field, display)"""
        n = len(items)
        w = (W - 2 * M - GAP * (n - 1)) / n
        for i, it in enumerate(items):
            fld, disp = it if isinstance(it, tuple) else (it, None)
            self.add(f"{prefix}Kpi{i + 1}", M + i * (w + GAP), TOP_KPI, w, KPI_H, card(fld, disp))

    def row(self, y, items):
        """items: (weight, name, visual[, filters])"""
        avail = W - 2 * M - GAP * (len(items) - 1)
        total = sum(i[0] for i in items)
        x = M
        for weight, vname, visual, *flt in items:
            w = avail * weight / total
            self.add(vname, x, y, w, ROW_H, visual, flt[0] if flt else None)
            x += w + GAP


def write_pages(report_dir: Path, pages: list[Page]) -> None:
    d = report_dir / "definition" / "pages"
    d.mkdir(parents=True, exist_ok=True)
    (d / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}, indent=2))
    for p in pages:
        pd_ = d / p.name
        (pd_ / "visuals").mkdir(parents=True, exist_ok=True)
        (pd_ / "page.json").write_text(json.dumps({
            "$schema": PAGE_SCHEMA, "name": p.name, "displayName": p.display,
            "displayOption": "FitToPage", "height": H, "width": W}, indent=2))
        for v in p.visuals:
            vd = pd_ / "visuals" / v["name"]
            vd.mkdir(parents=True, exist_ok=True)
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False))
    print("pages:", [(p.display, len(p.visuals)) for p in pages])
