"""
iit_pdf_converter.py
====================

Convertit un fichier .docx, .pdf ou .txt en PDF au format « RAG IIT / ISB »
(même template que 04_IIT_Licences_Technologiques.pdf, 03_IIT_Architecture_ISA.pdf, etc.) :

  - A4, marges 54,2 pt, une colonne, police Liberation Sans (repli : Arial / Helvetica)
  - Page 1 : titre 21 pt #0B2F5B, ligne établissement en gras, préambule & conventions
  - Une section par page : « [IIT-0xx] Titre » ou « [ISB-0xx] Titre » en gras 11,5 pt #0B2F5B
  - Bloc méta 8,3 pt #444444, fond #F1F5FB, bordure gauche #2A78D6
  - Champs « Libellé : valeur » avec libellé en gras, listes à puces indentées
  - Pied de page centré 8 pt #555555 :
        « <préfixe> — collecte <AAAA-MM-JJ> — page X / N »
  - REFORMULATION AUTOMATIQUE : si le document entrant est un texte brut sans identifiants,
    il est automatiquement analysé et restructuré selon la forme générale standard des PDF RAG !

Dépendances :
    pip install python-docx reportlab pdfplumber
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Tuple, Union
from xml.sax.saxutils import escape

import pdfplumber
from docx import Document as DocxDocument
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

# ---------------------------------------------------------------------------
# 0. CONSTANTES DU TEMPLATE (relevées dans le PDF de référence)
# ---------------------------------------------------------------------------

PAGE_W, PAGE_H = A4
MARGIN = 54.2                      # pt (≈ 19,1 mm) gauche / droite / haut
BOTTOM_LIMIT = 56.9                # pt : le contenu s'arrête à 56,9 pt du bas
FRAME_PAD = 6                      # padding interne des Frame ReportLab (compensé)
TOP_ADJUST = 2.7                   # alignement de la 1re ligne sur WeasyPrint
CONTENT_W = PAGE_W - 2 * MARGIN    # ≈ 487 pt

COLOR_TITLE = HexColor("#0B2F5B")        # titre du document + titres de section
COLOR_TEXT = HexColor("#111111")         # texte courant
COLOR_META_TEXT = HexColor("#444444")    # texte du bloc méta
COLOR_META_BG = HexColor("#F1F5FB")      # fond du bloc méta
COLOR_META_BORDER = HexColor("#2A78D6")  # bordure gauche du bloc méta
COLOR_FOOTER = HexColor("#555555")       # pied de page

FONT_REGULAR = "IIT-Sans"
FONT_BOLD = "IIT-Sans-Bold"

DEFAULT_FORMAT_LINE = (
    "Format : texte sélectionnable, une colonne, sections courtes et autonomes "
    "avec identifiant, URL source et date de collecte."
)
DEFAULT_CONVENTIONS = (
    "Conventions : DT = dinar tunisien ; € = euro. « par 9 mois » dans les frais est la "
    "période de facturation affichée par le site (une année universitaire), pas la durée "
    "du programme. Les montants sont ceux de la première année, indicatifs, à confirmer "
    "auprès de l'établissement. Quand le site ne donne pas une information, la section le "
    "dit (« non indiqué ») : l'assistant doit alors orienter vers l'établissement et ne pas "
    "deviner. Informations communes (admission, règlement intérieur, vie étudiante, contacts "
    "généraux) : document « {doc_commun} »."
)
DEFAULT_DISCLAIMER = (
    "Document non officiel : pour toute décision, confirmer auprès de l'établissement "
    "({contact_officiel})."
)

# Identifiant de section : [IIT-028], [ISB-004], [2I2S-012] ...
# En ENTRÉE, on accepte 2 à 4 chiffres et un préfixe de 2 à 8 caractères alnum ;
# en SORTIE (PDF RAG), on renvoie TOUJOURS la forme canonique exigée par agentic_rag :
#   SECTION_ID = [A-Z0-9]{2,8}-\d{3,}   (cf. backend/app/agentic_rag.py)
_ID = r"[A-Z0-9]{2,8}-\d{2,4}"
RAG_SECTION_ID = r"[A-Z0-9]{2,8}-\d{3,}"
_SECTION_ID_PARSE_RE = re.compile(r"^([A-Z0-9]{2,8})-(\d+)$")


def _norm_section_id(sid: str) -> str:
    r"""Normalise un identifiant de section vers [A-Z0-9]{2,8}-\d{3,}.

    - majuscules ;
    - complète le numéro à AU MOINS 3 chiffres (ex. IIT-12 -> IIT-012) ;
    - laisse inchangés les identifiants déjà conformes (ex. IIT-1234, 2I2S-012).
    Cela aligne la sortie du converter sur le `SECTION_ID` d'agentic_rag,
    qui exige `\d{3,}` pour découper et indexer la section.
    """
    sid = (sid or "").strip().upper()
    m = _SECTION_ID_PARSE_RE.match(sid)
    if not m:
        return sid
    prefix, number = m.group(1), m.group(2)
    if len(number) < 3:
        number = number.zfill(3)
    return f"{prefix}-{number}"


SECTION_BRACKET_RE = re.compile(rf"^\s*(?:#{{1,6}}\s*)?\[({_ID})\]\s*[:\-–—]?\s*(.*)$")
SECTION_HASH_RE = re.compile(rf"^\s*#{{1,6}}\s*({_ID})\b\s*[:\-–—]?\s*(.*)$")
SECTION_PLAIN_RE = re.compile(rf"^\s*({_ID})\b\s*[:\-–—]?\s*(.*)$")
FOOTER_RE = re.compile(r"—\s*page\s+\d+\s*/\s*\d+\s*$", re.IGNORECASE)
DATE_META_RE = re.compile(r"Date de collecte\s*:\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
DATE_ANY_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
FIELD_RE = re.compile(r"^([A-ZÀ-Ýa-zà-ÿ][^:.;|]{0,45}?)\s*:\s*(.+)$")
BULLET_CHARS = ("•", "▪", "◦", "●", "-", "*", "–")


# ---------------------------------------------------------------------------
# 1. MODÈLE INTERMÉDIAIRE
# ---------------------------------------------------------------------------

@dataclass
class Block:
    kind: str                       # "field" | "list" | "para"
    label: str = ""                 # field : libellé (sans « : ») / list : titre
    text: str = ""                  # field : valeur / para : texte
    items: List[str] = field(default_factory=list)


@dataclass
class Section:
    id: str
    title: str
    meta: str = ""
    blocks: List[Block] = field(default_factory=list)


@dataclass
class ParsedDoc:
    title: str = ""
    etablissement: str = ""
    preamble: List[str] = field(default_factory=list)
    sections: List[Section] = field(default_factory=list)


def _join(a: str, b: str) -> str:
    """Recolle deux morceaux de ligne (retour à la ligne du PDF source)."""
    a, b = a.rstrip(), b.strip()
    if not a:
        return b
    if not b:
        return a
    if a.endswith("/") or (a.endswith("-") and not a.endswith(" -")):
        return a + b
    return f"{a} {b}"


class _Builder:
    """Construit un ParsedDoc ligne par ligne (partagé PDF / DOCX / TXT)."""

    def __init__(self) -> None:
        self.doc = ParsedDoc()
        self._last: Optional[str] = None

    @property
    def sec(self) -> Optional[Section]:
        return self.doc.sections[-1] if self.doc.sections else None

    # -- préambule --
    def title(self, text: str) -> None:
        self.doc.title = _join(self.doc.title, text) if self._last == "title" else (self.doc.title or text)
        self._last = "title"

    def etab(self, text: str) -> None:
        self.doc.etablissement = _join(self.doc.etablissement, text) if self._last == "etab" else text
        self._last = "etab"

    def pre(self, text: str, continuation: bool = False) -> None:
        if continuation and self._last in ("pre", "etab", "title"):
            if self._last == "pre" and self.doc.preamble:
                self.doc.preamble[-1] = _join(self.doc.preamble[-1], text)
            elif self._last == "etab":
                self.doc.etablissement = _join(self.doc.etablissement, text)
            else:
                self.doc.title = _join(self.doc.title, text)
            return
        self.doc.preamble.append(text.strip())
        self._last = "pre"

    # -- sections --
    def section(self, sid: str, title: str) -> None:
        self.doc.sections.append(Section(id=_norm_section_id(sid), title=title.strip()))
        self._last = "header"

    def header_cont(self, text: str) -> None:
        if self.sec:
            self.sec.title = _join(self.sec.title, text)

    def meta(self, text: str) -> None:
        if self.sec:
            self.sec.meta = _join(self.sec.meta, text)
            self._last = "meta"

    def field(self, label: str, value: str) -> None:
        if self.sec:
            self.sec.blocks.append(Block("field", label=label.strip().rstrip(":").strip(), text=value.strip()))
            self._last = "block"

    def list_heading(self, text: str) -> None:
        if self.sec:
            self.sec.blocks.append(Block("list", label=text.strip()))
            self._last = "block"

    def bullet(self, text: str) -> None:
        if not self.sec:
            return
        b = self.sec.blocks[-1] if self.sec.blocks else None
        if b is None or b.kind != "list":
            b = Block("list")
            self.sec.blocks.append(b)
        b.items.append(text.strip())
        self._last = "block"

    def para(self, text: str) -> None:
        if self.sec:
            self.sec.blocks.append(Block("para", text=text.strip()))
            self._last = "block"

    def cont(self, text: str, indented: bool) -> None:
        """Ligne de continuation : rattachée au dernier élément pertinent."""
        if self._last == "meta":
            self.meta(text)
            return
        if self._last == "header":
            self.header_cont(text)
            return
        b = self.sec.blocks[-1] if self.sec and self.sec.blocks else None
        if b is None:
            self.para(text)
        elif b.kind == "list":
            if indented and b.items:
                b.items[-1] = _join(b.items[-1], text)
            else:
                self.para(text)
        elif b.kind == "field":
            b.text = _join(b.text, text)
        else:
            b.text = _join(b.text, text)


# ---------------------------------------------------------------------------
# 2. LECTURE PDF (analyse par police / taille / position)
# ---------------------------------------------------------------------------

@dataclass
class _Line:
    page: int
    top: float
    bottom: float
    x0: float
    size: float
    text: str
    bold_all: bool
    bold_prefix: str
    rest: str


def _is_bold(fontname: str) -> bool:
    f = fontname.lower()
    return "bold" in f or "black" in f or "heavy" in f or f.endswith(",b")


def _pdf_lines(path: str) -> Tuple[List[_Line], Optional[str], List[float]]:
    lines: List[_Line] = []
    page_heights: List[float] = []
    with pdfplumber.open(path) as pdf:
        meta_title = (pdf.metadata or {}).get("Title")
        for pno, page in enumerate(pdf.pages):
            page_heights.append(float(page.height))
            words = page.extract_words(
                extra_attrs=["fontname", "size"], keep_blank_chars=False, x_tolerance=1.5,
            )
            words.sort(key=lambda w: (round(w["top"]), w["x0"]))
            rows: List[List[dict]] = []
            for w in words:
                if rows and abs(rows[-1][0]["top"] - w["top"]) <= 2.0:
                    rows[-1].append(w)
                else:
                    rows.append([w])
            for row in rows:
                row.sort(key=lambda w: w["x0"])
                bold_flags = [_is_bold(w["fontname"]) for w in row]
                i = 0
                prefix_words = []
                while i < len(row) and bold_flags[i]:
                    prefix_words.append(row[i]["text"])
                    i += 1
                lines.append(_Line(
                    page=pno,
                    top=min(w["top"] for w in row),
                    bottom=max(w["bottom"] for w in row),
                    x0=row[0]["x0"],
                    size=max(w["size"] for w in row),
                    text=" ".join(w["text"] for w in row),
                    bold_all=all(bold_flags),
                    bold_prefix=" ".join(prefix_words),
                    rest=" ".join(w["text"] for w in row[i:]),
                ))
    return lines, meta_title, page_heights


def _parse_pdf(path: str) -> ParsedDoc:
    lines, meta_title, heights = _pdf_lines(path)

    body = [
        ln for ln in lines
        if not (FOOTER_RE.search(ln.text) or (ln.size < 9 and ln.top > heights[ln.page] - 60))
    ]
    if not body:
        return ParsedDoc(title=meta_title or "")

    left = min(ln.x0 for ln in body)
    body_sizes = sorted(round(ln.size, 1) for ln in body)
    body_size = body_sizes[len(body_sizes) // 2]
    b = _Builder()
    prev: Optional[_Line] = None

    for ln in body:
        text = ln.text.strip()
        new_page = prev is None or ln.page != prev.page
        gap = None if new_page else ln.top - prev.bottom
        close = gap is not None and gap <= 0.6 * ln.size
        indented = ln.x0 > left + 6

        m = SECTION_BRACKET_RE.match(text)
        if m and (ln.bold_all or ln.size > body_size + 0.8):
            b.section(m.group(1), m.group(2))
        elif b.sec is None:
            if ln.size >= 15:
                b.title(text)
            elif ln.bold_all and not b.doc.etablissement and not b.doc.preamble:
                b.etab(text)
            else:
                b.pre(text, continuation=close)
        elif b._last == "header" and ln.bold_all and ln.size > body_size + 0.8:
            b.header_cont(text)
        elif ln.size < body_size - 1.0:
            b.meta(text)
        elif text[:1] in ("•", "▪", "◦", "●"):
            b.bullet(text[1:].strip())
        elif ln.bold_all and text.endswith(":"):
            b.list_heading(text)
        elif ln.bold_prefix and ln.bold_prefix.rstrip().endswith(":"):
            b.field(ln.bold_prefix, ln.rest)
        elif close or (new_page and indented):
            b.cont(text, indented=indented)
        elif new_page and b._last == "block" and _last_text_open(b):
            b.cont(text, indented=indented)
        else:
            b.para(text)
        prev = ln

    if not b.doc.title and meta_title:
        b.doc.title = meta_title
    return b.doc


def _last_text_open(b: _Builder) -> bool:
    blk = b.sec.blocks[-1] if b.sec and b.sec.blocks else None
    if blk is None:
        return False
    last = blk.items[-1] if blk.kind == "list" and blk.items else blk.text
    return bool(last) and last.rstrip()[-1:] not in ".!?»)"


# ---------------------------------------------------------------------------
# 3. LECTURE DOCX
# ---------------------------------------------------------------------------

def _iter_docx(doc) -> Iterable[Union[DocxParagraph, DocxTable]]:
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            yield DocxParagraph(child, doc)
        elif tag == "tbl":
            yield DocxTable(child, doc)


def _run_bold(run, para) -> bool:
    if run.bold is not None:
        return bool(run.bold)
    st = para.style
    while st is not None:
        if st.font is not None and st.font.bold is not None:
            return bool(st.font.bold)
        st = st.base_style
    return False


def _docx_para_info(p: DocxParagraph) -> dict:
    text = p.text.strip()
    style = (p.style.name if p.style is not None else "") or ""
    runs = [r for r in p.runs if r.text]
    bold_flags = [_run_bold(r, p) for r in runs if r.text.strip()]
    prefix = ""
    for r in runs:
        if not r.text.strip():
            prefix += r.text
            continue
        if _run_bold(r, p):
            prefix += r.text
        else:
            break
    has_numpr = p._p.pPr is not None and p._p.pPr.numPr is not None
    return {
        "text": text,
        "style": style.lower(),
        "bold_all": bool(bold_flags) and all(bold_flags),
        "any_bold": any(bold_flags),
        "bold_prefix": prefix.strip(),
        "is_list": style.lower().startswith("list") or has_numpr,
    }


def _strip_md(text: str) -> str:
    return text.replace("**", "").replace("__", "").strip()


def _parse_docx(path: str) -> ParsedDoc:
    doc = DocxDocument(path)
    b = _Builder()

    for el in _iter_docx(doc):
        if isinstance(el, DocxTable):
            for row in el.rows:
                cells: List[str] = []
                for c in row.cells:
                    t = c.text.strip()
                    if t and (not cells or cells[-1] != t):
                        cells.append(t)
                if not cells:
                    continue
                if b.sec is None:
                    b.pre(" : ".join(cells) if len(cells) == 2 else " | ".join(cells))
                elif len(cells) == 2:
                    b.field(cells[0], cells[1])
                else:
                    b.para(" | ".join(cells))
            continue

        info = _docx_para_info(el)
        raw = info["text"]
        if not raw:
            continue
        style = info["style"]
        is_heading = style.startswith("heading") or style == "title"

        md_bold = re.match(r"^\*\*(.+?)\*\*\s*(.*)$", raw)
        text = _strip_md(raw)

        m = SECTION_BRACKET_RE.match(text) or SECTION_HASH_RE.match(raw)
        if not m and is_heading:
            m = SECTION_PLAIN_RE.match(text)
        if m:
            b.section(m.group(1), _strip_md(m.group(2)))
            continue

        if b.sec is None:
            if not b.doc.title and (style == "title" or style == "heading 1" or raw.startswith("# ")):
                b.title(text.lstrip("# ").strip())
            elif (info["bold_all"] or (md_bold and not md_bold.group(2))) and not b.doc.etablissement \
                    and not b.doc.preamble:
                b.etab(text)
            else:
                b.pre(text.lstrip("#").strip())
            continue

        sec = b.sec
        looks_meta = "|" in text and ("source" in text.lower() or text.lower().startswith("établissement"))
        if (looks_meta or "meta" in style) and not sec.meta and not sec.blocks:
            b.meta(text)
        elif info["is_list"] or raw[:2] in ("• ", "▪ ", "◦ ", "● ", "- ", "* ", "– ") or raw[:1] == "•":
            b.bullet(text.lstrip("".join(BULLET_CHARS)).strip())
        elif text.endswith(":") and (is_heading or info["bold_all"] or len(text) <= 70):
            b.list_heading(text.lstrip("#").strip())
        elif md_bold and md_bold.group(1).rstrip().endswith(":"):
            b.field(md_bold.group(1), md_bold.group(2))
        elif info["bold_prefix"].rstrip().endswith(":"):
            b.field(info["bold_prefix"], text[len(info["bold_prefix"]):] if text.startswith(info["bold_prefix"]) else
                    text.split(":", 1)[1])
        elif info["bold_prefix"] and ":" in text and text.index(":") <= len(info["bold_prefix"]) + 2:
            label, value = text.split(":", 1)
            b.field(label, value)
        elif not info["any_bold"] and FIELD_RE.match(text):
            fm = FIELD_RE.match(text)
            if fm:
                b.field(fm.group(1), fm.group(2))
        elif is_heading:
            b.list_heading(text.lstrip("#").strip())
        else:
            b.para(text)

    return b.doc


# ---------------------------------------------------------------------------
# 3b. LECTURE FICHIER TEXTE BRUT (.txt)
# ---------------------------------------------------------------------------

def _parse_txt(path: str) -> ParsedDoc:
    content = Path(path).read_text(encoding="utf-8", errors="ignore")
    b = _Builder()
    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        text = _strip_md(line)
        m = SECTION_BRACKET_RE.match(text) or SECTION_HASH_RE.match(line)
        if m:
            b.section(m.group(1), _strip_md(m.group(2)))
            continue

        if b.sec is None:
            if not b.doc.title and line.startswith("# "):
                b.title(line.lstrip("# ").strip())
            else:
                b.pre(line.lstrip("#").strip())
            continue

        sec = b.sec
        looks_meta = "|" in text and ("source" in text.lower() or text.lower().startswith("établissement"))
        if looks_meta and not sec.meta and not sec.blocks:
            b.meta(text)
        elif line[:2] in ("• ", "▪ ", "◦ ", "● ", "- ", "* ", "– ") or line[:1] == "•":
            b.bullet(line.lstrip("".join(BULLET_CHARS)).strip())
        elif text.endswith(":"):
            b.list_heading(text.lstrip("#").strip())
        elif FIELD_RE.match(text):
            fm = FIELD_RE.match(text)
            if fm:
                b.field(fm.group(1), fm.group(2))
        else:
            b.para(text)

    return b.doc


def _extract_raw_text(path: Union[str, Path]) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".txt":
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        doc = DocxDocument(str(path))
        lines: List[str] = []
        for el in _iter_docx(doc):
            if isinstance(el, DocxTable):
                for row in el.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
            else:
                t = el.text.strip()
                if t:
                    lines.append(t)
        return "\n".join(lines)
    if ext == ".pdf":
        lines = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    lines.append(t)
        return "\n".join(lines)
    return ""


# ---------------------------------------------------------------------------
# 4. REFORMULATION AUTOMATIQUE VERS LA FORME GÉNÉRALE RAG
# ---------------------------------------------------------------------------

def _existing_section_ids(output_path: Union[str, Path]) -> set[str]:
    output_path = Path(output_path).resolve()
    data_dir = next(
        (parent for parent in (output_path.parent, *output_path.parents) if parent.name == "data"),
        output_path.parent,
    )
    section_ids = set()
    for pdf_path in data_dir.rglob("*.pdf"):
        if pdf_path.resolve() == output_path:
            continue
        with pdfplumber.open(pdf_path) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        section_ids.update(
            re.findall(r"\[([A-Z0-9]{2,8}-\d{3,})\]", text)
        )
    return section_ids


def _reformulate_raw_text(
    raw_text: str,
    default_title: Optional[str] = None,
    existing_ids: Optional[set[str]] = None,
    source_filename: Optional[str] = None,
) -> ParsedDoc:
    """
    Transforme un document brut quelconque (ex. extrait web, notes, docx informel)
    en un ParsedDoc STRICTEMENT conforme à la forme générale des PDF IIT / ISB :
      - Page 1 : Titre principal 21 pt, ligne établissement, synthèse, conventions et avertissement
      - Pages 2+ : Sections [CODE-xxx] avec bloc métadonnées bleuté, champs en gras et listes à puces
    """
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    filtered: List[str] = []
    for ln in lines:
        # Ignore web scraping timestamps (ex: "11/27/26, 8:24 PM Extract information...")
        if re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}", ln):
            continue
        # Ignore standalone short name lines like "isb" or "iit" at top
        if ln.lower() in ("isb", "iit") and len(ln) <= 4 and not filtered:
            continue
        filtered.append(ln)

    # 1. Détection de l'établissement
    institution_context = "\n".join(
        [default_title or "", source_filename or "", "\n".join(filtered[:10])]
    )
    is_isb = bool(
        re.search(
            r"\bISB\b|international\s+school\s+of\s+business|isb\.tn",
            institution_context,
            re.IGNORECASE,
        )
    )
    if is_isb:
        code_prefix = "ISB"
        etab_line = "ISB (International School of Business), Sfax, Tunisie"
        source_url = "https://isb.tn"
        contact_info = "info@isb.ens.tn, (+216) 74 248 222"
        doc_commun = "01_ISB_General_Admission_Reglement.pdf"
        default_doc_title = "ISB — International School of Business : Formations et Admissions"
    else:
        code_prefix = "IIT"
        etab_line = "IIT (Institut International de Technologie), Sfax, Tunisie"
        source_url = "https://iit.tn"
        contact_info = "info@iit.tn, (+216) 70 28 26 00"
        doc_commun = "01_IIT_General_Admission_Reglement.pdf"
        default_doc_title = "IIT — Formations et Admissions"

    doc_title = default_title or default_doc_title
    today_str = _dt.date.today().isoformat()

    # 2. Mots-clés déclencheurs de sections majeures
    section_triggers = [
        ("présentation", "Présentation générale et accréditations", "Présentation", "Global"),
        ("programme", "Offre de formation et programmes", "Formations", "Licence & Master"),
        ("formation", "Offre de formation et spécialités", "Formations", "Global"),
        ("admission", "Conditions d'admission et sélection", "Admission", "Global"),
        ("débouché", "Débouchés professionnels et métiers", "Formations", "Global"),
        ("plan d'étude", "Plan d'études et organisation", "Plan d'études", "Global"),
        ("contact", "Contacts et informations pratiques", "Présentation", "Global"),
    ]

    raw_sections: List[Tuple[str, str, str, List[str]]] = []
    current_title: Optional[str] = None
    current_cat = "Présentation"
    current_niv = "Global"
    current_lines: List[str] = []
    intro_lines: List[str] = []

    for ln in filtered:
        clean = _strip_md(ln).strip()
        lower = clean.lower()
        matched = None

        if ln.startswith(("#", "##", "###")):
            matched = (re.sub(r"^#+\s*", "", clean), "Formations", "Global")
        elif len(clean) < 60 and (clean.endswith(":") or clean.isupper() or any(t[0] in lower for t in section_triggers)):
            for trig_key, trig_title, trig_cat, trig_niv in section_triggers:
                if trig_key in lower:
                    matched = (trig_title, trig_cat, trig_niv)
                    break
            if not matched and (clean.endswith(":") or len(clean) < 40):
                matched = (clean.rstrip(":"), "Formations", "Global")

        if matched:
            if current_title:
                raw_sections.append((current_title, current_cat, current_niv, list(current_lines)))
                current_lines = []
            else:
                if current_lines:
                    intro_lines.extend(current_lines)
                    current_lines = []
            current_title, current_cat, current_niv = matched
        else:
            current_lines.append(ln)

    if current_title and current_lines:
        raw_sections.append((current_title, current_cat, current_niv, list(current_lines)))
    elif not current_title and current_lines:
        raw_sections.append(("Présentation générale et formations", "Formations", "Global", current_lines))

    if intro_lines and raw_sections:
        first_title, first_cat, first_niv, first_lines = raw_sections[0]
        raw_sections[0] = (first_title, first_cat, first_niv, intro_lines + first_lines)

    # 3. Création des Sections RAG avec [CODE-xxx]
    sections: List[Section] = []
    used_ids = existing_ids or set()
    existing_numbers = [
        int(match.group(2))
        for section_id in used_ids
        if (match := _SECTION_ID_PARSE_RE.match(section_id))
        and match.group(1) == code_prefix
    ]
    sec_num = max(existing_numbers, default=0) + 1
    for title, cat, niv, sec_lines in raw_sections:
        sec_id = _norm_section_id(f"{code_prefix}-{sec_num:03d}")
        sec_num += 1
        meta_str = (
            f"Établissement : {etab_line} | Catégorie : {cat} | "
            f"Niveau : {niv} | Source : {source_url} | Date de collecte : {today_str}"
        )
        sec = Section(id=sec_id, title=title, meta=meta_str)

        for l in sec_lines:
            cl = _strip_md(l)
            fm = FIELD_RE.match(cl)
            if fm and len(fm.group(1)) <= 40:
                sec.blocks.append(Block("field", label=fm.group(1).strip(), text=fm.group(2).strip()))
            elif cl.startswith(BULLET_CHARS) or (
                len(cl) < 140
                and (
                    cl.startswith("Licence")
                    or cl.startswith("Master")
                    or cl.startswith("MBA")
                    or cl.startswith("Échanges")
                    or cl.startswith("Ingénieur")
                )
            ):
                b = sec.blocks[-1] if sec.blocks else None
                if b is None or b.kind != "list":
                    b = Block("list")
                    sec.blocks.append(b)
                b.items.append(cl.lstrip("".join(BULLET_CHARS)).strip())
            else:
                sec.blocks.append(Block("para", text=cl))

        sections.append(sec)

    doc = ParsedDoc(title=doc_title, etablissement=etab_line, sections=sections)
    doc.preamble = _generate_preamble(doc, today_str, doc_commun, contact_info)
    return doc


# ---------------------------------------------------------------------------
# 5. PRÉAMBULE (page 1) — repris du source ou généré
# ---------------------------------------------------------------------------

def _field_value(sections: List[Section], label: str) -> Optional[str]:
    for s in sections:
        for blk in s.blocks:
            if blk.kind == "field" and blk.label.lower().startswith(label.lower()):
                return blk.text.strip()
    return None


def _meta_value(sections: List[Section], key: str) -> Optional[str]:
    rx = re.compile(rf"{re.escape(key)}\s*:\s*([^|]+)", re.IGNORECASE)
    for s in sections:
        m = rx.search(s.meta)
        if m:
            return m.group(1).strip()
    return None


def _detect_date(parsed: ParsedDoc) -> str:
    for s in parsed.sections:
        m = DATE_META_RE.search(s.meta)
        if m:
            return m.group(1)
    for p in parsed.preamble:
        m = DATE_ANY_RE.search(p)
        if m:
            return m.group(1)
    return _dt.date.today().isoformat()


def _generate_preamble(parsed: ParsedDoc, date: str, doc_commun: str, contact_officiel: str) -> List[str]:
    secs = parsed.sections
    paras: List[str] = []
    if secs:
        niveau = _meta_value(secs, "Niveau")
        titles = " et ".join(s.title for s in secs)
        paras.append(f"{titles} (niveau : {niveau.lower()})." if niveau else f"{titles}.")
        ids = sorted(s.id for s in secs)
        if len(ids) == 1:
            summary = f"1 section(s), identifiant {ids[0]}."
        else:
            summary = (f"{len(ids)} section(s), identifiants de {ids[0]} à {ids[-1]} "
                       f"(non nécessairement consécutifs).")
        summary += f" Données extraites du site officiel le {date}."
        contact = _field_value(secs, "Contact")
        if contact:
            summary += f" Contact : {contact.rstrip('.')}."
        summary += " " + DEFAULT_FORMAT_LINE
        paras.append(summary)
    paras.append(DEFAULT_CONVENTIONS.format(doc_commun=doc_commun))
    paras.append(DEFAULT_DISCLAIMER.format(contact_officiel=contact_officiel))
    return paras


# ---------------------------------------------------------------------------
# 6. POLICES
# ---------------------------------------------------------------------------

_FONTS_READY: Optional[Tuple[str, str]] = None


def _register_fonts(fonts_dir: Optional[str] = None) -> Tuple[str, str]:
    global _FONTS_READY
    if _FONTS_READY:
        return _FONTS_READY

    pairs = [
        ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
        ("arial.ttf", "arialbd.ttf"),
        ("Arial.ttf", "Arial Bold.ttf"),
    ]
    dirs = [
        fonts_dir,
        str(Path(__file__).resolve().parent / "fonts"),
        "/usr/share/fonts/truetype/liberation",
        "/usr/share/fonts/truetype/liberation2",
        "/usr/share/fonts/liberation-sans",
        "/usr/share/fonts/liberation",
        "/usr/share/fonts/truetype/msttcorefonts",
        "C:/Windows/Fonts",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"),
        "/Library/Fonts",
        "/System/Library/Fonts/Supplemental",
    ]
    for reg, bold in pairs:
        for d in dirs:
            if not d:
                continue
            r, bd = Path(d) / reg, Path(d) / bold
            if r.is_file() and bd.is_file():
                try:
                    pdfmetrics.registerFont(TTFont(FONT_REGULAR, str(r)))
                    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(bd)))
                    pdfmetrics.registerFontFamily(
                        FONT_REGULAR, normal=FONT_REGULAR, bold=FONT_BOLD,
                        italic=FONT_REGULAR, boldItalic=FONT_BOLD,
                    )
                    _FONTS_READY = (FONT_REGULAR, FONT_BOLD)
                    return _FONTS_READY
                except Exception:
                    continue

    warnings.warn("Liberation Sans / Arial introuvable : repli sur Helvetica (rendu moins fidèle).")
    _FONTS_READY = ("Helvetica", "Helvetica-Bold")
    return _FONTS_READY


# ---------------------------------------------------------------------------
# 7. RENDU PDF (template IIT / ISB)
# ---------------------------------------------------------------------------

def _styles(regular: str, bold: str) -> dict:
    return {
        "doc_title": ParagraphStyle("doc_title", fontName=bold, fontSize=21, leading=25,
                                    textColor=COLOR_TITLE, spaceAfter=20.6),
        "etab": ParagraphStyle("etab", fontName=bold, fontSize=10.5, leading=14.5,
                               textColor=COLOR_TEXT, spaceAfter=3.9),
        "pre": ParagraphStyle("pre", fontName=regular, fontSize=10.5, leading=14.5,
                              textColor=COLOR_TEXT, spaceAfter=3.9),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=11.5, leading=14,
                             textColor=COLOR_TITLE, spaceAfter=5.5),
        "meta": ParagraphStyle("meta", fontName=regular, fontSize=8.3, leading=11.5,
                               textColor=COLOR_META_TEXT),
        "body": ParagraphStyle("body", fontName=regular, fontSize=10, leading=13.8,
                               textColor=COLOR_TEXT, spaceAfter=4),
        "list_head": ParagraphStyle("list_head", fontName=bold, fontSize=10, leading=13.8,
                                    textColor=COLOR_TEXT, spaceAfter=4, keepWithNext=1),
        "bullet": ParagraphStyle("bullet", fontName=regular, fontSize=10, leading=13.8,
                                 textColor=COLOR_TEXT, leftIndent=14.2, bulletIndent=7.9,
                                 bulletFontName=regular, bulletFontSize=10, spaceAfter=2.3),
    }


def _p(text: str, style: ParagraphStyle, **kw) -> Paragraph:
    return Paragraph(escape(text), style, **kw)


def _meta_box(text: str, st: dict) -> Table:
    t = Table([[_p(text, st["meta"])]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), COLOR_META_BG),
        ("LINEBEFORE", (0, 0), (0, -1), 2, COLOR_META_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 7.7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3.9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    t.spaceBefore = 0
    t.spaceAfter = 4
    return t


def _section_flowables(sec: Section, st: dict) -> list:
    header = [_p(f"[{_norm_section_id(sec.id)}] {sec.title}".strip(), st["h2"])]
    if sec.meta:
        header.append(_meta_box(sec.meta, st))
    flow: list = [KeepTogether(header)]
    for blk in sec.blocks:
        if blk.kind == "field":
            flow.append(Paragraph(f"<b>{escape(blk.label)} :</b> {escape(blk.text)}", st["body"]))
        elif blk.kind == "list":
            if blk.label:
                flow.append(_p(blk.label, st["list_head"]))
            for it in blk.items:
                flow.append(_p(it, st["bullet"], bulletText="•"))
            if blk.items:
                flow.append(Spacer(1, 2.2))
        else:
            flow.append(_p(blk.text, st["body"]))
    return flow


def _numbered_canvas(footer_prefix: str, date: str, regular: str):
    """Canvas en deux passes pour écrire « page X / N »."""

    class _NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self.saveState()
                self.setFont(regular, 8)
                self.setFillColor(COLOR_FOOTER)
                self.drawCentredString(
                    PAGE_W / 2, 22.8,
                    f"{footer_prefix} — collecte {date} — page {self._pageNumber} / {total}",
                )
                self.restoreState()
                super().showPage()
            super().save()

    return _NumberedCanvas


# ---------------------------------------------------------------------------
# 8. FONCTION PRINCIPALE DE CONVERSION
# ---------------------------------------------------------------------------

def read_source(path: Union[str, Path]) -> ParsedDoc:
    """Lit un .docx, .pdf ou .txt et renvoie sa structure IIT."""
    ext = Path(path).suffix.lower()
    if ext == ".docx":
        return _parse_docx(str(path))
    if ext == ".pdf":
        return _parse_pdf(str(path))
    if ext == ".txt":
        return _parse_txt(str(path))
    raise ValueError(f"Format non supporté : {ext} (attendu : .docx, .pdf ou .txt)")


def docx_or_pdf_to_iit_pdf(
    input_path: Union[str, Path],
    output_path: Union[str, Path],
    doc_title: Optional[str] = None,
    *,
    date_collecte: Optional[str] = None,
    prefixe: Optional[str] = None,
    etablissement: Optional[str] = None,
    regenerer_preambule: bool = False,
    doc_commun: str = "01_IIT_General_Admission_Reglement.pdf",
    contact_officiel: str = "info@iit.tn, (+216) 70 28 26 00",
    fonts_dir: Optional[str] = None,
    existing_ids: Optional[set[str]] = None,
    source_filename: Optional[str] = None,
) -> str:
    """
    Convertit un .docx, .pdf ou .txt en PDF au format RAG IIT / ISB.
    Si le fichier source n'a pas encore de structure RAG ([IIT-xxx]),
    il est automatiquement reformulé vers la forme générale standard.
    """
    parsed = read_source(input_path)

    # Si le document n'a aucune section structurée [IIT-xxx] / [ISB-xxx],
    # on applique la reformulation automatique vers la forme générale standard !
    if not parsed.sections:
        raw_text = _extract_raw_text(input_path)
        if existing_ids is None:
            existing_ids = _existing_section_ids(output_path)
        parsed = _reformulate_raw_text(
            raw_text,
            default_title=doc_title,
            existing_ids=existing_ids,
            source_filename=source_filename,
        )

    output_path = Path(output_path).with_suffix(".pdf")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    date = date_collecte or _detect_date(parsed)
    title = doc_title or parsed.title or Path(input_path).stem.replace("_", " ")
    prefix = prefixe or output_path.stem.replace("_", " ")
    etab = etablissement or parsed.etablissement or _meta_value(parsed.sections, "Établissement") or ""

    preamble = parsed.preamble
    if regenerer_preambule or not preamble:
        preamble = _generate_preamble(parsed, date, doc_commun, contact_officiel)

    regular, bold = _register_fonts(fonts_dir)
    st = _styles(regular, bold)

    # ---- page 1 : Présentation & Préambule ----
    story: list = [_p(title, st["doc_title"])]
    if etab:
        story.append(_p(etab, st["etab"]))
    story.extend(_p(p, st["pre"]) for p in preamble if p.strip())

    # ---- pages suivantes : une section par page ----
    for sec in parsed.sections:
        story.append(PageBreak())
        story.extend(_section_flowables(sec, st))

    doc = SimpleDocTemplate(
        str(output_path), pagesize=A4,
        leftMargin=MARGIN - FRAME_PAD, rightMargin=MARGIN - FRAME_PAD,
        topMargin=MARGIN - FRAME_PAD - TOP_ADJUST, bottomMargin=BOTTOM_LIMIT - FRAME_PAD,
        title=title, author="SmartCampus", subject="", creator="IIT/ISB Converter", producer="",
    )
    doc.build(story, canvasmaker=_numbered_canvas(prefix, date, regular))
    return str(output_path.resolve())


def _default_document_title(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"-[0-9a-fA-F]{12}$", "", stem)
    stem = re.sub(r"^\d+_", "", stem)
    parts = stem.split("_")
    if len(parts) > 1 and parts[0].upper() in {"IIT", "ISB", "2I2S"}:
        institution = parts.pop(0).upper()
        parts = [
            {"Preparatoire": "Préparatoire", "Genie": "Génie"}.get(part, part)
            for part in parts
        ]
        if parts and parts[-1].isupper() and len(parts[-1]) <= 4:
            parts[-1] = f"({parts[-1]})"
        return f"{institution} — {' '.join(parts)}"
    return stem.replace("_", " ")


def convert_and_standardize_file(
    filename: str,
    content: bytes,
    target_pdf_path: Path,
    doc_title: Optional[str] = None,
) -> bytes:
    """
    Point d'entrée du backend :
    Prend n'importe quel fichier (.docx, .pdf, .txt), le reformule si nécessaire
    vers la forme générale des PDF IIT/ISB, le sauvegarde à target_pdf_path
    et renvoie le contenu binaire du PDF produit.
    """
    suffix = Path(filename).suffix.lower()
    target_pdf_path = target_pdf_path.with_suffix(".pdf")
    target_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_in:
        tmp_in_path = Path(tmp_in.name)
        tmp_in.write(content)

    try:
        docx_or_pdf_to_iit_pdf(
            input_path=tmp_in_path,
            output_path=target_pdf_path,
            doc_title=doc_title or _default_document_title(filename),
            existing_ids=_existing_section_ids(target_pdf_path),
            source_filename=filename,
        )
        return target_pdf_path.read_bytes()
    finally:
        if tmp_in_path.exists():
            tmp_in_path.unlink()


# ---------------------------------------------------------------------------
# 9. CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="DOCX/PDF → PDF au format RAG IIT / ISB")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--title")
    ap.add_argument("--date", dest="date_collecte")
    ap.add_argument("--prefixe")
    ap.add_argument("--regenerer-preambule", action="store_true")
    ap.add_argument("--fonts-dir")
    a = ap.parse_args()
    print(docx_or_pdf_to_iit_pdf(
        a.input, a.output, a.title, date_collecte=a.date_collecte, prefixe=a.prefixe,
        regenerer_preambule=a.regenerer_preambule, fonts_dir=a.fonts_dir,
    ))
