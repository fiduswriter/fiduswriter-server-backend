"""The four Design-5 document style presets.

The style bodies are rendered from one template so that the presets only
differ in their fonts. The fonts are the ones already bundled with Fidus
Writer; the exact font pairs of the design are deferred until the
corresponding .woff files can be shipped.
"""

#: The fonts that may be used by a preset.
FONTS = {
    "Cardo": {
        "regular": "Cardo-Regular.woff",
        "italic": "Cardo-Italic.woff",
        "bold": "Cardo-Bold.woff",
        "bolditalic": None,
    },
    "Crimson Text": {
        "regular": "CrimsonText-Roman.woff",
        "italic": "CrimsonText-Italic.woff",
        "bold": "CrimsonText-Bold.woff",
        "bolditalic": "CrimsonText-BoldItalic.woff",
    },
    "Lobster 1.4": {
        "regular": "Lobster-1.4.woff",
        "italic": None,
        "bold": None,
        "bolditalic": None,
    },
    "Noticia Text": {
        "regular": "NoticiaText-Regular.woff",
        "italic": "NoticiaText-Italic.woff",
        "bold": "NoticiaText-Bold_2.woff",
        "bolditalic": "NoticiaText-BoldItalic.woff",
    },
    "Open Sans": {
        "regular": "OpenSans-Regular.woff",
        "italic": None,
        "bold": "OpenSans-Bold.woff",
        "bolditalic": None,
    },
    "Source Sans Pro": {
        "regular": "SourceSansPro-Regular.woff",
        "italic": None,
        "bold": "SourceSansPro-Bold.woff",
        "bolditalic": None,
    },
}

#: The four presets of the Design-5 document style board.
PRESETS = [
    {
        "title": "The Timeless Classic",
        "slug": "timeless-classic",
        "display": "Noticia Text",
        "text": "Cardo",
    },
    {
        "title": "The Modern Standard",
        "slug": "modern-standard",
        "display": "Source Sans Pro",
        "text": "Crimson Text",
    },
    {
        "title": "The Literary Statement",
        "slug": "literary-statement",
        "display": "Lobster 1.4",
        "text": "Noticia Text",
    },
    {
        "title": "The Clean Non-Fiction Layout",
        "slug": "clean-non-fiction-layout",
        "display": "Open Sans",
        "text": "Source Sans Pro",
    },
]


def font_face(family: str, weight: str, style: str, filename: str) -> str:
    """A @font-face rule for one file of a font."""
    return (
        "@font-face {font-family: '%s';\r\n"
        "font-style: %s;\r\n"
        "font-weight: %s;\r\n"
        "src: local('%s'), url(%s) format('woff');}"
        % (family, style, weight, family, filename)
    )


def font_faces(family: str) -> tuple[list[str], list[str]]:
    """The @font-face rules and the file names of a font."""
    spec = FONTS[family]
    rules = []
    files = []
    for key, weight, style in (
        ("regular", "400", "normal"),
        ("italic", "400", "italic"),
        ("bold", "700", "normal"),
        ("bolditalic", "700", "italic"),
    ):
        filename = spec[key]
        if not filename:
            continue
        rules.append(font_face(family, weight, style, filename))
        files.append(filename)
    return rules, files


def style_contents(display: str, text: str) -> str:
    """The CSS body of a preset."""
    display_rules, display_files = font_faces(display)
    text_rules, text_files = font_faces(text)
    rules = display_rules + text_rules
    body = TEMPLATE.replace("{display}", display).replace("{text}", text)
    return "\r\n\r\n".join(rules) + "\r\n" + body


