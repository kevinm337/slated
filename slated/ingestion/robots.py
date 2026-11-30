"""robots.txt rules, including the * and $ wildcards that urllib.robotparser ignores.

A page is allowed only if both this matcher (RFC 9309) and urllib.robotparser allow it.
"""

import re
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser


def _groups(text):
    groups, agents, rules = [], [], []
    for line in text.splitlines():
        field, _, value = line.partition("#")[0].partition(":")
        field, value = field.strip().lower(), value.strip()
        if field == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif field in ("allow", "disallow") and agents:
            rules.append((field == "allow", value))
    if agents:
        groups.append((agents, rules))
    return groups


def _matches(pattern, path):
    anchored = pattern.endswith("$")
    body = ".*".join(re.escape(p) for p in pattern.rstrip("$").split("*"))
    return re.match(body + ("$" if anchored else ""), path) is not None


def allowed(text, user_agent, url):
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    if not parser.can_fetch(user_agent, url):
        return False
    parts = urlsplit(url)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    product = user_agent.split("/")[0].lower()
    groups = _groups(text)
    named = [rules for agents, rules in groups if product in agents]
    chosen = named or [rules for agents, rules in groups if "*" in agents]
    best = (0, True)  # longest matching rule wins; on a tie, allow wins
    for is_allow, pattern in (rule for rules in chosen for rule in rules):
        if pattern and _matches(pattern, path):
            best = max(best, (len(pattern), is_allow))
    return best[1]
