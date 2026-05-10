#!/usr/bin/env python3
"""Fetch 6 web essays and save as golden-source markdown files."""

import sys, io, os, re, textwrap, urllib.request, ssl, pathlib

# stdout fix for Windows encoding
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from html.parser import HTMLParser

BASE = pathlib.Path(r"C:\Users\chris\OneDrive\Documents\Reading\source")

# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

def fetch_url(url):
    """Fetch URL content, return string."""
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    })
    ctx = ssl._create_unverified_context()
    resp = urllib.request.urlopen(req, context=ctx, timeout=30)
    raw = resp.read()
    for enc in ('utf-8', 'latin-1'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def download_image(url, dest_path):
    """Download an image to dest_path."""
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    })
    resp = urllib.request.urlopen(req, context=ctx, timeout=30)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(dest_path, 'wb') as f:
        f.write(resp.read())


def strip_tags(html):
    """Remove all HTML tags, decode entities."""
    text = re.sub(r'<[^>]+>', '', html)
    text = text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
    text = text.replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' ')
    text = text.replace('&mdash;', '\u2014').replace('&ndash;', '\u2013')
    text = text.replace('&ldquo;', '\u201c').replace('&rdquo;', '\u201d')
    text = text.replace('&lsquo;', '\u2018').replace('&rsquo;', '\u2019')
    text = text.replace('&hellip;', '\u2026')
    text = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), text)
    text = re.sub(r'&\w+;', '', text)  # remove any remaining entities
    return text


def clean_whitespace(text):
    """Normalize whitespace: collapse blank lines, strip trailing spaces."""
    lines = text.split('\n')
    cleaned = []
    for line in lines:
        cleaned.append(line.rstrip())
    text = '\n'.join(cleaned)
    # Collapse 3+ newlines to 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def html_block_to_md(html):
    """Convert an HTML block to markdown with reasonable fidelity."""
    # Remove script, style, nav, footer, aside, noscript blocks
    for tag in ['script', 'style', 'nav', 'footer', 'aside', 'noscript']:
        html = re.sub(rf'<{tag}[^>]*>.*?</{tag}>', '', html, flags=re.DOTALL | re.IGNORECASE)

    # Handle headings
    for i in range(1, 7):
        html = re.sub(rf'<h{i}[^>]*>(.*?)</h{i}>', lambda m: f'\n\n{"#"*i} {strip_tags(m.group(1)).strip()}\n', html, flags=re.DOTALL | re.IGNORECASE)

    # Handle blockquotes
    def bq_repl(m):
        inner = strip_tags(m.group(1)).strip()
        lines = inner.split('\n')
        return '\n\n' + '\n'.join('> ' + l for l in lines) + '\n'
    html = re.sub(r'<blockquote[^>]*>(.*?)</blockquote>', bq_repl, html, flags=re.DOTALL | re.IGNORECASE)

    # Handle emphasis
    html = re.sub(r'<(em|i)>(.*?)</\1>', r'*\2*', html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r'<(strong|b)>(.*?)</\1>', r'**\2**', html, flags=re.DOTALL | re.IGNORECASE)

    # Handle links
    def link_repl(m):
        href = re.search(r'href=["\']([^"\']*)["\']', m.group(1))
        text = strip_tags(m.group(2)).strip()
        if href and text:
            return f'[{text}]({href.group(1)})'
        return text
    html = re.sub(r'<a\s+([^>]*)>(.*?)</a>', link_repl, html, flags=re.DOTALL | re.IGNORECASE)

    # Handle images
    def img_repl(m):
        tag = m.group(0)
        src = re.search(r'src=["\']([^"\']*)["\']', tag)
        alt = re.search(r'alt=["\']([^"\']*)["\']', tag)
        if src:
            return f'![{alt.group(1) if alt else ""}]({src.group(1)})'
        return ''
    html = re.sub(r'<img\s+[^>]*/?>', img_repl, html, flags=re.IGNORECASE)

    # Handle list items
    html = re.sub(r'<li[^>]*>', '\n- ', html, flags=re.IGNORECASE)
    html = re.sub(r'</li>', '', html, flags=re.IGNORECASE)

    # Handle paragraphs and divs as block separators
    html = re.sub(r'<p[^>]*>', '\n\n', html, flags=re.IGNORECASE)
    html = re.sub(r'</p>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<br\s*/?>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<hr\s*/?>', '\n\n---\n\n', html, flags=re.IGNORECASE)

    # Handle pre/code
    html = re.sub(r'<pre[^>]*>(.*?)</pre>', lambda m: '\n\n```\n' + strip_tags(m.group(1)) + '\n```\n', html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r'<code>(.*?)</code>', r'`\1`', html, flags=re.DOTALL | re.IGNORECASE)

    # Strip remaining tags
    text = strip_tags(html)
    return clean_whitespace(text)


