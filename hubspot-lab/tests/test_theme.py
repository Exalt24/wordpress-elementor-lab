# LIFESPAN: permanent
"""Offline checks for the HubSpot theme in hubspot-lab/enquiry-theme, standard library only.

Three of these checks exist because the live upload refused a file or rendered nothing, and none of the three was visible from the
files alone: a field called `label` ("field name cannot be 'label'"), a field of type `textarea` ("'unknown' is not a valid field type")
and a partial that pointed at ../modules/ from the wrong folder (the header and footer silently rendered empty). They now fail here first.

    python hubspot-lab/tests/test_theme.py            run the checks on the theme, then break a copy of it 10 ways: each break must be caught
"""
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "enquiry-theme"

# Field types HubSpot accepted in the uploads of this theme. `textarea` is not one of them (the upload said 'unknown').
FIELD_TYPES = {"text", "richtext", "number", "boolean", "choice", "color", "link", "image", "form", "group", "font", "icon", "date", "url", "cta", "menu", "blog", "email", "hubdbtable", "tag", "video", "file", "page", "content", "logo"}
RESERVED_NAMES = {"label", "name"}   # refused by the upload as a field name
BLOCKS = [("if", "endif"), ("for", "endfor"), ("block", "endblock"), ("macro", "endmacro"), ("dnd_area", "end_dnd_area"), ("dnd_section", "end_dnd_section"),
          ("dnd_column", "end_dnd_column"), ("dnd_row", "end_dnd_row"), ("dnd_module", "end_dnd_module"), ("module_attribute", "end_module_attribute")]


def load_json(path, problems):
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError) as e:
        problems.append("BAD-JSON %s: %s" % (path.relative_to(ROOT_OF[0]), e))
        return None


ROOT_OF = [ROOT]


def check_fields(fields, where, problems):
    seen = set()
    for f in fields:
        name, ftype = f.get("name"), f.get("type")
        if not name:
            problems.append("FIELD-NAME missing in %s" % where)
            continue
        if name in seen:
            problems.append("FIELD-DUPLICATE %s in %s" % (name, where))
        seen.add(name)
        if name in RESERVED_NAMES:
            problems.append("RESERVED-NAME %s in %s (the upload refuses it)" % (name, where))
        if ftype not in FIELD_TYPES:
            problems.append("INVALID-TYPE %s on %s in %s" % (ftype, name, where))
        if not f.get("label"):
            problems.append("FIELD-LABEL missing on %s in %s" % (name, where))
        if ftype == "group":
            check_fields(f.get("children", []), where + "/" + name, problems)
            for row in f.get("default", []) if isinstance(f.get("default"), list) else []:
                extra = set(row) - {c.get("name") for c in f.get("children", [])}
                if extra:
                    problems.append("GROUP-DEFAULT keys %s are not children of %s in %s" % (sorted(extra), name, where))
        if ftype == "choice":
            values = [c[0] for c in f.get("choices", [])]
            if f.get("default") not in values:
                problems.append("CHOICE-DEFAULT %r is not one of %s on %s in %s" % (f.get("default"), values, name, where))


def resolve(base_file, ref):
    """HubSpot resolves a relative path from the folder of the file that contains it."""
    return (base_file.parent / ref).resolve()


def check_paths(root, problems):
    pat = re.compile(r"""(?:path\s*=|extends|get_asset_url\()\s*\(?\s*["']([^"']+)["']""")
    for f in list(root.rglob("*.html")):
        text = f.read_text(encoding="utf8")
        for ref in pat.findall(text):
            if ref.startswith("@hubspot") or ref.startswith("/"):
                continue
            target = resolve(f, ref)
            if not (target.exists() or Path(str(target) + ".module").exists()):
                problems.append("UNRESOLVED-PATH %s in %s" % (ref, f.relative_to(root)))


def check_balance(root, problems):
    for f in list(root.rglob("*.html")):
        text = re.sub(r"\{#.*?#\}", "", f.read_text(encoding="utf8"), flags=re.S)
        for open_tag, close_tag in BLOCKS:
            opens = len(re.findall(r"\{%-?\s*" + open_tag + r"\b", text))
            closes = len(re.findall(r"\{%-?\s*" + close_tag + r"\b", text))
            if opens != closes:
                problems.append("UNBALANCED %s/%s %d vs %d in %s" % (open_tag, close_tag, opens, closes, f.relative_to(root)))


