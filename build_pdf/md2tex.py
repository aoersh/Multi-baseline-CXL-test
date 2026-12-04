#!/usr/bin/env python3
"""Convert PAPER_DRAFT.md to a compilable LaTeX file.

Structure-aware rather than line-smart:
- paragraphs are accumulated until a blank line, so inline markup that
  spans a line break (bold, links) closes correctly
- figures are matched on the whole text first, so a caption spanning
  four lines and ending in ](path.svg) is one unit
- everything inside `code` gets the full LaTeX escape set (the underscore
  in --idle_latency was the first compile failure)
"""
import re
from pathlib import Path
import cairosvg

ROOT = Path(__file__).resolve().parent.parent
DRAFT = ROOT / 'planA-20261113' / 'PAPER_DRAFT.md'
FIGDIR = ROOT / 'planA-20261113' / 'figures'
OUTDIR = Path(__file__).resolve().parent
TEXOUT = OUTDIR / 'paper.tex'
PDFFIG = OUTDIR / 'figures'
PDFFIG.mkdir(exist_ok=True)


def escape(s):
    s = s.replace('\\', r'\textbackslash{}')
    for c in ('&', '%', '$', '#', '_', '{', '}'):
        s = s.replace(c, '\\' + c)
    s = s.replace('~', r'\textasciitilde{}').replace('^', r'\^{}')
    s = s.replace('—', '---').replace('–', '--').replace('§', r'\S')
    s = s.replace('×', r'$\times$').replace('≤', r'$\le$').replace('≥', r'$\ge$')
    s = s.replace('±', r'$\pm$').replace('→', r'$\rightarrow$').replace('≈', r'$\approx$')
    s = s.replace('μ', r'$\mu$').replace('·', r'$\cdot$')
    # Unicode math chars that pdflatex cannot handle in text mode
    s = s.replace('−', '-')     # U+2212 MINUS SIGN
    s = s.replace('⁴', r'$^{4}$')  # U+2074 superscript four
    s = s.replace('¹', r'$^{1}$').replace('²', r'$^{2}$').replace('³', r'$^{3}$')
    s = s.replace('⁰', r'$^{0}$')
    s = s.replace('⁵', r'$^{5}$').replace('⁶', r'$^{6}$')
    s = s.replace('⁷', r'$^{7}$').replace('⁸', r'$^{8}$').replace('⁹', r'$^{9}$')
    s = s.replace('×', r'$\times$').replace('μ', r'$\mu$')
    s = s.replace('’', "'").replace('‘', '`')
    s = s.replace('“', "``").replace('”', "''")
    return s


def esc_code(s):
    for c in ('\\', '&', '%', '$', '#', '_', '{', '}'):
        s = s.replace(c, '\\' + c) if c == '\\' or True else None
    s = s.replace('\\', r'\textbackslash{}') if '\\' in s and False else s
    # do backslash last to avoid double-escaping the escapes just added
    return s


def code_span(inner):
    out = inner.replace('\\', '\x00')
    for c in ('&', '%', '$', '#', '_', '{', '}'):
        out = out.replace(c, '\\' + c)
    out = out.replace('\x00', r'\textbackslash{}')
    return r'\texttt{' + out + '}'


def inline(s):
    parts = re.split(r'(`[^`]+`)', s)
    out = []
    for p in parts:
        if p.startswith('`') and p.endswith('`') and len(p) > 2:
            out.append(code_span(p[1:-1]))
        else:
            p = escape(p)
            p = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', p, flags=re.S)
            p = re.sub(r'(?<!\*)\*([^*]+?)\*(?!\*)', r'\\textit{\1}', p)
            out.append(p)
    return ''.join(out)


def svg_to_pdf(svg_path: Path) -> Path:
    pdf_path = PDFFIG / (svg_path.stem + '.pdf')
    if not pdf_path.exists() or svg_path.stat().st_mtime > pdf_path.stat().st_mtime:
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_path))
    return pdf_path


def convert_table(lines):
    rows = []
    for l in lines:
        rows.append([c.strip() for c in l.strip().strip('|').split('|')])
    if len(rows) < 2:
        return ''
    ncols = max(len(r) for r in rows)
    sep = rows[1]
    aligns = []
    for c in sep:
        c = c.strip()
        aligns.append('c' if (c.startswith(':') and c.endswith(':'))
                      else 'r' if c.endswith(':') else 'l')
    while len(aligns) < ncols:
        aligns.append('l')
    tex = ['\\begin{center}', '\\small',
           '\\setlength{\\tabcolsep}{4pt}',
           f'\\begin{{tabular}}{{{"".join(aligns[:ncols])}}}', '\\toprule']
    for i, row in enumerate(rows):
        if i == 1:
            tex.append('\\midrule')
            continue
        cells = [inline(c) for c in row] + [''] * (ncols - len(row))
        tex.append(' & '.join(cells[:ncols]) + r' \\')
    tex += ['\\bottomrule', '\\end{tabular}', '\\end{center}']
    return '\n'.join(tex)