def make_frontmatter(title, author, date, source, tags, type_="essay"):
    tag_str = ', '.join(tags)
    return textwrap.dedent(f"""\
---
title: "{title}"
author: "{author}"
date: {date}
source: "{source}"
tags: [{tag_str}]
type: {type_}
---""")


def write_essay(folder_name, frontmatter, body, images=None):
    """Write index.md into source/{folder_name}/."""
    folder = BASE / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    md_path = folder / "index.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(frontmatter + '\n\n' + body + '\n')
    print(f"  Wrote {md_path}")
    if images:
        img_dir = folder / "images"
        img_dir.mkdir(exist_ok=True)
        for img_url, img_name in images:
            dest = img_dir / img_name
            try:
                download_image(img_url, dest)
                print(f"  Downloaded image: {dest}")
            except Exception as e:
                print(f"  FAILED to download image {img_url}: {e}")


# ---------------------------------------------------------------------------
# Per-essay extraction
# ---------------------------------------------------------------------------

def extract_salvatier(html):
    # Content is inside <div class="post-body"> or similar
    # Find start of actual content after the header stuff
    # The blog text starts after "13 May 2017" date
    m = re.search(r'<div[^>]*class="[^"]*post-body[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>', html, re.DOTALL)
    if not m:
        # Fallback: extract from "I." section onwards
        m = re.search(r'(<h[12][^>]*>.*?I\..*?</h[12]>.*)', html, re.DOTALL)
    if not m:
        # Another fallback: from "My dad emigrated" to end of article area
        start = html.find('My dad emigrated')
        if start < 0:
            raise ValueError("Cannot find essay start")
        end = html.find('</article', start)
        if end < 0:
            end = html.find('</main', start)
        if end < 0:
            # find some reasonable end
            end = html.find('<footer', start)
        if end < 0:
            end = len(html)
        chunk = html[start:end]
    else:
        chunk = m.group(1) if m.lastindex else m.group(0)

    # The page structure: content is in a post-body or entry-content div
    # Let's try a broader approach: find everything between first <h1 and the site footer
    start = html.find('My dad emigrated')
    if start > 0:
        # Go back to find the preceding heading
        h_start = html.rfind('<h', max(0, start - 500), start)
        if h_start > 0:
            start = h_start
        # Find end
        end = len(html)
        for marker in ['<footer', 'class="site-footer', 'id="disqus', '</article', 'class="post-nav']:
            idx = html.find(marker, start)
            if idx > 0 and idx < end:
                end = idx
        chunk = html[start:end]

    md = html_block_to_md(chunk)
    # Fix image paths
    md = md.replace('/assets/stairs-diagram.jpg', 'images/stairs-diagram.jpg')
    md = md.replace('/assets/colonizing-the-universe.png', 'images/colonizing-the-universe.png')
    # Remove any leading header that's just the blog name
    md = re.sub(r'^#+ John Salvatier\s*\n*', '', md)
    return md


def extract_asparouhova(html):
    # Find the article content
    # nadia.xyz is a simple blog -- content between the title area and footer
    start = html.find('Silicon Valley is a coal mine')
    if start < 0:
        raise ValueError("Cannot find essay start")
    # Go back a bit to catch the date line if present
    pre_start = html.rfind('<', max(0, start - 200), start)
    if pre_start > 0:
        start = pre_start

    end = len(html)
    for marker in ['<footer', '</article', 'class="footer', 'class="post-nav', 'class="related']:
        idx = html.find(marker, start)
        if idx > 0 and idx < end:
            end = idx

    chunk = html[start:end]
    md = html_block_to_md(chunk)

    # Clean up: remove any navigation artifacts
    md = re.sub(r'^\s*August 1, 2019\s*\n*', '', md)
    return md


