"""Redact before clipping, grouping for display or serializing outbound text."""
import re

RULES = [
    r'\b[a-z][\w+.-]*://[^\s/@]+@[^\s]+',
    r'''(?i:\b(?:authorization|proxy-authorization|cookie|set-cookie)["']?\s*[:=]\s*[^\r\n]+)''',
    r'''\b(?:[\w-]*api[-_ ]?key|[\w-]*token|[\w-]*password|passwd|pwd|[\w-]*secret|request[-_]?id|trace[-_]?id|user[-_]?id|session[-_]?id|email|phone|ssn)\b["']?\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,;}]+)''',
    r'\b(?:bearer|basic)\s+[^\s,]+',
    r'\b(?:sk-|gh[pousr]_|github_pat_|AKIA|AIza|eyJ)[a-z0-9._-]{6,}',
    r'(?<![\w.+-])[\w.+-]+@[\w.-]+',
    r'\b(?:\d{1,3}\.){3}\d{1,3}\b',
    r'(?<!\w)\+?\d[\d ()-]{7,}\d\b',
]
SENSITIVE = re.compile('|'.join(RULES), re.I)


def redact(text):
    return SENSITIVE.sub('[redacted]', text.replace('\\"', '"'))