def main():
    text = DRAFT.read_text(encoding='utf-8')

    # join every multi-line figure into one logical line
    def join_fig(m):
        cap = ' '.join(m.group(1).split())
        return f'![{cap}]({m.group(2)})'
    text = re.sub(r'!\[(.*?)\]\(([^)]+?\.svg)\)', join_fig, text, flags=re.S)

    lines = text.splitlines()
    out, i = [], 0
    para = []          # paragraph accumulator
    code_open = False
    code_buf = []
    list_kind = None   # None | 'ul' | 'ol'

    def flush_para():
        nonlocal para
        if para:
            out.append(inline(' '.join(para)))
            para = []

    def flush_list():
        nonlocal list_kind
        if list_kind:
            out.append(r'\end{itemize}' if list_kind == 'ul' else r'\end{enumerate}')
            list_kind = None

    while i < len(lines):
        line = lines[i]

        if line.strip().startswith('```'):
            flush_para(); flush_list()
            if not code_open:
                code_open, code_buf = True, []
            else:
                code_open = False
                out.append(r'\begin{verbatim}')
                out.extend(code_buf)
                out.append(r'\end{verbatim}')
            i += 1
            continue
        if code_open:
            code_buf.append(line)
            i += 1
            continue

        if line.strip() in ('---', '***', '___'):
            flush_para(); flush_list()
            out.append(r'\medskip\noindent\rule{\linewidth}{0.4pt}\medskip')
            i += 1
            continue

        m = re.match(r'^(#{1,4})\s+(.*)', line)
        if m:
            flush_para(); flush_list()
            level = len(m.group(1))
            cmd = {1: r'\section*', 2: r'\section', 3: r'\subsection',
                   4: r'\subsubsection'}[min(level, 4)]
            out.append(f'{cmd}{{{inline(m.group(2))}}}')
            i += 1
            continue

        m = re.match(r'^!\[(.+)\]\((.+\.svg)\)$', line.strip())
        if m:
            flush_para(); flush_list()
            cap = re.sub(r'^Figure \d+:\s*', '', m.group(1))
            svg_abs = FIGDIR / Path(m.group(2)).name
            if svg_abs.exists():
                rel = svg_to_pdf(svg_abs).relative_to(OUTDIR)
                out += [r'\begin{figure}[htbp]', r'\centering',
                        f'\\includegraphics[width=0.95\\linewidth]{{{rel}}}',
                        f'\\caption{{{inline(cap)}}}', r'\end{figure}']
            i += 1
            continue

        if line.lstrip().startswith('|'):
            flush_para(); flush_list()
            tbl = []
            while i < len(lines) and lines[i].lstrip().startswith('|'):
                tbl.append(lines[i])
                i += 1
            out.append(convert_table(tbl))
            continue

        m = re.match(r'^\s*[-*] (.*)', line)
        if m:
            flush_para()
            if list_kind != 'ul':
                flush_list(); list_kind = 'ul'
                out.append(r'\begin{itemize}')
            out.append(r'\item ' + inline(m.group(1)))
            i += 1
            continue

        m = re.match(r'^\s*\d+\. (.*)', line)
        if m:
            flush_para()
            if list_kind != 'ol':
                flush_list(); list_kind = 'ol'
                out.append(r'\begin{enumerate}')
            out.append(r'\item ' + inline(m.group(1)))
            i += 1
            continue

        if not line.strip():
            flush_para(); flush_list()
            out.append('')
            i += 1
            continue

        # indented continuation of a list item or a plain paragraph line
        flush_list()
        para.append(line.strip())
        i += 1

    flush_para(); flush_list()

    preamble = r"""\documentclass[11pt,a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{geometry}
\geometry{margin=25mm}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{setspace}
\usepackage{caption}
\usepackage{xcolor}
\usepackage{hyperref}
\usepackage{textcomp}
\hypersetup{colorlinks=true,linkcolor=black,urlcolor=blue}
\setlength{\parskip}{4pt}
\setlength{\parindent}{0pt}
\begin{document}
"""
    TEXOUT.write_text(preamble + '\n'.join(out) + '\n' + r'\end{document}',
                      encoding='utf-8')
    print(f'wrote {TEXOUT}')


if __name__ == '__main__':
    main()