def extract_gabriel(html):
    # dreamsongs.com - find body content
    m = re.search(r'<body[^>]*>(.*)</body>', html, re.DOTALL | re.IGNORECASE)
    if m:
        body = m.group(1)
    else:
        body = html

    md = html_block_to_md(body)
    # Remove banner image reference
    md = re.sub(r'!\[.*?\]\(Files/DreamsongsBannerWeb\.jpg\)', '', md)
    # Remove any leading navigation links
    md = re.sub(r'^\[.*?\]\(index\.html\)\s*', '', md)
    return clean_whitespace(md)


def extract_conway(html):
    # melconway.com -- find the author's note and essay content
    # The actual text starts with "Author's note" or "That kind of intellectual activity"
    start = html.find("Author's note")
    if start < 0:
        start = html.find("That kind of intellectual activity")
    if start < 0:
        raise ValueError("Cannot find essay start")

    # Go back to find the enclosing tag
    tag_start = html.rfind('<', max(0, start - 50), start)
    if tag_start > 0:
        start = tag_start

    end = len(html)
    # Find end -- look for the footer/decoration images at the end
    for marker in ['flourish_blue_bot', '</body']:
        idx = html.find(marker, start)
        if idx > 0 and idx < end:
            end = idx

    chunk = html[start:end]
    md = html_block_to_md(chunk)

    # Remove decoration image references
    md = re.sub(r'!\[\]\(Committees_Paper_files/[^)]+\)\s*', '', md)
    md = re.sub(r'!\[\]\(header\.jpg\)\s*', '', md)

    # Clean up numbered list items that lost formatting
    # The essay uses footnote-style numbers like [1], [2] etc

    return clean_whitespace(md)


def extract_hayek(html):
    # fee.org -- heavily templated page
    # Look for the article body content
    # Try to find the main content area

    # The actual essay text starts with "What is the problem..."
    # or "I" as the first section
    start = html.find('What is the problem we wish to solve')
    if start < 0:
        start = html.find('The Use of Knowledge in Society')
        if start > 0:
            # Find the next paragraph after the title
            next_p = html.find('<p', start + 30)
            if next_p > 0:
                start = next_p
    if start < 0:
        raise ValueError("Cannot find essay start")

    end = len(html)
    # The essay ends before the share buttons, related posts, etc.
    for marker in ['class="sharedaddy"', 'class="share-', 'class="related',
                    'id="comments"', 'class="post-nav"', 'class="entry-footer"',
                    'class="article-footer"', 'id="footer"', '<footer',
                    'class="tags"', 'Filed Under:', 'Originally published']:
        idx = html.find(marker, start)
        if idx > 0 and idx < end:
            end = idx

    chunk = html[start:end]
    md = html_block_to_md(chunk)

    # Remove any author bio/image artifacts at the top
    md = re.sub(r'!\[\]\(https://fee\.org/wp-content/uploads/authors/[^)]+\)\s*', '', md)
    # Remove stray navigation elements
    md = re.sub(r'\[F\. A\. Hayek\]\(https://fee\.org/people/[^)]+\)', '', md)
    md = re.sub(r'\[All Commentary\]\(/commentary\)', '', md)
    md = re.sub(r'\[Skip to main content\]\(#main\)', '', md)

    # Trim after the footnote (end of actual essay)
    fn_idx = md.find('p. 125.')
    if fn_idx > 0:
        md = md[:fn_idx + len('p. 125.')]

    return clean_whitespace(md)


def extract_meadows(html):
    # donellameadows.org -- WordPress site, content is in class="pf-content"
    start = html.find('class="pf-content">')
    if start > 0:
        start += len('class="pf-content">')
        end = html.find('</div>', start + 50000)
        if end < 0:
            end = len(html)
        chunk = html[start:end]
    else:
        # Fallback: find by content
        start = html.find('Folks who do systems analysis')
        if start < 0:
            raise ValueError("Cannot find essay start")
        end = len(html)
        for marker in ['class="sharedaddy"', '<footer', 'id="comments"']:
            idx = html.find(marker, start)
            if idx > 0 and idx < end:
                end = idx
        chunk = html[start:end]

    md = html_block_to_md(chunk)
    # Remove byline since it's in frontmatter
    md = re.sub(r'^### By Donella Meadows~?\s*\n*', '', md)
    md = re.sub(r'^By Donella Meadows~?\s*\n*', '', md)
    return clean_whitespace(md)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

