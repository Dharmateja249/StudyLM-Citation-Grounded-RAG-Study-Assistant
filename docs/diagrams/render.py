"""Regenerate the README diagrams using Python 3 and the standard library."""
from html import escape
from pathlib import Path

OUT = Path(__file__).parent
V, T, B, A, R = '#beb2ff', '#5ce0bf', '#87c7ff', '#ffce81', '#ffa7b1'
ICONS = {
    'web': 'M2 4h20v16H2z M2 9h20 M6 6.5h.1 M9 6.5h.1',
    'route': 'M3 12h6q3 0 3-3V7q0-2 3-2h6m-3-3 3 3-3 3 M9 12q3 0 3 3v2q0 2 3 2h6m-3-3 3 3-3 3',
    'db': 'M3 6a9 4 0 1 0 18 0a9 4 0 1 0-18 0v12a9 4 0 0 0 18 0V6 M3 12a9 4 0 0 0 18 0',
    'doc': 'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h5',
    'api': 'M8 6l-6 6 6 6 M16 6l6 6-6 6 M14 3l-4 18',
    'job': 'M3 5h18v5H3z M3 14h18v5H3z M6 7.5h1 M6 16.5h1',
    'key': 'M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8 12l3 3 5-6',
    'find': 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6',
    'rank': 'M3 5h18 M3 12h13 M3 19h7',
    'stop': 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M8 12h8',
    'ok': 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M7 12l4 4 6-8',
    'video': 'M2 5h20v14H2z M10 9l5 3-5 3z',
}
parts = []
add = parts.append


def box(x, y, w, h, fill, border, radius=13):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{border}"/>')


def label(x, y, value, size=16, color='#cdd5e7', weight=400):
    add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(value)}</text>')


def start(number, title, description, height):
    parts.clear()
    add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" width="960" height="{height}" role="img" aria-labelledby="title desc" font-family="Arial, sans-serif">')
    add(f'<title id="title">{title}</title><desc id="desc">{description}</desc>')
    box(1, 1, 958, height-2, '#0d1120', '#313950', 20)
    add('<path fill="#c3b8ff" d="M30 23l13 5v16l-13-5z"/><path fill="#8875ff" d="M46 28l13-5v16l-13 5z"/>')
    label(70, 40, 'StudyLM', 20, '#ffffff', 700)
    label(816, 39, f'FIG.  {number}   /   03', 14, V, 700)
    label(30, 83, title, 29, '#f6f7ff', 700)


def card(x, y, w, tone, icon, title, *lines):
    box(x, y, w, 65+22*len(lines), '#181f33', '#37415b')
    add(f'<path transform="translate({x+17} {y+15})" d="{ICONS[icon]}" fill="none" stroke="{tone}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>')
    label(x+52, y+34, title, 18, tone, 700)
    for i, line in enumerate(lines):
        label(x+18, y+62+i*22, line)


def arrow(x, y, dx=0, dy=35, tone='#8896b6'):
    add(f'<path d="M{x} {y}l{dx} {dy}" stroke="{tone}" stroke-width="2" fill="none"/>')
    angle = 90 if dy else (0 if dx > 0 else 180)
    add(f'<path transform="translate({x+dx} {y+dy}) rotate({angle})" d="M0 0l-9-5v10z" fill="{tone}"/>')


def row(y, name, color):
    label(30, y, name, 14, color, 700)


def save(name):
    (OUT / f'{name}.svg').write_text('\n'.join(parts+['</svg>','']), encoding='utf-8')


def runtime():
    start('01', 'How requests reach the workspace', 'Caddy routes browser traffic to Next.js and FastAPI. PostgreSQL coordinates workers. Storage, search and generation use separate services.', 868)
    row(122, '01    /    NETWORK BOUNDARY', B)
    card(30,140,268,B,'web','Browser','React + Zustand','Session cookie or bearer')
    arrow(298,194,48,0)
    card(346,140,268,B,'key','Host TLS proxy','Public HTTPS origin','Forwards to 127.0.0.1:8080')
    arrow(614,194,48,0)
    card(662,140,268,B,'route','Caddy  ·  port 80','Routes by request path','Preserves byte ranges')
    add('<path d="M796 249v23H164v25 M480 272v25" stroke="#8896b6" stroke-width="2" fill="none"/>')
    for x in (164,480):
        arrow(x,297,0,22)
    label(178,299,'Pages and static assets',15,B)
    label(494,299,'/api/* and /sources/*',15,B)
    card(30,319,268,V,'web','Next.js  ·  3000','Standalone UI server','Notebook, chat and viewer','PDF and video navigation')
    card(346,319,268,V,'api','FastAPI  ·  8000','JWT and ownership checks','REST, SSE and PDF ranges','Study tools and review decks')
    card(662,319,268,A,'job','Procrastinate','API process worker','Dedicated Compose worker','Ingest, reindex and delete')
    arrow(480,450,0,70,T)
    arrow(796,450,0,70,T)
    label(493,490,'Read and write',15,T)
    label(808,490,'Claim jobs',15,T)
    row(493,'02    /    SHARED STATE',T)
    card(30,520,900,T,'db','PostgreSQL  ·  5432','Users, notebooks, sources, messages, review decks and hourly quotas','The source row and ingestion job share a transaction. Workers update the active run ID.')
    row(669,'03    /    DATA AND MODEL SERVICES USED BY THE API AND WORKERS',V)
    card(30,687,286,B,'doc','S3-compatible storage','API writes source PDFs.','Workers read and delete files.','Viewer requests byte ranges.')
    card(337,687,286,T,'find','Qdrant  ·  6333','Workers index chunk vectors.','Search filters by owner,','notebook and active runs.')
    card(644,687,286,A,'api','Gemini','Embed passages and queries.','Generate answers, quizzes','and flashcards.')
    label(30,848,'Optional monitoring     /     FastAPI metrics  →  OpenTelemetry  →  Prometheus  →  Grafana',16)
    save('runtime')


