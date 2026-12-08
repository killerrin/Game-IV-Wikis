"""Convert the local MediaWiki export into a read-only MkDocs archive."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
from html import escape
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
from urllib.parse import parse_qs, quote, unquote, urlsplit

import mwparserfromhell as mw
from mwparserfromhell import nodes

ROOT = Path(__file__).resolve().parent
WIKIS = {"home": "Wiki Hub", "eotiv": "Empires of the IV", "fotv": "Frontier - The Void"}
HOSTS = {
    "wiki.killerrin.com": "home",
    "eotiv.wiki.killerrin.com": "eotiv",
    "fotv.wiki.killerrin.com": "fotv",
}
NAMESPACES = {
    0: "Main", 1: "Talk", 2: "User", 3: "User talk", 4: "Project",
    6: "File", 7: "File talk", 8: "MediaWiki", 10: "Template",
    12: "Help", 14: "Category",
}
PREVIEW = {0, 6, 12, 14}
PREFIXES = {name.lower(): ns for ns, name in NAMESPACES.items() if ns}
PREFIXES.update({"image": 6, "image talk": 7})
REDIRECT = re.compile(r"^\s*#redirect\s*:?\s*\[\[([^\]]+)\]\]", re.I)
NUMBERED_FIELD = re.compile(r"(header|label|data)(\d+)$")
IMAGE_SIZE = re.compile(r"(?:\d+)?(?:x\d+)?px$", re.I)
INTERWIKI = {
    "wikipedia": "https://en.wikipedia.org/wiki/",
    "wp": "https://en.wikipedia.org/wiki/",
    "commons": "https://commons.wikimedia.org/wiki/",
    "mw": "https://www.mediawiki.org/wiki/",
    "m": "https://meta.wikimedia.org/wiki/",
}
SECTION_ALIASES = {
    ("eotiv", 81, "Unanian_Humans"): ("Unani_Humans", "Unanian_Human"),
    ("eotiv", 81, "Union_of_Kurgan_Humans"): ("Kurgan_Humans",),
}


def normalized(value):
    return " ".join(unquote(str(value)).replace("_", " ").strip("\u200e\u200f ").split()).strip(
        "\u200e\u200f "
    )


def title_key(value):
    value = normalized(value)
    return value[:1].upper() + value[1:]


def anchor(value):
    return normalized(value).replace(" ", "_")


def label(value):
    return re.sub(r"([\\\[\]*_\x60])", r"\\\1", escape(str(value), quote=False))


def relative(source, target, section=""):
    if source == target and section:
        return "#" + quote(section)
    result = quote(posixpath.relpath(target, source.parent), safe="/")
    return result + ("#" + quote(section) if section else "")


def link(text, url):
    destination = quote(url, safe=":/?#@!$&'*+,;=%~[]")
    return f"[{text}]({destination})"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def source_path(folder, filename):
    root = folder.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Export path escapes {folder}: {filename}")
    return path


@dataclass(frozen=True)
class Page:
    wiki: str
    namespace: int
    title: str
    id: int | None
    source: str | None
    model: str = "wikitext"
    redirect: bool = False
    categories: tuple = ()

    @property
    def display(self):
        prefix = f"{NAMESPACES.get(self.namespace, self.namespace)}:" if self.namespace else ""
        return prefix + normalized(self.title)

    @property
    def path(self):
        if self.id is not None:
            return PurePosixPath(self.wiki, "pages", f"{self.id}.md")
        digest = hashlib.sha256(self.title.encode("utf-8")).hexdigest()[:16]
        return PurePosixPath(self.wiki, "pages", f"ns{self.namespace}-{digest}.md")

    def reference(self):
        return {
            "wiki": self.wiki, "id": self.id, "namespace": self.namespace,
            "title": self.display, "source": self.source,
        }


class Archive:
    def __init__(self, root):
        self.root = root
        self.pages = {}
        self.uploads = {}
        self.members = defaultdict(list)
        self.sources = {}
        self.redirects = {}
        self.issues = defaultdict(list)
        self.anchors = defaultdict(set)
        self.fragment_links = []
        self.counts = {}
        self.review = []
        for wiki in WIKIS:
            self.load(wiki)

    def read_manifest(self, wiki, name):
        return json.loads((self.root / wiki / name).read_text(encoding="utf-8"))

    def load(self, wiki):
        records = self.read_manifest(wiki, "pages.json")
        uploads = self.read_manifest(wiki, "uploads.json")
        self.counts[wiki] = {
            "exported_pages": len(records),
            "exported_uploads": len(uploads),
            "namespaces": dict(sorted(Counter(row["namespace"] for row in records).items())),
        }
        for row in records:
            page = Page(wiki, row["namespace"], row["title"], row["id"],
                        row["source"], row["model"], row["redirect"], tuple(row["categories"]))
            key = (wiki, page.namespace, title_key(page.title))
            if key in self.pages:
                raise ValueError(f"Duplicate normalized title in {wiki}: {page.display}")
            self.pages[key] = page
            if not self.visible(page):
                self.review.append(page.reference() | {"model": page.model})
            source = source_path(self.root / wiki, page.source) if page.source else None
            if not source or not source.is_file():
                self.issue("missing_source", page, page.source or "")
                continue
            if page.model != "wikitext":
                continue
            body = source.read_text(encoding="utf-8")
            self.sources[page] = body
            if page.redirect:
                match = REDIRECT.match(body)
                if match:
                    self.redirects[page] = match[1].split("|", 1)[0]
                else:
                    self.issue("unparsed_redirect", page, body.strip()[:160])
        for row in uploads:
            origin = source_path(self.root / wiki, row["source"]) if row["source"] else None
            key = title_key(row["name"])
            page = self.pages.setdefault((wiki, 6, key), Page(wiki, 6, key, None, None))
            if origin is None or not origin.is_file() or origin.stat().st_size != row["bytes"]:
                self.issue("missing_or_incomplete_upload", page, row["name"])
                continue
            self.uploads[wiki, key] = (origin, PurePosixPath(wiki, "assets", row["source"]))
        for page in [p for p in self.pages.values() if p.wiki == wiki and self.visible(p)]:
            for category in page.categories:
                key = title_key(category)
                cat = self.pages.setdefault((wiki, 14, key), Page(wiki, 14, key, None, None))
                self.members[cat].append(page)

    @staticmethod
    def visible(page):
        return page.namespace in PREVIEW and page.model == "wikitext"

    def issue(self, kind, page, target):
        self.issues[kind].append(page.reference() | {"target": target})

    def lookup(self, wiki, title):
        title = title.strip().lstrip(":").strip()
        prefix, sep, rest = title.partition(":")
        ns = PREFIXES.get(normalized(prefix).lower()) if sep else None
        if ns is not None:
            return self.pages.get((wiki, ns, title_key(rest)))
        if sep and prefix.lower() in WIKIS:
            return self.lookup(prefix.lower(), rest)
        page = self.pages.get((wiki, 0, title_key(title)))
        if page is None and title.lower() in HOSTS:
            return self.pages.get((HOSTS[title.lower()], 0, "Main Page"))
        return page

    def resolve(self, page, target):
        destination, section = self.lookup_reference(page, target)
        seen = set()
        while destination in self.redirects:
            if destination in seen:
                return None, section, "redirect_cycle"
            seen.add(destination)
            destination, new_section = self.lookup_reference(destination, self.redirects[destination])
            section = section or new_section
        if destination is None:
            return None, section, "unresolved_link"
        if not self.visible(destination):
            return None, section, "review_namespace_link"
        return destination, section, None

    def lookup_reference(self, page, target):
        title, _, section = target.strip().partition("#")
        return (self.lookup(page.wiki, title) if title else page), anchor(section)

    def url(self, page, target):
        destination, section, problem = self.resolve(page, target)
        if problem:
            self.issue(problem, page, target)
            return None
        if section:
            self.fragment_links.append((page, destination, section, target))
        return relative(page.path, destination.path, section)

    def external_url(self, page, value):
        value = value.strip()
        if value.startswith("//"):
            value = "https:" + value
        try:
            url = urlsplit(value)
            host = (url.hostname or "").lower()
        except ValueError:
            self.issue("unsupported_url", page, value)
            return None
        if url.scheme.lower() not in {"http", "https", "mailto"}:
            self.issue("unsupported_url", page, value)
            return None
        if host in HOSTS:
            wiki = HOSTS[host]
            query = parse_qs(url.query)
            route = unquote(url.path)
            if query.get("title") and (route.endswith("/index.php") or route == "/"):
                title = query["title"][0]
            elif route.startswith("/wiki/"):
                title = route[6:]
            elif route in {"", "/", "/index.php", "/w/index.php"}:
                title = "Main Page"
            else:
                self.issue("legacy_wiki_url", page, value)
                return None
            if set(query) - {"title", "action"} or query.get("action", ["view"]) != ["view"]:
                self.issue("legacy_wiki_url", page, value)
                return None
            return self.url(page, f"{wiki}:{title}" + (f"#{url.fragment}" if url.fragment else ""))
        if host == "template.wiki.killerrin.com":
            self.issue("out_of_scope_wiki", page, value)
        if host in {"game-iv.com", "www.game-iv.com"}:
            self.issue("forum_link", page, value)
        if url.scheme in {"http", "https"} and re.search(r"\.(?:jpe?g|png|gif|svg|webp)$", url.path, re.I):
            self.issue("external_image_url", page, value)
        return value



def split_image_options(options):
    # Pipe characters inside linked captions belong to the caption.
    parts = [""]
    for node in mw.parse(options).nodes:
        if not isinstance(node, nodes.Text) and not (
            isinstance(node, nodes.ExternalLink) and not node.brackets
        ):
            parts[-1] += str(node)
            continue
        first, *rest = str(node).split("|")
        parts[-1] += first
        parts.extend(rest)
    return [part.strip() for part in parts]


def table_row(value, *, header=False, term=""):
    value = value.replace("\n", " ")
    if header:
        cells = f'<th colspan="2" markdown="span">{value}</th>'
    elif term:
        term = term.replace("\n", " ")
        cells = f'<th markdown="span">{term}</th><td markdown="span">{value}</td>'
    else:
        cells = f'<td colspan="2" markdown="span">{value}</td>'
    return f'<tr markdown="block">{cells}</tr>\n'


class Renderer:
    def __init__(self, archive, page):
        self.archive = archive
        self.page = page
        self.heading_counts = Counter()
        self.heading_number = 0
        self.references = []

    def issue(self, kind, target):
        self.archive.issue(kind, self.page, target)

    def render(self, code):
        if code is None:
            return ""
        if isinstance(code, str):
            code = mw.parse(code)
        return "".join(self.node(node) for node in code.nodes)

    def node(self, node):
        if isinstance(node, nodes.Text):
            return escape(str(node), quote=False)
        if isinstance(node, nodes.Comment):
            return ""
        if isinstance(node, nodes.HTMLEntity):
            return escape(node.normalize(), quote=False)
        if isinstance(node, nodes.Heading):
            text = self.render(node.title).strip()
            key = anchor(node.title.strip_code().strip())
            self.heading_number += 1
            heading = "#" * max(2, node.level) + f" {text} {{#archive-heading-{self.heading_number}}}"
            if not key:
                self.issue("unsupported_heading_anchor", str(node.title))
                return f"\n\n{heading}\n\n"
            self.heading_counts[key] += 1
            number = self.heading_counts[key]
            section = key if number == 1 else f"{key}_{number}"
            while section in self.archive.anchors[self.page]:
                number += 1
                section = f"{key}_{number}"
            anchors = (section, *SECTION_ALIASES.get((self.page.wiki, self.page.id, section), ()))
            self.archive.anchors[self.page].update(anchors)
            markup = "".join(f'<a id="{escape(value)}"></a>' for value in anchors)
            return f"\n\n{markup}\n\n{heading}\n\n"
        if isinstance(node, nodes.Wikilink):
            return self.wikilink(node)
        if isinstance(node, nodes.ExternalLink):
            url = self.archive.external_url(self.page, str(node.url))
            text = self.render(node.title).strip() if node.title is not None else label(node.url)
            return link(text, url) if url else text
        if isinstance(node, nodes.Template):
            return self.template(node)
        if isinstance(node, nodes.Argument):
            if node.default is not None:
                return self.render(node.default)
            self.issue("unbound_argument", str(node.name))
            return label(node)
        if isinstance(node, nodes.Tag):
            return self.tag(node)
        self.issue("unsupported_node", type(node).__name__)
        return label(node)

    def wikilink(self, node):
        target = str(node.title).strip()
        if "[[" in target or "{{" in target:
            self.issue("dynamic_link_target", target)
            return self.render(node.text) if node.text is not None else label(target)
        prefix, colon, value = target.lstrip(":").partition(":")
        ns = PREFIXES.get(prefix.strip().lower()) if colon else None
        if ns == 14 and not target.startswith(":"):
            return ""
        if ns == 6 and not target.startswith(":"):
            return self.image(value, str(node.text or ""))
        text = self.render(node.text).strip() if node.text is not None else label(
            normalized(target.lstrip(":"))
        )
        if prefix.lower() in INTERWIKI and colon:
            url = INTERWIKI[prefix.lower()] + quote(value.replace(" ", "_"), safe="/#")
        else:
            url = self.archive.url(self.page, target)
        return link(text, url) if url else f'{text} <span class="archive-unavailable">(unavailable)</span>'

    def image(self, filename, options="", width=None):
        key = title_key(filename)
        destination = self.archive.pages.get((self.page.wiki, 6, key))
        if destination in self.archive.redirects:
            destination, _, _ = self.archive.resolve(self.page, f"File:{filename}")
            if destination is not None and destination.namespace == 6:
                key = title_key(destination.title)
        upload = self.archive.uploads.get((self.page.wiki, key))
        if upload is None:
            self.issue("missing_image", filename.strip())
            return f"**Image unavailable:** {label(normalized(filename))}"
        url = relative(self.page.path, upload[1])
        target_url = relative(self.page.path, destination.path) if destination else url
        caption = ""
        alt = ""
        for option in split_image_options(options):
            if option.startswith("link="):
                target = option[5:].strip()
                if not target:
                    target_url = None
                elif re.match(r"^(?:https?://|//)", target, re.I):
                    target_url = self.archive.external_url(self.page, target)
                else:
                    target_url = self.archive.url(self.page, target)
            elif option.startswith("alt="):
                alt = option[4:]
            elif IMAGE_SIZE.fullmatch(option) and option != "px":
                width = option[:-2].split("x")[0] or width
            elif option.lower() not in {
                "", "thumb", "thumbnail", "frame", "frameless", "border",
                "left", "right", "center", "none", "upright",
            } and not option.lower().startswith("upright="):
                caption = option
        alt = alt or (mw.parse(caption).strip_code().strip() if caption else normalized(filename))
        markup = "!" + link(label(alt), url)
        if width and str(width).strip().isdigit():
            markup += f'{{ width="{int(width)}" }}'
        if target_url:
            markup = link(markup, target_url)
        if caption:
            markup += f" <br /> {self.render(caption).strip()}"
        return markup

    def template(self, node):
        name = normalized(node.name).lower()
        params = {str(p.name).strip().lower(): p.value for p in node.params}
        if name == "infobox":
            return self.infobox(params)
        if name == "pagename":
            return label(normalized(self.page.title))
        if name == "currentyear" and self.page.wiki == "eotiv":
            source = self.archive.lookup("eotiv", "Template:CurrentYear")
            return label(self.archive.sources.get(source, "").strip())
        if name in {"clear", "toc", "__toc__"}:
            return ""
        if name == "!":
            return "&#124;"
        if self.page.wiki == "eotiv" and name in {"empire", "threat", "galacticcalendar", "age"}:
            result = self.eotiv_template(name, params)
            if result is not None:
                return result
        self.issue("unsupported_template", str(node))
        return f"**Template unavailable:** {label(node.name)}"

    def eotiv_template(self, name, params):
        first = str(params.get("1", "")).strip()
        source_title = {"empire": "Empire", "threat": "Threat", "galacticcalendar": "GalacticCalendar"}
        if name == "age":
            year = self.archive.lookup("eotiv", "Template:CurrentYear")
            last = str(params.get("2", self.archive.sources.get(year, ""))).strip()
            # The archived Age wrapper supplies identical birth and current month/day.
            if first.isdecimal() and last.isdecimal():
                return str(int(last) - int(first))
            return None
        template = self.archive.lookup("eotiv", "Template:" + source_title[name])
        source = self.archive.sources.get(template, "")
        switch = next(iter(mw.parse(source).filter_templates(recursive=False)), None)
        if switch is None:
            return None
        for param in switch.params:
            if param.showkey and str(param.name).strip() == first:
                return self.render(param.value).strip()
        if name == "galacticcalendar" and not first:
            return self.render("[[G.C]]")
        return None

    def infobox(self, params):
        above = self.render(params.get("above")).strip() or label(normalized(self.page.title))
        caption = self.render(params.get("caption")).strip()
        raw_image = params.get("image")
        image_code = mw.parse(str(raw_image).strip()) if raw_image else mw.parse("")
        width = str(params.get("imagewidth", "")).strip().removesuffix("px")
        if len(image_code.nodes) == 1 and isinstance(image_code.nodes[0], nodes.Wikilink):
            image = image_code.nodes[0]
            prefix, _, filename = str(image.title).partition(":")
            if prefix.lower() in {"file", "image"}:
                image_markup = self.image(filename, str(image.text or ""), width)
            else:
                image_markup = self.render(image_code).strip()
        elif re.fullmatch(r"[^{}\[\]\n]+\.(?:jpe?g|png|gif)", str(image_code), re.I):
            image_markup = self.image(str(image_code), width=width)
        else:
            image_markup = self.render(image_code).strip()
        rows = [table_row(above, header=True)]
        if image_markup or caption:
            rows.append(table_row("<br />".join(part for part in (image_markup, caption) if part)))
        fields = sorted({int(match[2]) for key in params if (match := NUMBERED_FIELD.fullmatch(key))})
        for index in fields:
            header, term, value = (
                self.render(params.get(f"{field}{index}")).strip()
                for field in ("header", "label", "data")
            )
            if header:
                rows.append(table_row(header, header=True))
            if value:
                rows.append(table_row(value, term=term))
            elif term:
                rows.append(table_row(term, header=True))
        return '\n\n<table class="archive-infobox" markdown="block">\n' + "".join(rows) + "</table>\n\n"

    def tag(self, node):
        tag = str(node.tag).lower()
        if node.wiki_markup and node.self_closing:
            marker = str(node.wiki_markup)
            return "\x01" + marker if marker in {"#", "*"} else marker
        if tag in {"br", "hr"}:
            return "<br />" if tag == "br" else "\n\n---\n\n"
        if tag in {"nowiki", "pre", "source", "syntaxhighlight"}:
            raw = escape(str(node.contents or ""), quote=False)
            if tag == "nowiki":
                return re.sub(r"([\\\[\]*_{}\x60#|!])", lambda match: f"&#{ord(match[0])};", raw)
            return f"\n\n<pre>{raw}</pre>\n\n"
        if tag == "includeonly":
            return ""
        if tag == "gallery":
            width = str(node.get("widths").value).removesuffix("px") if node.has("widths") else None
            heading = label(node.get("caption").value) if node.has("caption") else ""
            items = []
            for line in str(node.contents).splitlines():
                if line.strip():
                    filename, _, options = line.strip().partition("|")
                    filename = re.sub(r"^(?:file|image):", "", filename, flags=re.I)
                    items.append(self.image(filename, options, width))
            return "\n\n" + (f"**{heading}**\n\n" if heading else "") + " ".join(items) + "\n\n"
        if tag == "ref":
            if not node.contents or node.contents.filter_tags(matches=lambda tag: str(tag.tag) == "ref"):
                self.issue("unsupported_reference", str(node))
                return ""
            self.references.append(self.render(node.contents).strip())
            return f"<sup>[{len(self.references)}]</sup>"
        if tag == "references":
            return ""
        body = self.render(node.contents)
        if tag in {"table", "tbody", "thead", "tfoot", "tr", "td", "th", "caption"}:
            attrs = ""
            for attribute in ("colspan", "rowspan"):
                if node.has(attribute) and str(node.get(attribute).value).isdigit():
                    attrs += f' {attribute}="{node.get(attribute).value}"'
            mode = "span" if tag in {"td", "th", "caption"} else "block"
            block = f'<{tag}{attrs} markdown="{mode}">{body.strip()}</{tag}>'
            return f"\n\n{block}\n\n" if tag == "table" else f"\n{block}\n"
        if tag in {"b", "strong", "i", "em", "u", "s", "small", "sup", "sub", "code"}:
            return f"<{tag}>{body}</{tag}>"
        if tag == "spoiler":
            return '\n\n<details markdown="block">\n<summary>Spoiler</summary>\n\n' + body + "\n\n</details>\n\n"
        if tag in {"center", "div", "p", "blockquote", "ul", "ol", "li"}:
            html_tag = "div" if tag == "center" else tag
            css = ' class="archive-centered"' if tag == "center" else ""
            return f'\n\n<{html_tag}{css} markdown="block">\n{body.strip()}\n</{html_tag}>\n\n'
        if tag not in {"span", "big", "noinclude", "onlyinclude"}:
            self.issue("unsupported_tag", tag)
        return body



def list_markup(body):
    def item(match):
        markers, text = match.groups()
        markers = markers.replace("\x01", "")
        indent = "    " * (len(markers) - 1)
        marker = "- " if markers[-1] == "*" else "1. "
        return indent + marker + text.lstrip()

    body = re.sub(r"^((?:\x01[*#])+)([^\n]*)$", item, body, flags=re.M)
    body = body.replace("\x01", "")
    body = re.sub(r"(?m)^(:+)([^\n]*)", lambda m: "> " * len(m[1]) + m[2].lstrip(), body)
    return re.sub(r"(?m)^;([^:\n]+)(?::([^\n]*))?", lambda m: f"**{m[1].strip()}**"
                  + (f" — {m[2].strip()}" if m[2] else ""), body)


def page_list(path, pages):
    return "\n".join(
        "- " + link(label(page.display), relative(path, page.path))
        for page in sorted(pages, key=lambda page: page.display.casefold())
    )


def render_page(archive, page):
    renderer = Renderer(archive, page)
    source = archive.sources.get(page, "")
    if page.redirect:
        target = archive.redirects.get(page)
        destination, _, problem = archive.resolve(page, target) if target else (None, "", None)
        if destination:
            url = archive.url(page, target)
            body = "Redirects to " + link(label(destination.display), url) + "."
        else:
            if problem:
                archive.issue(problem, page, target)
            archive.issue("unresolved_redirect", page, target or "")
            body = "Redirect target unavailable" + (f" — {label(target)}." if target else ".")
    else:
        body = list_markup(renderer.render(source)).strip()
        if page.id is not None and page.namespace == 0 and not body:
            archive.issue("empty_article", page, "")
            body = "The exported revision contains no rendered article text."
    parts = ["# " + label(page.display)]
    if page.namespace == 6 and not page.redirect:
        key = (page.wiki, title_key(page.title))
        upload = archive.uploads.get(key)
        if upload:
            url = relative(page.path, upload[1])
            parts.append("!" + link(label(normalized(page.title)), url))
            parts.append(link("Open original file", url))
        else:
            archive.issue("file_page_without_upload", page, page.title)
            parts.append("The export has a file description page but no matching upload.")
    if body:
        parts.append(body)
    if renderer.references:
        parts.extend(["## References", "\n".join(
            f"{index}. {note}" for index, note in enumerate(renderer.references, 1)
        )])
    if archive.members[page]:
        parts.extend(["## Pages in this category", page_list(page.path, archive.members[page])])
    if page.categories:
        categories = [archive.lookup(page.wiki, f"Category:{name}") for name in page.categories]
        parts.extend(["## Categories", page_list(page.path, [cat for cat in categories if cat])])
    return "\n\n".join(parts) + "\n"


def indexes(archive, pages):
    links = "\n".join(f"- {link(label(title), f'{wiki}/index.md')}" for wiki, title in WIKIS.items())
    yield PurePosixPath("index.md"), "# Game IV Wiki Archives\n\n" + links + "\n"
    for wiki, title in WIKIS.items():
        path = PurePosixPath(wiki, "index.md")
        main = archive.lookup(wiki, "Main Page")
        sections = [f"# {title}"]
        if main:
            sections.append(link("Archived main page", relative(path, main.path)))
        for ns, heading in [(0, "Articles"), (14, "Categories"), (6, "Files"), (12, "Help")]:
            items = [page for page in pages if page.wiki == wiki and page.namespace == ns and page != main]
            if items:
                sections.extend([f"## {heading}", page_list(path, items)])
        yield path, "\n\n".join(sections) + "\n"


def build_report(archive, pages):
    for page, destination, section, target in archive.fragment_links:
        if section not in archive.anchors[destination]:
            archive.issue("unresolved_section", page, target)
    totals = {}
    for wiki, counts in archive.counts.items():
        selected = [page for page in pages if page.wiki == wiki]
        totals[wiki] = counts | {
            "preview_exported_pages": sum(p.id is not None for p in selected),
            "generated_index_entries": sum(p.id is None for p in selected),
            "preview_redirects": sum(p.redirect for p in selected),
            "copied_uploads": sum(key[0] == wiki for key in archive.uploads),
        }
    issues = {
        kind: [json.loads(entry) for entry in sorted({json.dumps(entry) for entry in items})]
        for kind, items in sorted(archive.issues.items())
    }
    review_counts = Counter(page["namespace"] for page in archive.review)
    report = {"wikis": totals, "review_pages": archive.review, "issues": issues}
    summary = [
        "# Conversion report", "",
        "| Wiki | Exported pages in preview | Generated file/category pages | Redirect pages | Uploads | Review pages |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for wiki, stats in totals.items():
        included = stats["preview_exported_pages"]
        summary.append(
            f"| {WIKIS[wiki]} | {included} | {stats['generated_index_entries']} | "
            f"{stats['preview_redirects']} | {stats['copied_uploads']} | {stats['exported_pages'] - included} |"
        )
    summary += ["", "## Namespaces held for review", ""]
    summary.extend(f"- {NAMESPACES.get(ns, ns)} ({ns}) — {count}" for ns, count in sorted(review_counts.items()))
    summary += [
        "", "## Findings", "",
        "Counts are unique source-page and target pairs. See the local conversion report JSON for details.",
        "",
    ]
    summary.extend(f"- {kind.replace('_', ' ').capitalize()} — {len(rows)}" for kind, rows in issues.items())
    print("Converted", sum(s["preview_exported_pages"] for s in totals.values()), "exported pages and",
          sum(s["generated_index_entries"] for s in totals.values()), "generated file/category pages")
    print("Copied", len(archive.uploads), "uploads. Held", len(archive.review), "pages for review.")
    for kind, rows in issues.items():
        print(f"  {kind}: {len(rows)}")
    return report, "\n".join(summary) + "\n"


def convert(root, output):
    archive = Archive(root)
    pages = [page for page in archive.pages.values() if archive.visible(page)]
    docs = output / "docs"
    marker = docs / ".game-iv-generated"
    if docs.exists() and (docs.is_symlink() or not marker.is_file()):
        raise ValueError(f"Refusing to write to an unrecognized directory: {docs}")
    if docs.resolve().parent != output.resolve():
        raise ValueError(f"Generated docs must be inside {output}")
    documents = {page.path: render_page(archive, page) for page in pages}
    documents.update(indexes(archive, pages))
    report, documents[PurePosixPath("conversion-report.md")] = build_report(archive, pages)
    documents[PurePosixPath("archive.css")] = (ROOT / "preview" / "archive.css").read_text(encoding="utf-8")
    current = {p.as_posix() for p in documents} | {
        destination.as_posix() for _, destination in archive.uploads.values()
    }
    previous = set(json.loads(marker.read_text(encoding="utf-8"))) if marker.exists() else set()
    # Record owned paths first so a retry can clean up even after a partial write.
    write(marker, json.dumps(sorted(previous | current)))
    for path, content in documents.items():
        write(source_path(docs, path), content)
    for origin, destination in archive.uploads.values():
        target = source_path(docs, destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, target)
    for name in previous - current:
        source_path(docs, name).unlink(missing_ok=True)
    write(output / "report.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    write(marker, json.dumps(sorted(current)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".wiki-preview",
                        help="Output directory for generated docs and the report")
    args = parser.parse_args()
    output = args.output.resolve()
    archive = (ROOT / "archive").resolve()
    if output == archive or output.is_relative_to(archive):
        parser.error("output must be outside the raw archive")
    convert(archive, output)


if __name__ == "__main__":
    main()
