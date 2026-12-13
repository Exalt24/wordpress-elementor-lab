"""Builds the Elementor element tree for the Crumb and Co bakery page that Lovable generated, from what extract_design.cjs read off the rendered page.

The values (hex colours, sizes, copy, section order) were read from design/design_spec.json and from pixels of docs/lovable_desktop.png: Lovable writes its
colours in oklch(), which Elementor does not take, so each one is the sRGB value sampled from the render.

    python lovable-lab/scripts/build_bakery_tree.py <out.json> <hero_url> <sourdough_url> <croissant_url> <cinnamon_url> <contact_form_id>

The tree is then pushed with scripts/elementor_draft.py push-tree, which checks it in the real editor before anything is published.
"""
import hashlib
import json
import sys

CREAM, SAND, CARD, INK, MUTED, ACCENT, BROWN, LINE = "#fbf4e8", "#f1e3cb", "#fffbf4", "#3b2517", "#7b6350", "#d49656", "#6f3f22", "#dfceb8"
SERIF, SANS = "Fraunces", "Inter"
_n = [0]


def eid():
    _n[0] += 1
    return hashlib.sha1(("crumb-and-co-%d" % _n[0]).encode()).hexdigest()[:7]


def px(n):
    return {"unit": "px", "size": n}


def box(t, r=None, b=None, l=None):
    r, b, l = (t if r is None else r), (t if b is None else b), (r if l is None and r is not None else (t if l is None else l))
    return {"unit": "px", "top": str(t), "right": str(r), "bottom": str(b), "left": str(l), "isLinked": False}


def gap(n):
    return {"unit": "px", "size": n, "column": str(n), "row": str(n)}


def container(children, inner=False, **settings):
    base = {"flex_direction": "column"}
    if inner:
        base["padding"] = box(0, 0, 0, 0)   # an inner container carries 10 px of padding unless told otherwise
        base["content_width"] = "full"      # a top level container is boxed by default and the editor stores nothing for a default
    base.update(settings)
    return {"id": eid(), "elType": "container", "isInner": inner, "settings": base, "elements": children}


def widget(kind, **settings):
    return {"id": eid(), "elType": "widget", "widgetType": kind, "settings": settings, "elements": []}


def heading(text, size, color=INK, level="h2", family=SERIF, align="left", mobile=None, **extra):
    s = {"title": text, "header_size": level, "align": align, "title_color": color, "typography_typography": "custom", "typography_font_family": family,
         "typography_font_size": px(size), "typography_font_weight": "400", "typography_line_height": {"unit": "em", "size": 1.1}}
    if mobile:
        s["typography_font_size_mobile"] = px(mobile)
    if level == "h2":
        del s["header_size"]          # h2 is the widget's default and the editor does not store a default
    s.update(extra)
    return widget("heading", **s)


def text(html, size, color=MUTED, **extra):
    s = {"editor": html, "text_color": color, "typography_typography": "custom", "typography_font_family": SANS, "typography_font_size": px(size),
         "typography_line_height": {"unit": "em", "size": 1.6}}
    s.update(extra)
    return widget("text-editor", **s)


def rise(w):
    w["settings"]["_animation"] = "fadeInUp"
    return w