TEMPLATE = """
.user-contents {
    font-family: '{text}', serif;
    font-weight: 400;
    font-size: 1.2em;
    word-wrap: break-word;
}

.doc-authors,
.doc-keywords {
    line-height: 1.6em;
}

.doc-title {
    font-family: '{display}', sans-serif;
    font-size: 48px;
    font-weight: 700;
}

.doc-subtitle {
    font-family: '{display}', sans-serif;
    font-size: 40px;
    font-weight: 900;
}

.doc-abstract {
    margin-left: 50px;
    margin-right: 50px;
}

.doc-part.metadata {
    margin-bottom: 20px;
}

.pagination-footnote:before,
.pagination-footnote > * > *:first-child:before {
    font-family: '{text}', serif;
    font-weight: 700;
    font-size: 9px;
    text-align: left;
    font-style: normal;
    vertical-align: super;
    line-height: 0;
}

.pagination-footnote > * > *:first-child:before {
    margin-right: 5px;
}

.pagination-footnote > * > * {
    font-family: '{text}', serif;
    font-weight: 400;
    font-size: 12px;
    line-height: 1.35em;
}

.pagination-pagenumber {
    font-family: '{display}', sans-serif;
    font-size: 12px;
    font-weight: 400;
    text-align: center !important;
    line-height: 30px;
    right: auto !important;
    left: 50% !important;
    width: 60px;
    height: 30px;
    background-color: #f3f3f3;
    -webkit-border-radius: 15px;
    border-radius: 15px;
    vertical-align: middle;
    margin-left: -25px;
}

.pagination-footnotes {
    margin-top: 25px;
}

.user-contents h1,
.user-contents h2,
.user-contents h3,
.user-contents h4,
.user-contents h5,
.user-contents h6,
.user-contents p,
.user-contents blockquote,
.user-contents code,
.user-contents ol,
.user-contents ul {
    margin-bottom: 35px;
}

.user-contents h1,
.user-contents h2,
.user-contents h3,
.user-contents h4,
.user-contents h5,
.user-contents h6 {
    font-family: '{display}', sans-serif;
    font-weight: 400;
    line-height: 1.35em;
    text-align: left;
}

.user-contents h1 {
    font-size: 28px;
}

.user-contents h2 {
    font-size: 26px;
}

.user-contents h3 {
    font-size: 24px;
}

.user-contents h4 {
    font-size: 22px;
}

.user-contents h5 {
    font-size: 20px;
}

.user-contents h6 {
    font-size: 18px;
}

.user-contents p,
.user-contents ol li,
.user-contents ul li {
    font-size: 18px;
    line-height: 1.5em;
}

.user-contents strong {
    font-weight: 700;
}

.user-contents em {
    font-style: italic;
}

.user-contents ul,
.user-contents ol {
    padding-left: 15px;
}

.user-contents ul {
    list-style: disc;
}

.user-contents ol {
    list-style: decimal;
}

.user-contents blockquote {
    font-style: italic;
    margin-left: 50px;
    font-size: 18px;
    line-height: 1.5em;
}

.user-contents code {
    display: block;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 13px;
    line-height: 1.75em;
}

.doc-bibliography p {
    font-size: 14px;
    margin-bottom: 18px;
}

.equation {
    font-size: 80%;
}

.pagination-contents-container {
    bottom: 120px;
    top: 80px;
    height: auto;
}

@page {@bottom-center {font-family: '{display}', sans-serif; font-weight: 400;}}
"""


def preset_entries() -> list[dict]:
    """The fixture entries of the four presets."""
    entries = []
    for pk, preset in enumerate(PRESETS, start=28):
        contents = style_contents(preset["display"], preset["text"])
        entries.append(
            {
                "model": "style.documentstyle",
                "pk": pk,
                "fields": {
                    "title": preset["title"],
                    "slug": preset["slug"],
                    "contents": contents,
                    # The shared document template (pk 1 in the fixture).
                    "document_template": 1,
                },
            }
        )
    return entries


def preset_file_entries() -> list[dict]:
    """The fixture entries of the preset font files."""
    entries = []
    pk = 28
    for index, preset in enumerate(PRESETS, start=28):
        style_pk = index
        _, display_files = font_faces(preset["display"])
        _, text_files = font_faces(preset["text"])
        for filename in display_files + text_files:
            entries.append(
                {
                    "model": "style.documentstylefile",
                    "pk": pk,
                    "fields": {
                        "file": "style-files/%s" % filename,
                        "filename": filename,
                        "style": style_pk,
                    },
                }
            )
            pk += 1
    return entries