def ingestion():
    start('02', 'From a new source to a searchable notebook', 'PDF and transcript inputs converge on a queued worker. Only completed runs become searchable. Failed reindexing retains the previous run.', 868)
    card(30,113,428,B,'doc','PDF upload','Validate file size, ownership and source limit.','Write the original PDF to object storage.')
    card(502,113,428,B,'video','YouTube link','Record the video reference for processing.','The worker checks eligibility and captions.')
    add('<path d="M244 222v23h472v-23" fill="none" stroke="#8896b6" stroke-width="2"/>')
    arrow(480,245,0,24)
    card(30,269,574,V,'db','Commit the source and job together','PostgreSQL records the processing state and queues ingestion.','Procrastinate serializes work for the same source.')
    card(638,269,292,R,'stop','Upload failure','Storage unavailable → 503','No successful upload response.')
    arrow(317,378,0,34)
    card(30,412,574,A,'job','Extract and chunk','PDF text or OCR → sentences with page coordinates','Transcript → segments with start and end times')
    arrow(317,521,0,34)
    card(30,555,574,A,'find','Index a new run','Gemini embeds the chunks. Qdrant stores vectors and text','with source IDs, run IDs and citation locations.')
    arrow(317,664,0,34,T)
    card(30,698,574,T,'ok','Publish the new run','Mark the source ready and switch the active run ID.','PDF reindexing then attempts to remove old vectors.')
    card(638,412,292,R,'stop','Processing failure','Retry transient failures.','Invalid files or unavailable','captions can end in error.')
    card(638,561,292,V,'key','Reindex protection','On a failed PDF reindex,','keep the last good run.')
    card(638,698,292,B,'job','Queued deletion','Remove vectors, objects','and database records.')
    label(30,842,'Search only uses active runs from ready sources in the selected notebook.',17,T,700)
    save('ingestion')


def evidence():
    start('03', 'How a question becomes a cited answer', 'The ranked question path filters retrieval by tenant, checks passage quality and resolves citations to individual source locations.', 968)
    row(120,'RANKED QUESTIONS    /    POST   /notebooks/{id}/query   OR   /notebooks/{id}/query/stream',B)
    card(30,140,558,B,'key','Authorize and select sources','Check notebook access and consume one quota slot.','Load the conversation and selected ready source runs.')
    card(630,140,300,R,'stop','Early exits','Hourly quota exhausted → 429','No active runs → refusal')
    arrow(588,194,42,0,R)
    arrow(309,249,0,36)
    card(30,285,558,V,'find','Retrieve up to 20 candidates','Release the database session before calling Gemini.','Search Qdrant with the query vector and tenant filters.')
    card(630,285,300,V,'doc','Empty vector result','Try passages extracted from','the selected sources.')
    arrow(588,339,42,0,V)
    arrow(309,394,0,36)
    card(30,430,558,V,'rank','Rank and check evidence','Combine dense similarity, BM25 and FlashRank.','Keep 5 passages by default or 8 for a 10-mark answer.')
    card(630,430,300,R,'stop','Insufficient support','No passages, low scores or','a failed evidence check → refusal')
    arrow(588,484,42,0,R)
    arrow(309,539,0,36)
    card(30,575,558,A,'api','Generate with Gemini','Build a prompt with source aliases and sentence IDs.','Resolve answer markers against the retrieved passages.')
    card(630,575,300,A,'doc','Short factual queries','The resolver can select a','supporting sentence directly.')
    arrow(588,629,42,0,A)
    arrow(309,684,0,36)
    card(30,720,558,T,'key','Validate the final answer','Require citations and compare numeric claims to quotes.','Reject missing references or unsupported figures.')
    card(630,720,300,R,'stop','Streaming caveat','Some text can reach the client','before final validation finishes.')
    arrow(309,829,0,34,T)
    box(30,863,900,79,'#102e31','#27605b')
    label(50,893,'JSON response or server-sent events',19,T,700)
    label(50,922,'PDF citation → page and highlight boxes                       Video citation → timestamp and deep link',16)
    save('evidence')


if __name__ == '__main__':
    runtime()
    ingestion()
    evidence()