ESSAYS = [
    {
        "name": "Reality Has a Surprising Amount of Detail \u2014 John Salvatier",
        "title": "Reality Has a Surprising Amount of Detail",
        "author": "John Salvatier",
        "date": "2017-05-13",
        "url": "https://johnsalvatier.org/blog/2017/reality-has-a-surprising-amount-of-detail",
        "tags": ["detail", "complexity", "reality", "models-vs-reality"],
        "extractor": extract_salvatier,
        "images": [
            ("https://johnsalvatier.org/assets/stairs-diagram.jpg", "stairs-diagram.jpg"),
            ("https://johnsalvatier.org/assets/colonizing-the-universe.png", "colonizing-the-universe.png"),
        ],
    },
    {
        "name": "Being Basic as a Virtue \u2014 Nadia Asparouhova",
        "title": "Being Basic as a Virtue",
        "author": "Nadia Asparouhova",
        "date": "2019-08-01",
        "url": "https://nadia.xyz/basic",
        "tags": ["anti-intellectualism", "basicness", "status", "ideas"],
        "extractor": extract_asparouhova,
        "images": None,
    },
    {
        "name": "The Rise of Worse is Better \u2014 Richard P. Gabriel",
        "title": "The Rise of Worse is Better",
        "author": "Richard P. Gabriel",
        "date": "1991",
        "url": "https://www.dreamsongs.com/RiseOfWorseIsBetter.html",
        "tags": ["worse-is-better", "software-design", "unix", "models-vs-reality"],
        "extractor": extract_gabriel,
        "images": None,
    },
    {
        "name": "How Do Committees Invent \u2014 Melvin E. Conway",
        "title": "How Do Committees Invent",
        "author": "Melvin E. Conway",
        "date": "1968-04",
        "url": "https://www.melconway.com/Home/Committees_Paper.html",
        "tags": ["conways-law", "organizations", "system-design", "models-vs-reality"],
        "extractor": extract_conway,
        "images": None,
    },
    {
        "name": "The Use of Knowledge in Society \u2014 F. A. Hayek",
        "title": "The Use of Knowledge in Society",
        "author": "F. A. Hayek",
        "date": "1945-09",
        "url": "https://fee.org/articles/the-use-of-knowledge-in-society/",
        "tags": ["knowledge", "markets", "planning", "models-vs-reality"],
        "extractor": extract_hayek,
        "images": None,
    },
    {
        "name": "Leverage Points \u2014 Donella Meadows",
        "title": "Leverage Points",
        "author": "Donella Meadows",
        "date": "1999",
        "url": "https://donellameadows.org/archives/leverage-points-places-to-intervene-in-a-system/",
        "tags": ["systems-thinking", "leverage-points", "intervention", "models-vs-reality"],
        "extractor": extract_meadows,
        "images": None,
    },
]

def main(argv=None) -> int:
    results = {}

    for essay in ESSAYS:
        short = essay["author"].split()[-1]
        print(f"\n{'='*60}")
        print(f"Processing: {essay['title']} ({short})")
        print(f"{'='*60}")
        try:
            print(f"  Fetching {essay['url']} ...")
            html = fetch_url(essay["url"])
            print(f"  Fetched {len(html)} bytes")

            body = essay["extractor"](html)
            if len(body.strip()) < 200:
                raise ValueError(f"Extracted body too short ({len(body.strip())} chars)")
            print(f"  Extracted {len(body)} chars of markdown")

            # Show first 200 chars for verification
            preview = body[:200].replace('\n', '\\n')
            print(f"  Preview: {preview}...")

            fm = make_frontmatter(
                essay["title"], essay["author"], essay["date"],
                essay["url"], essay["tags"]
            )
            write_essay(essay["name"], fm, body, essay.get("images"))
            results[short] = "SUCCESS"
            print(f"  => SUCCESS")
        except Exception as e:
            results[short] = f"FAILED: {e}"
            print(f"  => FAILED: {e}")
            import traceback
            traceback.print_exc()

    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    for name, status in results.items():
        print(f"  {name:20s} {status}")

    # Non-zero exit if any essay failed
    return 0 if all(s == "SUCCESS" for s in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
