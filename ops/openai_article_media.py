"""Static equivalents for OpenAI's audio quotes and testimonial controls."""
from urllib.parse import urljoin, urlsplit


def normalize_openai_media(root, base_url, *, iter_nodes, text_of, node_type):
    page = urlsplit(base_url)
    if page.hostname != "openai.com" or not page.path.startswith("/index/"):
        return

    def children(node):
        return [child for child in node.children if isinstance(child, node_type)]

    def has_class(node, *tokens):
        return set(tokens).issubset((node.attrs.get("class") or "").split())

    for component in list(iter_nodes(root)):
        if component.skip or component.tag != "div":
            continue
        # Testimonial quotes/attribution are outside the controls. Remove only the
        # number next to the two specifically identified carousel buttons.
        if component.attrs.get("data-testid") == "testimonial-carousel-controls":
            direct = children(component)
            controls = {node.attrs.get("aria-label") for node in iter_nodes(component) if node.tag == "button"}
            if {"Previous testimonial", "Next testimonial"} <= controls:
                for node in direct:
                    if node.tag == "span" and has_class(node, "text-meta", "text-primary-60"):
                        count = text_of(node).strip().split()
                        if len(count) == 3 and count[1] == "of" and count[0].isdigit() and count[2].isdigit():
                            node.skip = True
        # The quote's audio player nests the label/button row and media element
        # as siblings. Project its real HTTPS source into a plain Markdown link.
        direct = children(component)
        audio = [node for node in direct if node.tag == "audio"]
        player = [node for node in direct if node.tag == "div"
                  and has_class(node, "flex-col", "items-center")]
        if len(audio) != 1 or len(player) != 1:
            continue
        for row in children(player[0]):
            if row.tag != "div" or not has_class(row, "items-center", "gap-4"):
                continue
            row_children = children(row)
            if not any(n.tag == "button" and n.attrs.get("aria-label") == "Play audio" for n in row_children):
                continue
            labels = [n for n in row_children if n.tag == "span" and has_class(n, "text-meta")
                      and text_of(n).strip() == "Listen"]
            if len(labels) != 1:
                continue
            sources = [n for n in children(audio[0]) if n.tag == "source" and n.attrs.get("src")]
            raw = audio[0].attrs.get("src") or (sources[0].attrs["src"] if len(sources) == 1 else "")
            if not raw:
                continue
            try:
                url = urljoin(base_url, raw)
                source = urlsplit(url)
            except ValueError:
                continue
            if (source.scheme != "https" or source.hostname != "assets.ctfassets.net"
                    or not source.path.startswith("/kftzwdyauwt9/")
                    or not source.path.lower().endswith((".wav", ".mp3", ".m4a", ".ogg", ".webm"))):
                continue
            link = node_type("a", {"href": url})
            link.children = ["Listen to the audio clip"]
            labels[0].children = [link]
