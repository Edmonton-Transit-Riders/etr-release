#!/usr/bin/env python3
"""Refuse a firmware build that would lose settings saved on trackers in the field.

A tracker keeps its routes, layout, colours, update channel and so on in flash
(NVS). An update never erases that area, but ESPHome finds each value again by a
key derived from the entity, so the new firmware must ask for the same keys:

  * an entity is keyed by its object_id: its `name` snake-cased, or its `id`
    when it has no name. Renaming either one (whichever applies) orphans the
    saved value, and the tracker silently falls back to the default.
  * a select saves the INDEX of its option, not the text. Reordering or
    removing options makes every tracker read a different choice; only
    appending new options at the end is safe.
  * a restore global is keyed by its id and read back as raw bytes of its type.

So against every release in releases/ (any of them can still be on a tracker),
each saved setting must still exist and still be saved, keep its domain, keep
its global type, and keep its select options as a prefix of the new list.
Adding settings is always fine.

usage: settings_compat.py <firmware repo> <yaml path in repo> <old sha>[=label]...
The candidate is the repo's HEAD (release.sh insists the repo is clean).
Exit 1 with a list of breaks; set SETTINGS_BREAK_OK=<reason> to override.
"""
import os
import re
import subprocess
import sys

import yaml

# Domains whose entities can save state, and how each marks "saved".
ENTITY_DOMAINS = ("select", "switch", "text", "number", "light", "fan", "climate", "cover", "lock", "datetime")


class Tagged:
    def __init__(self, tag, value):
        self.tag, self.value = tag, value

    def __repr__(self):
        return f"{self.tag} {self.value}"


class Loader(yaml.SafeLoader):
    pass


def _tagged(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return Tagged("!" + suffix, value)


Loader.add_multi_constructor("!", _tagged)


def git_show(repo, sha, path):
    r = subprocess.run(["git", "-C", repo, "show", f"{sha}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def load(repo, sha, path, depth=0):
    """The YAML at sha:path with its packages (!include) merged in, the way
    ESPHome merges them: lists concatenate, and an item whose id is
    `!extend x` patches the item with id x."""
    text = git_show(repo, sha, path)
    if text is None:
        return None
    doc = yaml.load(text, Loader=Loader) or {}
    merged = {}
    pkgs = doc.pop("packages", None) or {}
    for pkg in (pkgs.values() if isinstance(pkgs, dict) else pkgs):
        if isinstance(pkg, Tagged) and pkg.tag == "!include" and depth < 5:
            sub = os.path.normpath(os.path.join(os.path.dirname(path), pkg.value))
            inner = load(repo, sha, sub, depth + 1)
            if inner is None:
                raise SystemExit(f"settings_compat: {sha[:7]}:{path} includes {sub}, which is missing")
            merge(merged, inner)
        # remote (github://) packages are upstream's; ETR builds vendor everything.
    merge(merged, doc)
    return merged


def merge(base, extra):
    for key, value in extra.items():
        if isinstance(value, list) and isinstance(base.get(key), list):
            for item in value:
                ext = isinstance(item, dict) and isinstance(item.get("id"), Tagged) and item["id"].tag == "!extend"
                if ext:
                    target = next((b for b in base[key] if isinstance(b, dict) and b.get("id") == item["id"].value), None)
                    if target is not None:
                        target.update({k: v for k, v in item.items() if k != "id"})
                        continue
                base[key].append(item)
        else:
            base[key] = value


def object_id(item):
    name = item.get("name")
    if isinstance(name, str) and name:
        # ESPHome: lower-case, spaces to underscores, drop anything else.
        return re.sub(r"[^a-z0-9_-]", "", name.lower().replace(" ", "_"))
    return str(item.get("id"))


def saved(item, domain):
    if domain == "select" or domain == "text" or domain == "number":
        return item.get("restore_value") is True
    mode = str(item.get("restore_mode", ""))
    return mode.startswith("RESTORE") or (domain == "switch" and item.get("restore_state") is True)


def settings(doc):
    """{(domain, key): description} for every value a tracker keeps in flash."""
    out = {}
    for domain in ENTITY_DOMAINS:
        for item in doc.get(domain) or []:
            if isinstance(item, dict) and saved(item, domain):
                out[(domain, object_id(item))] = {"id": item.get("id"), "options": item.get("options")}
    for g in doc.get("globals") or []:
        if isinstance(g, dict) and g.get("restore_value") is True:
            out[("globals", str(g.get("id")))] = {"id": g.get("id"), "type": g.get("type")}
    return out


def compare(old, new):
    breaks = []
    for key, was in sorted(old.items()):
        domain, oid = key
        now = new.get(key)
        if now is None:
            same_id = [k for k, v in new.items() if v["id"] == was["id"] and k[0] == domain]
            hint = f" (id {was['id']} is now saved as {same_id[0][1]}: renamed)" if same_id else ""
            breaks.append(f"{domain} {oid}: no longer saved under this key{hint}")
            continue
        if domain == "globals" and was["type"] != now["type"]:
            breaks.append(f"globals {oid}: type {was['type']} -> {now['type']}")
        if was["options"] is not None:
            o, n = list(was["options"]), list(now["options"] or [])
            if n[: len(o)] != o:
                breaks.append(f"select {oid}: options {o} -> {n} (saved as a position; only appending at the end is safe)")
    return breaks


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    repo, path, refs = sys.argv[1], sys.argv[2], sys.argv[3:]
    new = settings(load(repo, "HEAD", path))
    print(f"== settings compatibility: {path} at HEAD saves {len(new)} settings")
    failed = False
    for ref in refs:
        sha, _, label = ref.partition("=")
        if subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True).returncode:
            print(f"   {label or sha}: commit {sha} is not in {repo}, cannot check")
            failed = True
            continue
        old_doc = load(repo, sha, path)
        if old_doc is None:
            print(f"   {label or sha[:7]}: {path} did not exist there, nothing to keep")
            continue
        breaks = compare(settings(old_doc), new)
        if breaks:
            failed = True
            print(f"   {label or sha[:7]}: {len(breaks)} saved setting(s) would be LOST on update:")
            for b in breaks:
                print(f"     - {b}")
        else:
            print(f"   {label or sha[:7]}: ok")
    if failed:
        reason = os.environ.get("SETTINGS_BREAK_OK", "").strip()
        if reason:
            print(f"   OVERRIDDEN (SETTINGS_BREAK_OK): {reason}")
            return 0
        print("Trackers updating from those releases would silently reset the settings above.\n"
              "Keep the old name/id/option order, or set SETTINGS_BREAK_OK='<why>' and say so in NOTES.md.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