def check_modules(root, problems):
    mods = sorted((root / "modules").glob("*.module"))
    if len(mods) < 5:
        problems.append("MODULE-COUNT %d, the brief asks for at least 5" % len(mods))
    for m in mods:
        for need in ("meta.json", "fields.json", "module.html"):
            if not (m / need).exists():
                problems.append("MISSING-FILE %s/%s" % (m.name, need))
        if not (m / "fields.json").exists() or not (m / "module.html").exists():
            continue
        fields = load_json(m / "fields.json", problems)
        if load_json(m / "meta.json", problems) is None or fields is None:
            continue
        check_fields(fields, m.name, problems)
        top = {f["name"]: f for f in fields if "name" in f}
        html = (m / "module.html").read_text(encoding="utf8")
        for ref in sorted(set(re.findall(r"\bmodule\.([A-Za-z_]\w*)", html))):
            if ref not in top:
                problems.append("UNKNOWN-FIELD module.%s in %s/module.html" % (ref, m.name))
        for var, group in re.findall(r"for\s+(\w+)\s+in\s+module\.(\w+)", html):
            kids = {c["name"] for c in top.get(group, {}).get("children", []) if "name" in c}
            for attr in sorted(set(re.findall(r"\b%s\.([A-Za-z_]\w*)" % var, html))):
                if attr not in kids:
                    problems.append("UNKNOWN-CHILD %s.%s (group %s has %s) in %s/module.html" % (var, attr, group, sorted(kids), m.name))


def check_templates(root, problems):
    for f in sorted((root / "templates").glob("*.html")):
        head = f.read_text(encoding="utf8")[:400]
        if not re.search(r"templateType:\s*\w+", head):
            problems.append("ANNOTATION templateType missing in templates/%s" % f.name)
    for f in sorted((root / "templates" / "partials").glob("*.html")):
        if "templateType: global_partial" not in f.read_text(encoding="utf8")[:300]:
            problems.append("ANNOTATION global_partial missing in partials/%s (global_partial tags render nothing without it)" % f.name)
    pages = [f for f in (root / "templates").glob("*.html")]
    if len(pages) < 3:
        problems.append("TEMPLATE-COUNT %d, the brief asks for at least 3" % len(pages))
    for f in pages:
        if "extends" not in f.read_text(encoding="utf8"):
            problems.append("EXTENDS templates/%s does not extend the base layout" % f.name)


def check_accessibility(root, problems):
    for f in list(root.rglob("*.html")):
        text = f.read_text(encoding="utf8")
        for tag in re.findall(r"<img\b[^>]*>", text):
            if not re.search(r"\balt\s*=", tag):
                problems.append("IMG-ALT %s in %s" % (tag[:60], f.relative_to(root)))
        if re.search(r"tabindex\s*=\s*[\"']?[1-9]", text):
            problems.append("TABINDEX positive in %s" % f.relative_to(root))
        for tag in re.findall(r"<button\b[^>]*>", text):
            if "type=" not in tag:
                problems.append("BUTTON-TYPE %s in %s" % (tag[:60], f.relative_to(root)))
    base = (root / "templates" / "layouts" / "base.html").read_text(encoding="utf8")
    for need, why in (("lang=", "html lang"), ('id="main"', "main landmark"), ("skip-link", "skip link"), ("standard_header_includes", "tracking and canonical"), ("standard_footer_includes", "tracking script")):
        if need not in base:
            problems.append("BASE-LAYOUT missing %s (%s)" % (need, why))


