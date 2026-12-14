"""高可读性多格式研报输出包（Terminal Rich / Markdown / Interactive HTML）。"""

from .html_report import render_comparison_html, render_html_report
from .markdown_report import render_comparison_markdown, render_markdown_report
from .terminal import print_comparison_dashboard, print_health_table, print_terminal_dashboard

__all__ = [
    "print_terminal_dashboard",
    "print_comparison_dashboard",
    "print_health_table",
    "render_markdown_report",
    "render_comparison_markdown",
    "render_html_report",
    "render_comparison_html",
]