def build(hero, sourdough, croissant, cinnamon, form_id):
    nav_links = '<p style="text-align:right;margin:0"><a class="crumb-nav-link" href="#bakes" style="color:#f6efe2">Bakes</a><a class="crumb-nav-link" href="#about" style="color:#f6efe2">About</a><a class="crumb-nav-link" href="#hours" style="color:#f6efe2">Hours</a><a class="crumb-nav-link" href="#contact" style="color:#f6efe2">Contact</a></p>'
    nav = container([heading("Crumb &amp; Co", 24, "#fbf4e8", level="div", family=SERIF, **{"typography_font_weight": "600"}),
                     text(nav_links, 14, "#f6efe2", typography_font_weight="500")],
                    inner=True, flex_direction="row", flex_justify_content="space-between", flex_align_items="center", flex_direction_mobile="row", flex_wrap="nowrap")
    hero_body = container([
        text("NEIGHBOURHOOD BAKERY &middot; EST. 2014", 14, ACCENT, typography_letter_spacing=px(3), typography_font_weight="500"),
        heading("Baked slowly, shared warmly.", 72, "#fbf4e8", level="h1", mobile=42),
        text("Sourdough, pastries and sweet bakes made by hand every morning, just around the corner.", 18, "#f3ead9"),
        container([widget("button", text="Order now", link={"url": "#contact", "is_external": "", "nofollow": ""}, background_color=ACCENT, button_text_color="#3b2517",
                          typography_typography="custom", typography_font_family=SANS, typography_font_size=px(15), typography_font_weight="500",
                          border_radius=box(999, 999, 999, 999), button_padding=box(14, 32, 14, 32)),
                   widget("button", text="See our bakes", link={"url": "#bakes", "is_external": "", "nofollow": ""}, background_color="rgba(0,0,0,0)", button_text_color="#fbf4e8",
                          typography_typography="custom", typography_font_family=SANS, typography_font_size=px(15), typography_font_weight="500",
                          border_border="solid", border_width=box(1, 1, 1, 1), border_color="#f3ead9",
                          border_radius=box(999, 999, 999, 999), button_padding=box(14, 32, 14, 32))],
                  inner=True, flex_direction="row", flex_gap=gap(12), flex_wrap="wrap"),
    ], inner=True, flex_gap=gap(18), width=px(560), width_mobile={"unit": "%", "size": 100}, flex_align_items="flex-start")
    hero_c = container([nav, hero_body], _element_id="top", boxed_width=px(1100), min_height=px(810), flex_justify_content="space-between",
                       padding=box(24, 24, 96, 24), padding_mobile=box(20, 20, 56, 20),
                       background_background="classic", background_image={"url": hero, "id": ""}, background_position="center center", background_size="cover",
                       background_overlay_background="classic", background_overlay_color="rgba(48,28,14,0.58)", background_overlay_opacity={"unit": "px", "size": 1})

    def bake(img, name, price, blurb):
        card = container([
            widget("image", image={"url": img, "id": ""}, image_size="full", width={"unit": "%", "size": 100}, _css_classes="crumb-card-img"),
            container([
                container([heading(name, 22, INK, level="h3"), text("<p style='text-align:right;margin:0'>" + price + "</p>", 15, INK, typography_font_weight="500")],
                          inner=True, flex_direction="row", flex_justify_content="space-between", flex_align_items="baseline", flex_direction_mobile="row"),
                text("<p style='margin:0'>" + blurb + "</p>", 14, MUTED),
            ], inner=True, flex_gap=gap(8), padding=box(24, 24, 24, 24)),
        ], inner=True, width={"unit": "%", "size": 31}, width_mobile={"unit": "%", "size": 100}, css_classes="crumb-card", overflow="hidden",
            background_background="classic", background_color=CARD, border_radius=box(16, 16, 16, 16),
            box_shadow_box_shadow_type="yes", box_shadow_box_shadow={"horizontal": 0, "vertical": 8, "blur": 24, "spread": 0, "color": "rgba(80,50,20,0.10)"})
        card["settings"]["animation"] = "fadeInUp"      # a container's entrance animation is `animation`; a widget's is `_animation`
        return card

    bakes = container([
        container([rise(heading("Featured bakes", 48, INK, align="center", mobile=34)),
                   rise(text("<p style='text-align:center;margin:0'>A few of the favourites our regulars queue for.</p>", 16, MUTED)),
                   container([bake(sourdough, "Country Sourdough", "&pound;5.50", "Our 36-hour fermented loaf with a blistered crust and an open, tangy crumb."),
                              bake(croissant, "Butter Croissant", "&pound;2.80", "Laminated over three days with French butter for 81 shatteringly crisp layers."),
                              bake(cinnamon, "Cinnamon Bun", "&pound;3.20", "Soft cardamom dough swirled with brown sugar and cinnamon, finished with glaze.")],
                              inner=True, flex_direction="row", flex_direction_mobile="column", flex_gap=gap(32), flex_justify_content="space-between")],
                  inner=True, boxed_width=px(1100), flex_gap=gap(14), flex_align_items="center")],
        _element_id="bakes", boxed_width=px(1100), background_background="classic", background_color=CREAM, padding=box(96, 24, 96, 24), padding_mobile=box(56, 20, 56, 20))

    about = container([
        container([container([rise(heading("A little bakery with a big oven", 48, INK, mobile=34))], inner=True, width={"unit": "%", "size": 45}, width_mobile={"unit": "%", "size": 100}),
                   container([rise(text("<p>Crumb and Co started with one wood-fired oven and a jar of starter we still feed every day. We bake with organic flour from local mills, free-range eggs and plenty of patience.</p>", 18, "#5a4130")),
                              rise(text("<p>No shortcuts, no preservatives &mdash; just honest bread and pastries, made by neighbours for neighbours.</p>", 18, "#5a4130"))],
                              inner=True, width={"unit": "%", "size": 50}, width_mobile={"unit": "%", "size": 100}, flex_gap=gap(10))],
                  inner=True, boxed_width=px(1100), flex_direction="row", flex_direction_mobile="column", flex_gap=gap(48), flex_justify_content="space-between", flex_align_items="center")],
        _element_id="about", boxed_width=px(1100), background_background="classic", background_color=SAND, padding=box(96, 24, 96, 24), padding_mobile=box(56, 20, 56, 20))

    rows = [("Monday", "Closed"), ("Tuesday &ndash; Friday", "7:00 &ndash; 16:00"), ("Saturday", "7:30 &ndash; 15:00"), ("Sunday", "8:00 &ndash; 13:00")]
    table = "".join('<div class="crumb-hours-row"><span>%s</span><span>%s</span></div>' % r for r in rows)
    hours = container([
        container([container([rise(heading("Opening hours", 48, INK, mobile=34)),
                              rise(text("<p>12 Mill Lane, Hollybrook. Come early for the best choice &mdash; we often sell out by noon.</p>", 16, MUTED))],
                             inner=True, width={"unit": "%", "size": 45}, width_mobile={"unit": "%", "size": 100}, flex_gap=gap(12)),
                   container([rise(widget("html", html='<div class="crumb-hours">' + table + "</div>"))], inner=True, width={"unit": "%", "size": 50}, width_mobile={"unit": "%", "size": 100})],
                  inner=True, boxed_width=px(1100), flex_direction="row", flex_direction_mobile="column", flex_gap=gap(48), flex_justify_content="space-between", flex_align_items="flex-start")],
        _element_id="hours", boxed_width=px(1100), background_background="classic", background_color=CREAM, padding=box(96, 24, 96, 24), padding_mobile=box(56, 20, 56, 20))

    contact = container([
        container([container([rise(heading("Get in touch", 48, INK, mobile=34)),
                              rise(text("<p>Planning a celebration cake or a big order? Send us a note and we'll get back to you within a day.</p>", 18, "#5a4130")),
                              rise(text("<p style='margin:0'>hello@crumbandco.com<br>01234 567 890</p>", 16, "#5a4130"))],
                             inner=True, width={"unit": "%", "size": 45}, width_mobile={"unit": "%", "size": 100}, flex_gap=gap(14)),
                   container([widget("shortcode", shortcode='[contact-form-7 id="%s" html_class="crumb-form"]' % form_id)],
                             inner=True, width={"unit": "%", "size": 50}, width_mobile={"unit": "%", "size": 100}, css_classes="crumb-form-card", padding=box(28, 28, 28, 28),
                             background_background="classic", background_color=CARD, border_radius=box(20, 20, 20, 20),
                             box_shadow_box_shadow_type="yes", box_shadow_box_shadow={"horizontal": 0, "vertical": 8, "blur": 24, "spread": 0, "color": "rgba(80,50,20,0.10)"})],
                  inner=True, boxed_width=px(1100), flex_direction="row", flex_direction_mobile="column", flex_gap=gap(48), flex_justify_content="space-between", flex_align_items="flex-start")],
        _element_id="contact", boxed_width=px(1100), background_background="classic", background_color=SAND, padding=box(96, 24, 96, 24), padding_mobile=box(56, 20, 56, 20))

    footer = container([text("<p style='text-align:center;margin:0'>&copy; 2026 Crumb and Co. Baked with love.</p>", 14, "#f3ead9")],
                       background_background="classic", background_color=BROWN, padding=box(32, 24, 32, 24))
    return [hero_c, bakes, about, hours, contact, footer]


if __name__ == "__main__":
    out, hero, a, b, c, form = sys.argv[1:7]
    tree = build(hero, a, b, c, form)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(tree, fh)
    print("tree written:", out, sum(1 for _ in json.dumps(tree).split('"elType"')) - 1, "elements")