def check_theme_files(root, problems):
    theme = load_json(root / "theme.json", problems)
    fields = load_json(root / "fields.json", problems)
    if fields is not None:
        check_fields(fields, "theme fields.json", problems)
    if theme:
        for key in ("preview_path",):
            if not (root / "templates").joinpath(theme[key]).resolve().exists():
                problems.append("THEME-JSON %s does not resolve" % key)
    for css in (root / "css").glob("*.css"):
        text = css.read_text(encoding="utf8")
        for tok in re.findall(r"theme\.([a-z_]+\.[a-z_]+)", text):
            group, name = tok.split(".")
            if fields is not None and not any(g.get("name") == group and any(c.get("name") == name for c in g.get("children", [])) for g in fields):
                problems.append("CSS-TOKEN theme.%s is not a theme field (%s)" % (tok, css.name))


def run_checks(root):
    ROOT_OF[0] = root
    problems = []
    check_theme_files(root, problems)
    check_modules(root, problems)
    check_templates(root, problems)
    check_paths(root, problems)
    check_balance(root, problems)
    check_accessibility(root, problems)
    return problems


def mutate(copy_root, kind):
    """Break the copy one way. Returns the code the checks must report."""
    fields_path = copy_root / "modules" / "testimonials.module" / "fields.json"
    if kind == "reserved-name":
        fields_path.write_text(fields_path.read_text(encoding="utf8").replace('"name": "author"', '"name": "label"'), encoding="utf8")
        return "RESERVED-NAME"
    if kind == "invalid-type":
        fields_path.write_text(fields_path.read_text(encoding="utf8").replace('"type": "text", "default": "I stopped', '"type": "textarea", "default": "I stopped'), encoding="utf8")
        return "INVALID-TYPE"
    if kind == "unresolved-path":
        p = copy_root / "templates" / "partials" / "header.html"
        p.write_text(p.read_text(encoding="utf8").replace("../../modules/", "../modules/"), encoding="utf8")
        return "UNRESOLVED-PATH"
    if kind == "unbalanced":
        p = copy_root / "modules" / "hero.module" / "module.html"
        p.write_text(p.read_text(encoding="utf8").replace("{% endif %}", "", 1), encoding="utf8")
        return "UNBALANCED"
    if kind == "unknown-field":
        p = copy_root / "modules" / "hero.module" / "module.html"
        p.write_text(p.read_text(encoding="utf8").replace("module.headline", "module.headlin"), encoding="utf8")
        return "UNKNOWN-FIELD"
    if kind == "img-alt":
        p = copy_root / "modules" / "hero.module" / "module.html"
        p.write_text(re.sub(r'alt="\{\{ module.image_alt_fallback\|escape_attr \}\}" ', "", p.read_text(encoding="utf8")), encoding="utf8")
        return "IMG-ALT"
    if kind == "missing-file":
        (copy_root / "modules" / "faq.module" / "meta.json").unlink()
        return "MISSING-FILE"
    if kind == "annotation":
        p = copy_root / "templates" / "partials" / "footer.html"
        p.write_text(p.read_text(encoding="utf8").replace("templateType: global_partial", "templateType: none"), encoding="utf8")
        return "ANNOTATION"
    if kind == "unknown-child":
        p = copy_root / "modules" / "testimonials.module" / "module.html"
        p.write_text(p.read_text(encoding="utf8").replace("item.author", "item.name"), encoding="utf8")
        return "UNKNOWN-CHILD"
    if kind == "css-token":
        p = copy_root / "css" / "main.css"
        p.write_text(p.read_text(encoding="utf8").replace("theme.brand.primary.color", "theme.brand.primry.color", 1), encoding="utf8")
        return "CSS-TOKEN"
    raise ValueError(kind)


KINDS = ["reserved-name", "invalid-type", "unresolved-path", "unbalanced", "unknown-field", "img-alt", "missing-file", "annotation", "unknown-child", "css-token"]


def main():
    problems = run_checks(ROOT)
    for p in problems:
        print("FAIL", p)
    print("theme checks: %s" % ("clean" if not problems else "%d problem(s)" % len(problems)))
    bad = bool(problems)
    for kind in KINDS:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "enquiry-theme"
            shutil.copytree(ROOT, copy)
            expect = mutate(copy, kind)
            found = run_checks(copy)
            caught = any(x.startswith(expect) for x in found)
            print("%s  deliberate break %-16s -> %s" % ("PASS" if caught else "FAIL", kind, expect))
            bad = bad or not caught
    ROOT_OF[0] = ROOT
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
