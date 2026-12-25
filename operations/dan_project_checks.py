"""Static checks for a generated project. Generated code is never executed here."""
import posixpath
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit


class ProjectHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        key = {"script": "src", "link": "href", "img": "src"}.get(tag)
        if key and attributes.get(key):
            self.references.append(attributes[key])


def check_project(files):
    paths = {path.casefold() for path, _ in files}
    checks = []
    for path, content in files:
        if path.casefold().endswith(".py"):
            try:
                compile(content, path, "exec")
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"{path} failed Python compilation: {error}") from error
            checks.append(f"{path}: Python compilation passed")
        if path.casefold().endswith(".html"):
            parser = ProjectHTML()
            parser.feed(content)
            parser.close()
            for reference in parser.references:
                parsed = urlsplit(reference)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                asset = unquote(parsed.path)
                target = (posixpath.normpath(asset.lstrip("/")) if asset.startswith("/")
                          else posixpath.normpath(posixpath.join(posixpath.dirname(path), asset)))
                if target.casefold() not in paths:
                    raise ValueError(f"{path} references missing local asset {reference}.")
            checks.append(f"{path}: Local asset references checked")
    return checks
